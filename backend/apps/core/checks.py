"""Connectivity checks for the services Django depends on.

Failures are logged in full but reported only as "error", because connection
errors can contain hostnames and usernames.
"""

import logging
from collections.abc import Callable
from typing import Literal

import redis
from django.conf import settings
from django.db import connection

from apps.core import execution_client

logger = logging.getLogger(__name__)

CheckStatus = Literal["ok", "error"]


def check_database() -> None:
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
        cursor.fetchone()


def check_redis() -> None:
    with redis.Redis.from_url(
        settings.REDIS_URL, socket_connect_timeout=2, socket_timeout=2
    ) as client:
        client.ping()


def check_execution() -> None:
    execution_client.ping()


def run(checks: dict[str, Callable[[], None]]) -> dict[str, CheckStatus]:
    results: dict[str, CheckStatus] = {}
    for name, check in checks.items():
        try:
            check()
            results[name] = "ok"
        except Exception:
            logger.exception("Health check failed: %s", name)
            results[name] = "error"
    return results
