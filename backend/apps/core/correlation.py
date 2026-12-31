"""One ID that follows a request through every log line and into its background jobs."""

import logging
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar

from django.http import HttpRequest, HttpResponse

HEADER = "X-Correlation-ID"

_current: ContextVar[uuid.UUID | None] = ContextVar("correlation_id", default=None)


def current() -> uuid.UUID:
    return _current.get() or uuid.uuid4()


@contextmanager
def use(value: uuid.UUID) -> Iterator[None]:
    token = _current.set(value)
    try:
        yield
    finally:
        _current.reset(token)


class CorrelationMiddleware:
    """Always makes its own ID: one sent by a client could be used to confuse the logs."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        value = uuid.uuid4()
        with use(value):
            response = self.get_response(request)
        response[HEADER] = str(value)
        return response


class LogFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.correlation_id = _current.get() or "-"
        return True
