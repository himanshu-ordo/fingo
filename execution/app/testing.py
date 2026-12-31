"""Has a website tested in a real browser, which is a process and a user of its own.

The browser gets a private copy of the website under an address that only it knows, so a test and
the user's own preview cannot disturb each other. It gets nothing else.
"""

import asyncio
import json
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import BaseModel, Field, ValidationError

from app.config import get_settings
from app.sessions import Sessions, SiteFile

# Tests wait for each other, so this is long enough for two.
LONGEST_SECONDS = 210
Size = Literal["computer", "phone"]
Text = Annotated[str, Field(max_length=400)]


class TesterError(Exception):
    """There was no usable report."""


class Problem(BaseModel):
    check: Literal["loading", "scripts", "phone", "controls"]
    level: Literal["problem", "hint"]
    page: Text
    message: Text
    path: Text | None
    line: int | None


class Visit(BaseModel):
    page: Text
    title: Text
    pictures: dict[Size, Annotated[str, Field(max_length=4_000_000)]]


class Report(BaseModel):
    """Generated code ran where this comes from, so nothing in it is taken for granted."""

    pages: Annotated[list[Visit], Field(max_length=10)]
    problems: Annotated[list[Problem], Field(max_length=100)]
    tried: int
    skipped: Annotated[list[Text], Field(max_length=200)]


async def run(sessions: Sessions, files: dict[str, SiteFile]) -> Report:
    settings = get_settings()
    name = f"test {uuid4()}"
    session = sessions.save(name, files)
    pages = [path for path, file in files.items() if file.content_type == "text/html"]
    pages.sort(key=lambda path: (path != "index.html", path.count("/"), path))
    request = {"url": f"{settings.own_url}/p/{session.token}/", "pages": pages}
    try:
        async with asyncio.timeout(LONGEST_SECONDS):
            answer = await _ask(settings.tester_port, request)
        return Report.model_validate_json(answer)
    except (OSError, TimeoutError, ValidationError) as exc:
        raise TesterError(repr(exc)[:500]) from exc
    finally:
        sessions.close(name)


async def _ask(port: int, request: dict[str, object]) -> bytes:
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    try:
        writer.write(json.dumps(request).encode() + b"\n")
        await writer.drain()
        return await reader.read()
    finally:
        writer.close()
