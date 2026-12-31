"""Connections to Redis that end when nobody uses the site.

Opening one takes almost half a second on the host, so requests share them. But Redis checks on open
connections every few minutes. Answering that counts as traffic, and the host lets a service sleep
only when there is none.
"""

import logging
import threading
import time
from typing import Any

from celery import current_app
from django.core.cache.backends import redis
from django.utils.functional import cached_property

QUIET_SECONDS = 30.0

logger = logging.getLogger(__name__)
_pools: dict[int, Any] = {}
_lock = threading.Lock()
_last_used = 0.0
_waiting = False


class RedisCache(redis.RedisCache):
    @cached_property
    def _cache(self) -> Any:
        client = self._class(self._servers, **self._options)
        client._pools = _pools  # Django makes a cache for each thread, and they can share these.
        return client

    def close(self, **kwargs: Any) -> None:
        """Django calls this after every request."""
        global _last_used, _waiting
        with _lock:
            _last_used = time.monotonic()
            if _waiting:
                return
            _waiting = True
        threading.Thread(target=_close_when_quiet, name="redis-idle", daemon=True).start()


def _close_when_quiet() -> None:
    global _waiting
    while True:
        with _lock:
            left = _last_used + QUIET_SECONDS - time.monotonic()
            if left <= 0:
                _waiting = False
                break
        time.sleep(left)
    try:
        for pool in list(_pools.values()):
            pool.disconnect(inuse_connections=False)
        # These send jobs to the worker. They stay in their pool, and open again when they are used.
        for one in list(current_app._pool._resource.queue) if current_app._pool else []:
            current_app._pool.collect_resource(one)
    except Exception:
        logger.exception("Idle connections could not be closed")
