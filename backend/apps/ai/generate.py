"""From a goal to saved files: ask, check, let the AI repair its mistakes once, save."""

import logging
import time
from collections.abc import Callable
from typing import Any

from django.core.cache import cache
from django.db import transaction
from django.db.models import F
from django.http import Http404
from rest_framework.exceptions import ValidationError

from apps.accounts.models import User
from apps.ai.models import Generation
from apps.ai.output import BadOutput, LiveReader, Site, read_site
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
from apps.core.api import Conflict
from apps.jobs import service as jobs
from apps.jobs.models import Job
from apps.jobs.registry import JobFailed
from apps.projects import files
from apps.projects.check import find_problems
from apps.projects.models import Project

logger = logging.getLogger(__name__)

KIND = "ai.generate"
FILES_EXIST = "You added files meanwhile, so FINGO did not save its own."
BUSY_SECONDS = 5 * 60  # A model that did not answer is asked last for this long.
STAGES = ("understanding", "planning", "writing", "checking")


def start(project: Project, owner: User, idempotency_key: str = "") -> Job:
    """Queue a generation. A project has at most one at a time."""
    with transaction.atomic():
        files.lock(project)
        running = project.generations.filter(
            job__status__in=[Job.Status.QUEUED, Job.Status.RUNNING]
        ).first()
        if running:
            return running.job
        payload = {"project_id": str(project.pk)}
        seen = idempotency_key and owner.jobs.filter(idempotency_key=idempotency_key).exists()
        if not seen and project.files.filter(storage_key="").exists():
            raise Conflict(
                "This project already has a website. FINGO cannot change one yet.",
                code="files_exist",
            )
        job = jobs.enqueue(KIND, payload, owner=owner, idempotency_key=idempotency_key)
        Generation.objects.get_or_create(job=job, defaults={"project": project})
        return job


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

    if generation.project.files.filter(storage_key="").exists():
        raise JobFailed("files_exist", FILES_EXIST)  # Before asking, which would be wasted.

    progress = Progress(job)
    progress.show("understanding", "Reading your goal")
    try:
        site = _ask(get_providers(), generation, progress)
    except AIUnavailable:
        progress.show("understanding", "The AI is busy. FINGO tries again in a moment.")
        raise
    except AIQuotaExceeded as exc:
        logger.warning("The AI quota is used up: %s", exc)
        message = "FINGO has used all its AI requests for today. Try again tomorrow."
        raise JobFailed("ai_quota", message) from exc
    except AIRefused as exc:
        logger.info("The AI refused: %s", exc)
        message = "The AI does not want to build this. Describe your website differently."
        raise JobFailed("ai_refused", message) from exc
    except BadOutput as exc:
        logger.warning("The AI wrote unusable files: %s", exc)
        message = "The AI did not write a working website this time. Try again."
        raise JobFailed("ai_bad_output", message) from exc
    return _save(generation, site, progress)


def _ask(providers: list[AIProvider], generation: Generation, progress: Progress) -> Site:
    project = generation.project
    existing = list(project.files.values_list("path", flat=True))
    builder = PromptBuilder()
    prompt = builder.website(project.name, project.goal, existing)

    provider, answer = _first_answer(providers, prompt, generation, progress)
    progress.show("checking", "Checking the files")
    site, problems = _check(answer, existing)
    if not problems:
        return site

    logger.info("Asking the AI to fix: %s", problems)
    count = "1 problem" if len(problems) == 1 else f"{len(problems)} problems"
    progress.show("checking", f"Fixing {count}")
    try:
        repair = builder.repair(prompt, answer, problems)
        better, left = _check(_request(provider, repair, generation, lambda _: None), existing)
    except AIError:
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
    providers: list[AIProvider], prompt: Prompt, generation: Generation, progress: Progress
) -> tuple[AIProvider, Answer]:
    """Goes on to the next model when one is busy or used up for today."""
    failures: list[AIError] = []
    # Stable, so the best model stays first unless it was busy a moment ago.
    for provider in sorted(providers, key=lambda one: bool(cache.get(_busy_key(one)))):
        if failures:
            progress.show("understanding", "The AI is busy. Asking another one.")
        try:
            return provider, _request(provider, prompt, generation, _follow(progress))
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


def _check(answer: Answer, existing: list[str]) -> tuple[Site | None, list[str]]:
    """The site if it can be used at all, and what is wrong with it."""
    try:
        site = read_site(answer, existing)
    except BadOutput as exc:
        return None, exc.problems
    return site, [_as_text(problem) for problem in _find_problems(site, existing)]


def _find_problems(site: Site, existing: list[str]) -> list[dict[str, Any]]:
    return find_problems({**dict.fromkeys(existing, ""), **site.files})


def _as_text(problem: dict[str, Any]) -> str:
    return f"{problem['path']}, line {problem['line']}: {problem['message']}"


def _request(
    provider: AIProvider, prompt: Prompt, generation: Generation, on_text: Callable[[str], None]
) -> Answer:
    answer = provider.generate(prompt, on_text)
    # Saved at once, because these tokens are used even if the rest goes wrong.
    Generation.objects.filter(pk=generation.pk).update(
        provider=provider.name,
        model=answer.model,
        requests=F("requests") + 1,
        input_tokens=F("input_tokens") + answer.input_tokens,
        output_tokens=F("output_tokens") + answer.output_tokens,
    )
    return answer


def _save(generation: Generation, site: Site, progress: Progress) -> dict[str, Any]:
    project = generation.project
    try:
        with transaction.atomic():
            files.create_many(project, site.files)
            existing = list(project.files.values_list("path", flat=True))
            result = {
                "summary": site.summary,
                "files": sorted(site.files),
                "problems": _find_problems(site, existing),
                "seconds": progress.seconds(),
            }
            saved = Generation.objects.filter(pk=generation.pk, result__isnull=True).update(
                summary=site.summary, result=result
            )
            if not saved:
                raise RuntimeError("Another attempt saved this generation")
    except Http404 as exc:
        raise JobFailed("project_deleted", "This project was deleted.") from exc
    except ValidationError as exc:
        raise JobFailed("files_exist", FILES_EXIST) from exc
    return result
