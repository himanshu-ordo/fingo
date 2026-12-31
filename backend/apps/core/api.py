"""The API's response format.

Success: {"data": ...}
Failure: {"error": {"code": "...", "message": "...", "details": ...}}
"""

from typing import Any

from django.http import HttpRequest, JsonResponse
from rest_framework import status
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler


class ServiceUnavailable(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = "A required service is unavailable. Try again shortly."
    default_code = "service_unavailable"


def success(data: Any, status_code: int = status.HTTP_200_OK) -> Response:
    return Response({"data": data}, status=status_code)


def error_body(code: str, message: str, details: Any = None) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, "details": details}}


def exception_handler(exc: Exception, context: dict[str, Any]) -> Response | None:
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
