"""Finds mistakes in a website's files without running any of them."""

import json
import posixpath
import re
from collections.abc import Iterator
from html.parser import HTMLParser
from typing import Any
from urllib.parse import unquote, urlsplit

MAX_PROBLEMS = 100

_LINK_ATTRIBUTES = {
    "a": ("href",),
    "link": ("href",),
    "script": ("src",),
    "img": ("src",),
    "source": ("src",),
    "video": ("src", "poster"),
    "audio": ("src",),
    "iframe": ("src",),
    "form": ("action",),
}
# Written so that hostile text cannot make them slow: nothing is scanned twice, and links are
# limited in length. As in browsers, a comment without an end reaches to the end of the file.
_CSS_COMMENT = re.compile(r"/\*.*?(?:\*/|\Z)", re.DOTALL)
_CSS_LINK = re.compile(
    r"""url\(\s*+(?P<q>["']?)(?P<url>[^"'()]{1,1000}+)(?P=q)\s*+\)|@import\s++["'](?P<import>[^"']{1,1000}+)["']""",
    re.IGNORECASE,
)


def find_problems(files: dict[str, str]) -> list[dict[str, Any]]:
    """`files` maps each path to its text. Images and other assets have empty text."""
    problems = []
    if "index.html" not in files:
        message = "There is no index.html, so the site has no start page."
        problems.append({"path": None, "line": None, "message": message})
    known = {path.lower(): path for path in files}
    for path, text in sorted(files.items()):
        for line, message in _problems_in(path, text, known):
            problems.append({"path": path, "line": line, "message": message})
            if len(problems) == MAX_PROBLEMS:
                return problems
    return problems


def _problems_in(path: str, text: str, known: dict[str, str]) -> Iterator[tuple[int, str]]:
    extension = path.rpartition(".")[2].lower()
    if extension == "json":
        try:
            json.loads(text)
        except (json.JSONDecodeError, RecursionError) as exc:
            yield getattr(exc, "lineno", 1), "This is not valid JSON."
        return
    links = {"html": _html_links, "css": _css_links}.get(extension)
    for line, link in links(text) if links else ():
        if problem := _check_link(path, link, known):
            yield line, problem


def _html_links(text: str) -> Iterator[tuple[int, str]]:
    found: list[tuple[int, str]] = []

    class Parser(HTMLParser):
        def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
            for name, value in attrs:
                if value and name in _LINK_ATTRIBUTES.get(tag, ()):
                    found.append((self.getpos()[0], value))

    parser = Parser()
    parser.feed(text)
    parser.close()
    yield from found


def _css_links(text: str) -> Iterator[tuple[int, str]]:
    # Comments become blank lines, so that line numbers stay right.
    text = _CSS_COMMENT.sub(lambda match: "\n" * match[0].count("\n"), text)
    for match in _CSS_LINK.finditer(text):
        yield text.count("\n", 0, match.start()) + 1, match["url"] or match["import"]


def _check_link(source: str, link: str, known: dict[str, str]) -> str | None:
    try:
        parts = urlsplit(link.strip())
    except ValueError:
        return f"{link[:100]} is not a valid address."
    if parts.scheme or parts.netloc or not parts.path:
        return None  # Another website, an email address, or a place on the same page.
    path = unquote(parts.path)
    base = "" if path.startswith("/") else posixpath.dirname(source)
    target = posixpath.normpath(posixpath.join(base, path.lstrip("/")))
    if target.startswith(".."):
        return f"{link[:100]} points outside the project."
    if target == "." or path.endswith("/"):
        target = posixpath.normpath(f"{target}/index.html")
    actual = known.get(target.lower())
    if actual is None:
        return f"{link[:100]} does not exist."
    if actual != target:
        return f"{link[:100]} is written differently from the file name, {actual}."
    return None
