"""Runs a task for the AI: ask, check, let it repair its mistakes once, save."""

import logging
import time
from collections.abc import Callable
from typing import Any

from django.core.cache import cache
from django.db import transaction
from django.db.models import F, Sum
from django.db.models.functions import Length
from django.http import Http404
from rest_framework.exceptions import ValidationError

from apps.accounts.models import User
from apps.ai import tasks
from apps.ai.models import Generation
from apps.ai.output import BadOutput, LiveReader, NothingChanged, Site
from apps.ai.prompts import PromptBuilder
from apps.ai.providers import get_providers
from apps.ai.providers.base import (
    AIError,
    AIProvider,
    AIQuotaExceeded,
    AIRefused,
    AIUnavailable,
    Answer,
    Prompt,
)
from apps.ai.tasks import Task
from apps.core.api import Conflict
from apps.jobs import service as jobs
from apps.jobs.models import Job
from apps.jobs.registry import JobFailed
from apps.projects import files
from apps.projects.models import Project

logger = logging.getLogger(__name__)

BUILD = "ai.generate"
CHANGE = "ai.change"
NOTHING_CHANGED = "The AI changed nothing. Describe the change differently."
BUSY_SECONDS = 5 * 60  # A model that did not answer is asked last for this long.
STAGES = ("understanding", "planning", "writing", "checking")


def start(project: Project, owner: User, idempotency_key: str = "", instruction: str = "") -> Job:
    """Queue a new website, or a change if there is an instruction. One at a time per project."""
    kind = CHANGE if instruction else BUILD
    payload = {"project_id": str(project.pk)}
    if instruction:
        payload["instruction"] = instruction
    with transaction.atomic():
        files.lock(project)
        seen = idempotency_key and owner.jobs.filter(idempotency_key=idempotency_key).exists()
        if not seen:
            running = project.generations.filter(
                job__status__in=[Job.Status.QUEUED, Job.Status.RUNNING]
            ).first()
            if running and running.job.kind == kind == BUILD:
                return running.job
            if running:
                raise Conflict("FINGO is still working on this project.", code="busy")
            _check_files(project, instruction)
        job = jobs.enqueue(kind, payload, owner=owner, idempotency_key=idempotency_key)
        Generation.objects.get_or_create(
            job=job, defaults={"project": project, "instruction": instruction}
        )
        return job


def _check_files(project: Project, instruction: str) -> None:
    texts = project.files.filter(storage_key="")
    if not instruction and texts.exists():
        raise Conflict(
            "This project already has a website. Ask FINGO to change it.", code="files_exist"
        )
    if instruction and not texts.exists():
        raise Conflict("There is no website to change yet.", code="no_files")
    if instruction:
        length = texts.aggregate(total=Sum(Length("content"), default=0))["total"]
        if length > tasks.MAX_CHANGE_CHARS:
            raise Conflict(
                f"This website has too much text for the AI. It can read "
                f"{tasks.MAX_CHANGE_CHARS:,} characters, and this has {length:,}.",
                code="too_large",
            )


class Progress:
    """Tells the user what happens. Saved only when it changes, not for every word."""

    def __init__(self, job: Job) -> None:
        self._job = job
        self._stage = STAGES[0]
        self._line = ""
        self._since = time.monotonic()
        self._seconds: dict[str, float] = {}

    def show(self, stage: str, line: str) -> None:
        if (stage, line) == (self._stage, self._line):
            return
        if stage != self._stage:
            self._seconds = self.seconds()
            self._stage, self._since = stage, time.monotonic()
        self._line = line
        jobs.report(self._job, {"stage": stage, "line": line, "seconds": self._seconds})

    def seconds(self) -> dict[str, float]:
        """How long each stage took, including the current one so far."""
        spent = self._seconds.get(self._stage, 0) + time.monotonic() - self._since
        return {**self._seconds, self._stage: round(spent, 1)}


