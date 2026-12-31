"""Reads what the AI wrote. Nothing in it is trusted until it has passed through here."""

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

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

# A comment that stands for code, such as "/* ... rest of the styles stays the same ... */".
_LEFT_OUT = re.compile(
    r"(?:/\*|//|<!--|\{/\*)[^\n]{0,40}?"
    r"(?:\brest of (?:the|your)\b|\bunchanged\b|\bsame as before\b"
    r"|\b(?:existing|remaining|other|previous) "
    r"(?:code|styles?|css|rules|content|html|sections?|functions?|markup)\b"
    r"(?=[^\n]{0,20}(?:\.\.\.|…|\bhere\b|\bstays?\b|\bremains?\b|\bgoes\b)))",
    re.IGNORECASE,
)


class BadOutput(Exception):
    """The answer cannot be used. The problems are written for the AI, to try once more."""

    def __init__(self, *problems: str) -> None:
        super().__init__("; ".join(problems))
        self.problems = list(problems)


class NothingChanged(Exception):
    """The AI decided against a change. The message is its reason, and may be empty."""


@dataclass(frozen=True)
class Site:
    """New or changed files. For a new website, that is all of them."""

    summary: str
    files: dict[str, str]
    deleted: tuple[str, ...] = ()


def read_site(answer: Answer, assets: Sequence[str]) -> Site:
    """A whole new website. `assets` are the paths of the files that the user uploaded."""
    data, items = _read_json(answer)
    if not items:
        raise BadOutput('The answer needs a list called "files" with at least one file.')
    files, problems = _read_files(items, assets)
    if "index.html" not in files:
        problems.append("index.html is missing.")
    if problems:
        raise BadOutput(*problems)
    return Site(_summary(data), files)


def read_change(answer: Answer, texts: dict[str, str], assets: Sequence[str]) -> Site:
    """What to change in a website. `texts` are the files that the AI was shown."""
    data, items = _read_json(answer)
    deleted = data.get("deleted") or []
    if not isinstance(deleted, list) or not all(isinstance(path, str) for path in deleted):
        raise BadOutput('"deleted" has to be a list of paths.')
    written = {item["path"] for item in items if isinstance(item, dict) and _is_text(item, "path")}
    problems = [
        f"{path[:100]!r} cannot be deleted."
        for path in deleted
        if path not in texts or path == "index.html" or path in written
    ]
    staying = [path for path in [*texts, *assets] if path not in written and path not in deleted]
    files, more = _read_files(items, staying)
    problems += more
    for path, content in files.items():
        # Told not to, but an AI may still do it, and saving that would lose the user's code.
        left_out = _LEFT_OUT.search(content)
        if left_out and left_out[0] not in texts.get(path, ""):
            problems.append(
                f"{path!r}: Code is left out at {left_out[0][:100]!r}. Write all of it."
            )
    if problems:
        raise BadOutput(*problems)
    files = {path: content for path, content in files.items() if texts.get(path) != content}
    if not files and not deleted:
        raise NothingChanged(_summary(data))
    return Site(_summary(data), files, tuple(dict.fromkeys(deleted)))


def _read_json(answer: Answer) -> tuple[dict[str, Any], list[Any]]:
    if answer.cut_off:
        raise BadOutput("The answer was too long and was cut off. Write much less code.")
    try:
        data = json.loads(answer.text)
    except (json.JSONDecodeError, RecursionError) as exc:
        raise BadOutput("The answer is not valid JSON.") from exc
    items = data.get("files") if isinstance(data, dict) else None
    if not isinstance(items, list):
        raise BadOutput('The answer needs a list called "files" with at least one file.')
    if len(items) > MAX_FILES:
        raise BadOutput(f"There are {len(items)} files. Use at most {MAX_FILES}.")
    return data, items


def _read_files(items: list[Any], others: Sequence[str]) -> tuple[dict[str, str], list[str]]:
    """`others` are the paths that these files have to fit next to."""
    files: dict[str, str] = {}
    problems: list[str] = []
    for item in items:
        if (
            not isinstance(item, dict)
            or not _is_text(item, "path")
            or not _is_text(item, "content")
        ):
            problems.append('Every file needs a "path" and a "content", both as text.')
        elif problem := _check_file(item["path"], item["content"], [*others, *files]):
            problems.append(f"{item['path'][:100]!r}: {problem}")
        else:
            files[item["path"]] = item["content"]
    return files, problems


def _is_text(item: dict[str, Any], name: str) -> bool:
    return isinstance(item.get(name), str)


def _summary(data: dict[str, Any]) -> str:
    summary = data.get("summary")
    summary = " ".join(summary.split()) if isinstance(summary, str) else ""
    return _storable(summary)[:MAX_SUMMARY]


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
