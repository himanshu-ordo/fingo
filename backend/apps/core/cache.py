from typing import Any

from django.core.cache.backends import redis


class RedisCache(redis.RedisCache):
    """Closes its connections after every request.

    Redis checks on open connections every few minutes. Answering that counts as traffic, and
    the host lets a service sleep only when there is none.
    """

    def close(self, **kwargs: Any) -> None:
        for pool in self._cache._pools.values():
            pool.disconnect(inuse_connections=False)
