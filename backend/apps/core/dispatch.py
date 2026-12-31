"""The one place where the API hands work to Celery."""

import logging
from typing import Any

import redis
from celery import Task
from celery.result import AsyncResult
from kombu.exceptions import OperationalError

from apps.core.api import ServiceUnavailable

logger = logging.getLogger(__name__)


def dispatch(task: Task, *args: Any, **kwargs: Any) -> AsyncResult:
    """Queue a task, or answer 503 if Redis is unreachable."""
    try:
        return task.delay(*args, **kwargs)
    except (OperationalError, redis.RedisError, RuntimeError) as exc:
        # Celery raises a bare RuntimeError when it cannot reach the result
        # backend, which it contacts before the broker.
        logger.exception("Could not queue %s", task.name)
        raise ServiceUnavailable from exc
