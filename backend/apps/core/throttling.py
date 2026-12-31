import hashlib
import logging
from typing import TYPE_CHECKING

import redis
from django.conf import settings
from rest_framework.request import Request
from rest_framework.throttling import SimpleRateThrottle

if TYPE_CHECKING:  # Django REST framework loads this file while it loads that one.
    from rest_framework.views import APIView

logger = logging.getLogger(__name__)


class Throttle(SimpleRateThrottle):
    """A rate limit that lets requests through when Redis is down.

    Losing the limit for a while is better than locking everyone out.
    """

    def allow_request(self, request: Request, view: "APIView") -> bool:
        try:
            return super().allow_request(request, view)
        except redis.RedisError:
            logger.exception("Rate limit %s skipped: Redis is unavailable", self.scope)
            return True

    def key(self, value: str) -> str:
        # Hashed, so that addresses and emails are not readable in Redis.
        digest = hashlib.sha256(value.encode()).hexdigest()
        return self.cache_format % {"scope": self.scope, "ident": digest}


class IpThrottle(Throttle):
    def get_cache_key(self, request: Request, view: "APIView") -> str:
        forwarded = request.META.get("HTTP_X_REAL_IP") if settings.TRUST_X_REAL_IP else None
        return self.key(forwarded or request.META.get("REMOTE_ADDR", ""))


class UserThrottle(Throttle):
    def get_cache_key(self, request: Request, view: "APIView") -> str:
        return self.key(str(request.user.pk))


class ApiThrottle(IpThrottle):
    """Far more than anyone needs who uses the app. By person, or by address if nobody signed in."""

    scope = "api"

    def get_cache_key(self, request: Request, view: "APIView") -> str:
        if request.user and request.user.is_authenticated:
            return self.key(str(request.user.pk))
        return super().get_cache_key(request, view)
