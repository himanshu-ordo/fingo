"""The API's response format.

Success: {"data": ...}
A page of a list also has {"meta": {"count", "page", "pages"}}
Failure: {"error": {"code": "...", "message": "...", "details": ...}}
"""

import logging
from typing import Any

from django.db import InterfaceError, OperationalError
from django.http import HttpRequest, JsonResponse
from rest_framework import status
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

logger = logging.getLogger(__name__)


class ServiceUnavailable(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = "A required service is unavailable. Try again shortly."
    default_code = "service_unavailable"


class Conflict(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = "This was changed somewhere else."
    default_code = "conflict"


class Pagination(PageNumberPagination):
    def get_paginated_response(self, data: Any) -> Response:
        paginator = self.page.paginator
        meta = {
            "count": paginator.count,
            "page": self.page.number,
            "pages": paginator.num_pages,
        }
        return Response({"data": data, "meta": meta})


def success(data: Any, status_code: int = status.HTTP_200_OK) -> Response:
    return Response({"data": data}, status=status_code)


def error_body(code: str, message: str, details: Any = None) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, "details": details}}


def exception_handler(exc: Exception, context: dict[str, Any]) -> Response | None:
    if isinstance(exc, (OperationalError, InterfaceError)):
        logger.exception("The database does not answer")
        exc = ServiceUnavailable()
    response = drf_exception_handler(exc, context)
    if response is None:
        return None  # Unexpected error: Django logs it and calls server_error.

    if isinstance(exc, ValidationError):
        response.data = error_body("validation_error", "The request is invalid.", response.data)
    else:
        # DRF turns Http404 and PermissionDenied into API exceptions itself, so
        # the code is read from the response detail rather than from exc.
        detail = response.data.get("detail", "")
        response.data = error_body(getattr(detail, "code", "error"), str(detail))
    return response


def not_found(request: HttpRequest, exception: Exception) -> JsonResponse:
    return JsonResponse(error_body("not_found", "Not found."), status=404)


def server_error(request: HttpRequest) -> JsonResponse:
    return JsonResponse(error_body("server_error", "Something went wrong."), status=500)


def csrf_failure(request: HttpRequest, reason: str = "") -> JsonResponse:
    message = "Your session has expired. Reload the page and try again."
    return JsonResponse(error_body("csrf_failed", message), status=403)
