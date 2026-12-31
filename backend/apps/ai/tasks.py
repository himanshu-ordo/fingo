"""The two things that FINGO asks the AI to do: build a new website, or change one."""

from abc import ABC, abstractmethod
from typing import Any

from apps.ai.models import Generation
from apps.ai.output import Site, read_change, read_site
from apps.ai.prompts import PromptBuilder
from apps.ai.providers.base import Answer, Prompt
from apps.core.api import Conflict
from apps.jobs.registry import JobFailed
from apps.projects import files, snapshots
from apps.projects.check import find_problems
from apps.projects.models import Snapshot

# The AI reads all text of a website for a change. About 45,000 tokens.
MAX_CHANGE_CHARS = 150_000

FILES_EXIST = "You added files meanwhile, so FINGO did not save its own."
FILES_CHANGED = (
    "These files were changed while FINGO was working, so it did not save its own changes. "
    "Ask again."
)


class Task(ABC):
    start_line: str
    prompt: Prompt

    def __init__(self, generation: Generation) -> None:
        """Reads the project's files. Raises JobFailed if there is nothing to do."""
        self.generation = generation
        self.project = generation.project
        rows = list(
            self.project.files.values_list("path", "content", "storage_key", "pk", "version")
        )
        self.texts = {path: content for path, content, key, *_ in rows if not key}
        self.assets = [path for path, _, key, *_ in rows if key]
        self.seen = {path: (pk, version) for path, _, _, pk, version in rows}

    @abstractmethod
    def read(self, answer: Answer) -> Site:
        """Raise BadOutput unless the whole answer can be used."""

    @abstractmethod
    def save(self, site: Site) -> dict[str, Any]:
        """Runs in a transaction. Returns what else the user should know."""

    def problems(self, site: Site) -> list[dict[str, Any]]:
        """Mistakes that the site would have, without those that it had before."""
        before = dict.fromkeys(self.assets, "") | self.texts
        after = {path: text for path, text in before.items() if path not in site.deleted}
        old = [(one["path"], one["message"]) for one in find_problems(before)] if self.texts else []
        return [
            one
            for one in find_problems(after | site.files)
            if (one["path"], one["message"]) not in old
        ]


class Build(Task):
    start_line = "Reading your goal"

    def __init__(self, generation: Generation) -> None:
        super().__init__(generation)
        if self.texts:
            raise JobFailed("files_exist", FILES_EXIST)
        project = self.project
        self.prompt = PromptBuilder().website(project.name, project.goal, self.assets)

    def read(self, answer: Answer) -> Site:
        return read_site(answer, self.assets)

    def save(self, site: Site) -> dict[str, Any]:
        try:
            files.change_many(self.project, site.files, [], self.seen)
        except Conflict as exc:
            raise JobFailed("files_exist", FILES_EXIST) from exc
        snapshots.take(self.project, Snapshot.Kind.BUILT, site.summary)
        return {}


class Change(Task):
    start_line = "Reading your website"

    def __init__(self, generation: Generation) -> None:
        super().__init__(generation)
        project, request = self.project, generation.instruction
        self.prompt = PromptBuilder().change(
            project.name, project.goal, self.texts, self.assets, request
        )

    def read(self, answer: Answer) -> Site:
        return read_change(answer, self.texts, self.assets)

    def save(self, site: Site) -> dict[str, Any]:
        before = snapshots.take(self.project, Snapshot.Kind.BEFORE_CHANGE)
        try:
            files.change_many(self.project, site.files, site.deleted, self.seen)
        except Conflict as exc:
            raise JobFailed("files_changed", FILES_CHANGED) from exc
        snapshots.take(self.project, Snapshot.Kind.CHANGED, self.generation.instruction)
        return {"undo": str(before.pk)}


def task_for(generation: Generation) -> Task:
    return Change(generation) if generation.instruction else Build(generation)
