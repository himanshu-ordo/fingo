"""Internal execution service.

Coordinates sandboxes and previews (from Phase 7). It stores no project data:
Django owns that, and passes in whatever an execution needs.
"""

from typing import Literal

from fastapi import APIRouter, Depends, FastAPI
from pydantic import BaseModel

from app.config import get_settings
from app.security import require_internal_token


class Status(BaseModel):
    status: Literal["ok"] = "ok"


health = APIRouter(prefix="/health", tags=["health"])
internal = APIRouter(
    prefix="/internal/v1", tags=["internal"], dependencies=[Depends(require_internal_token)]
)


@health.get("/live")
def live() -> Status:
    return Status()


@internal.get("/ping")
def ping() -> Status:
    """Lets Django verify both reachability and the shared token."""
    return Status()


def create_app() -> FastAPI:
    settings = get_settings()  # Reads the environment now, so a bad config stops startup.
    app = FastAPI(
        title="FINGO execution service",
        openapi_url="/openapi.json" if settings.enable_docs else None,
    )
    app.include_router(health)
    app.include_router(internal)
    return app