def run(job: Job) -> dict[str, Any]:
    generation = Generation.objects.select_related("project").filter(job=job).first()
    if not generation:
        raise JobFailed("project_deleted", "This project was deleted.")
    if generation.result:
        return generation.result  # An earlier attempt saved everything but could not say so.

    progress = Progress(job)
    task = tasks.task_for(generation)
    progress.show("understanding", task.start_line)
    try:
        site = _ask(get_providers(), task, progress)
    except AIUnavailable:
        progress.show("understanding", "The AI is busy. FINGO tries again in a moment.")
        raise
    except AIQuotaExceeded as exc:
        logger.warning("The AI quota is used up: %s", exc)
        message = "FINGO has used all its AI requests for today. Try again tomorrow."
        raise JobFailed("ai_quota", message) from exc
    except AIRefused as exc:
        logger.info("The AI refused: %s", exc)
        message = "The AI does not want to do this. Describe it differently."
        raise JobFailed("ai_refused", message) from exc
    except NothingChanged as exc:
        reason = f"The AI changed nothing. It says: {exc}" if str(exc) else NOTHING_CHANGED
        raise JobFailed("ai_nothing_changed", reason) from exc
    except BadOutput as exc:
        logger.warning("The AI wrote unusable files: %s", exc)
        message = "The AI did not write working files this time, so nothing was saved. Try again."
        raise JobFailed("ai_bad_output", message) from exc
    return _save(task, site, progress)


def _ask(providers: list[AIProvider], task: Task, progress: Progress) -> Site:
    provider, answer = _first_answer(providers, task, progress)
    progress.show("checking", "Checking the files")
    site, problems = _check(task, answer)
    if not problems:
        return site

    logger.info("Asking the AI to fix: %s", problems)
    count = "1 problem" if len(problems) == 1 else f"{len(problems)} problems"
    progress.show("checking", f"Fixing {count}")
    repair = PromptBuilder().repair(task.prompt, answer, problems)
    try:
        better, left = _check(task, _request(provider, repair, task, lambda _: None))
    except (AIError, NothingChanged):
        if not site:
            raise
        logger.warning("The repair failed, so the first version is used", exc_info=True)
        return site
    if better and (not site or len(left) <= len(problems)):
        return better
    if site:
        return site
    raise BadOutput(*left)


def _first_answer(
    providers: list[AIProvider], task: Task, progress: Progress
) -> tuple[AIProvider, Answer]:
    """Goes on to the next model when one is busy or used up for today."""
    failures: list[AIError] = []
    # Stable, so the best model stays first unless it was busy a moment ago.
    for provider in sorted(providers, key=lambda one: bool(cache.get(_busy_key(one)))):
        if failures:
            progress.show("understanding", "The AI is busy. Asking another one.")
        try:
            return provider, _request(provider, task.prompt, task, _follow(progress))
        except (AIUnavailable, AIQuotaExceeded) as exc:
            logger.warning("%s did not answer: %r", provider.model, exc)
            failures.append(exc)
            cache.set(_busy_key(provider), True, BUSY_SECONDS)
    # Waiting a little only helps if one of them was just busy.
    raise next((exc for exc in failures if isinstance(exc, AIUnavailable)), failures[-1])


def _busy_key(provider: AIProvider) -> str:
    return f"ai-busy:{provider.name}:{provider.model}"


def _follow(progress: Progress) -> Callable[[str], None]:
    live = LiveReader()

    def on_text(piece: str) -> None:
        if news := live.feed(piece):
            progress.show(*news)

    return on_text


def _check(task: Task, answer: Answer) -> tuple[Site | None, list[str]]:
    """The files if they can be used at all, and what is wrong with them."""
    try:
        site = task.read(answer)
    except BadOutput as exc:
        return None, exc.problems
    return site, [
        f"{one['path']}, line {one['line']}: {one['message']}" for one in task.problems(site)
    ]


def _request(
    provider: AIProvider, prompt: Prompt, task: Task, on_text: Callable[[str], None]
) -> Answer:
    answer = provider.generate(prompt, on_text)
    # Saved at once, because these tokens are used even if the rest goes wrong.
    Generation.objects.filter(pk=task.generation.pk).update(
        provider=provider.name,
        model=answer.model,
        requests=F("requests") + 1,
        input_tokens=F("input_tokens") + answer.input_tokens,
        output_tokens=F("output_tokens") + answer.output_tokens,
    )
    return answer


def _save(task: Task, site: Site, progress: Progress) -> dict[str, Any]:
    try:
        with transaction.atomic():
            result = {
                "summary": site.summary,
                "files": sorted(site.files),
                "deleted": sorted(site.deleted),
                "problems": task.problems(site),
                "seconds": progress.seconds(),
                **task.save(site),
            }
            saved = Generation.objects.filter(pk=task.generation.pk, result__isnull=True).update(
                summary=site.summary, result=result
            )
            if not saved:
                raise RuntimeError("Another attempt saved this generation")
    except Http404 as exc:
        raise JobFailed("project_deleted", "This project was deleted.") from exc
    except ValidationError as exc:
        message = "The project would have too many files, so nothing was saved."
        raise JobFailed("too_many_files", message) from exc
    return result
