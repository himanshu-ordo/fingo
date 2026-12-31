"""Internal execution service.

Coordinates previews of generated websites. It stores no project data: Django owns that, and
passes in whatever a preview needs.
"""

import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager, suppress
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, model_validator

from app import pages, testing
from app.config import get_settings
from app.security import require_internal_token
from app.sessions import Sessions, SiteFile

logger = logging.getLogger("uvicorn.error")

CLEAN_EVERY_SECONDS = 60
MAX_BODY_BYTES = 24 * 1024 * 1024


class Status(BaseModel):
    status: Literal["ok"] = "ok"


class NewFile(BaseModel):
    path: Annotated[str, Field(min_length=1, max_length=200)]
    content_type: Annotated[str, Field(pattern=r"^[a-z]+/[\w.+-]+$", max_length=60)]
    content: str | None = None
    link: Annotated[str | None, Field(pattern=r"^https?://[^\s]+$", max_length=4000)] = None

    @model_validator(mode="after")
    def in_one_place(self) -> "NewFile":
        if (self.content is None) == (self.link is None):
            raise ValueError("A file needs either content or a link.")
        return self


class NewPreview(BaseModel):
    files: Annotated[list[NewFile], Field(max_length=200)]


class Preview(BaseModel):
    path: str
    revision: int


def _site(preview: NewPreview) -> dict[str, SiteFile]:
    return {
        file.path: SiteFile(file.content_type, file.content, file.link) for file in preview.files
    }


health = APIRouter(prefix="/health", tags=["health"])
internal = APIRouter(
    prefix="/internal/v1", tags=["internal"], dependencies=[Depends(require_internal_token)]
)


@health.get("/live")
async def live() -> Status:
    return Status()


@internal.get("/ping")
async def ping() -> Status:
    """Lets Django verify both reachability and the shared token."""
    return Status()


@internal.put("/previews/{project_id}")
async def save_preview(project_id: UUID, preview: NewPreview, request: Request) -> Preview:
    """Start showing a website, or replace the files of the one that is shown."""
    sessions: Sessions = request.app.state.sessions
    session = sessions.save(str(project_id), _site(preview))
    return Preview(path=f"/p/{session.token}/", revision=session.revision)


@internal.post("/tests")
async def test_website(preview: NewPreview, request: Request) -> testing.Report:
    """Try a website in a real browser. Takes up to a few minutes."""
    try:
        return await testing.run(request.app.state.sessions, _site(preview))
    except testing.TesterError as exc:
        logger.exception("The test browser failed")
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "The test browser failed") from exc


@internal.delete("/previews/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def close_preview(project_id: UUID, request: Request) -> None:
    request.app.state.sessions.close(str(project_id))


async def _clean(sessions: Sessions) -> None:
    while True:
        await asyncio.sleep(CLEAN_EVERY_SECONDS)
        if count := sessions.clean():
            logger.info("Cleaned up %s expired previews, %s are left", count, len(sessions))


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    cleaner = asyncio.create_task(_clean(app.state.sessions))
    yield
    cleaner.cancel()
    with suppress(asyncio.CancelledError):
        await cleaner


async def _guard(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    """Refuses internal calls from the internet, and large bodies before they are read."""
    if request.url.path.startswith("/internal/"):
        public = get_settings().public_host
        if public and request.headers.get("host", "").split(":")[0] == public:
            return JSONResponse({"detail": "Not Found"}, status.HTTP_404_NOT_FOUND)
        length = request.headers.get("content-length", "0")
        if request.method in ("PUT", "POST") and (
            not length.isdigit() or int(length) > MAX_BODY_BYTES
        ):
            return JSONResponse({"detail": "Too large"}, status.HTTP_413_CONTENT_TOO_LARGE)
    return await call_next(request)


def create_app() -> FastAPI:
    settings = get_settings()  # Reads the environment now, so a bad config stops startup.
    app = FastAPI(
        title="FINGO execution service",
        openapi_url="/openapi.json" if settings.enable_docs else None,
        lifespan=_lifespan,
    )
    app.state.sessions = Sessions()
    app.middleware("http")(_guard)
    app.include_router(health)
    app.include_router(internal)
    app.include_router(pages.router)
    return app
