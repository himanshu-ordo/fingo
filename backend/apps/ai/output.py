"""Reads what the AI wrote. Nothing in it is trusted until it has passed through here."""

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass

from apps.ai.prompts import MAX_FILES
from apps.ai.providers.base import Answer
from apps.projects import paths

MAX_SUMMARY = 300

_PATH = re.compile(r'"path"\s*:\s*"([^"\\]{1,200})"')
_PLAN = re.compile(r'"plan"\s*:\s*\[([^\]]*)')
_PLAN_ITEM = re.compile(r'"((?:[^"\\]|\\.)*)"')

# Comments and quoted text, where a brace means nothing. Each part also matches when its end is
# missing: failing there would mean reading the rest again for every quote.
_CSS_TEXT = re.compile(
    r"""/\*(?:[^*]|\*(?!/))*+(?:\*/)?"""
    r"""|"(?:[^"\\\n]|\\.)*+"?"""
    r"""|'(?:[^'\\\n]|\\.)*+'?"""
)


class BadOutput(Exception):
    """The answer cannot be used. The problems are written for the AI, to try once more."""

    def __init__(self, *problems: str) -> None:
        super().__init__("; ".join(problems))
        self.problems = list(problems)


@dataclass(frozen=True)
class Site:
    summary: str
    files: dict[str, str]


def read_site(answer: Answer, existing: Sequence[str]) -> Site:
    """`existing` are the paths that the project already has."""
    if answer.cut_off:
        raise BadOutput("The answer was too long and was cut off. Write much less code.")
    try:
        data = json.loads(answer.text)
    except (json.JSONDecodeError, RecursionError) as exc:
        raise BadOutput("The answer is not valid JSON.") from exc
    items = data.get("files") if isinstance(data, dict) else None
    if not isinstance(items, list) or not items:
        raise BadOutput('The answer needs a list called "files" with at least one file.')
    if len(items) > MAX_FILES:
        raise BadOutput(f"There are {len(items)} files. Use at most {MAX_FILES}.")

    files: dict[str, str] = {}
    problems: list[str] = []
    for item in items:
        path = item.get("path") if isinstance(item, dict) else None
        content = item.get("content") if isinstance(item, dict) else None
        if not isinstance(path, str) or not isinstance(content, str):
            problems.append('Every file needs a "path" and a "content", both as text.')
        elif problem := _check_file(path, content, [*existing, *files]):
            problems.append(f"{path[:100]!r}: {problem}")
        else:
            files[path] = content
    if "index.html" not in files:
        problems.append("index.html is missing.")
    if problems:
        raise BadOutput(*problems)
    summary = data.get("summary")
    summary = " ".join(summary.split()) if isinstance(summary, str) else ""
    return Site(_storable(summary)[:MAX_SUMMARY], files)


def _check_file(path: str, content: str, others: list[str]) -> str | None:
    try:
        paths.check_path(path)
    except paths.InvalidPath as exc:
        return str(exc)
    extension = paths.extension_of(path)
    if extension not in paths.TEXT_TYPES:
        return "Only text files can be written."
    if clash := paths.find_clash(path, others):
        return f"This does not fit next to {clash}."
    if _storable(content) != content:
        return "The content has characters that are not text."
    if len(content.encode()) > paths.MAX_TEXT_BYTES:
        return "This file is too large."
    looks_like_html = re.search(r"<(?:!doctype html|html|body)\b", content, re.IGNORECASE)
    if extension == "html" and not looks_like_html:
        return "This is not a complete HTML page."
    if extension == "html" and not re.search(r"</html>\s*\Z", content, re.IGNORECASE):
        return "This page is cut off: it does not end with </html>."
    if extension in ("css", "js") and content.lstrip()[:1] == "<":
        return f"This is HTML, not .{extension} code."
    if extension == "css":
        code = _CSS_TEXT.sub("", content)
        if "{" not in code or code.count("{") != code.count("}"):
            return "This stylesheet is not complete: it has no rules, or a { without its }."
    return None


def _storable(text: str) -> str:
    """Without the characters that Postgres refuses: NUL and halves of a surrogate pair."""
    return text.replace("\0", "").encode(errors="ignore").decode()


class LiveReader:
    """Follows an unfinished answer, to show the user what the AI is doing right now."""

    def __init__(self) -> None:
        self._text = ""

    def feed(self, piece: str) -> tuple[str, str] | None:
        """Return the stage and a line about it, or None while there is nothing to tell."""
        self._text += piece
        if written := _PATH.findall(self._text):
            return "writing", f"Writing {written[-1]}"
        if plan := _PLAN.search(self._text):
            items = _PLAN_ITEM.findall(plan[1])
            if items:
                return "planning", _storable(items[-1])[:100]
        return None
