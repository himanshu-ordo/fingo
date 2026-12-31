"""The kinds of background work that exist, and what runs each of them."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from apps.jobs.models import Job

Handler = Callable[[Job], dict[str, Any] | None]


class JobFailed(Exception):
    """Trying again would not help. The message is shown to the user."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class Kind:
    handler: Handler
    # Errors that may go away by themselves, such as a service that is down for a moment.
    # Everything else counts as permanent, because repeating a bug does not fix it.
    retry_on: tuple[type[Exception], ...]
    max_attempts: int


_kinds: dict[str, Kind] = {}


def job(
    name: str, *, retry_on: tuple[type[Exception], ...] = (), max_attempts: int = 5
) -> Callable[[Handler], Handler]:
    """Register the function that does this kind of job.

    It can run more than once for the same job, for example when a worker dies just before
    reporting success, so doing the work twice must give the same outcome as doing it once.
    """

    def register(handler: Handler) -> Handler:
        if name in _kinds:
            raise ValueError(f"There are two handlers for {name}.")
        _kinds[name] = Kind(handler, retry_on, max_attempts)
        return handler

    return register


def get(name: str) -> Kind | None:
    return _kinds.get(name)
