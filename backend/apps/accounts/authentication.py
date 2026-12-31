from rest_framework import authentication
from rest_framework.request import Request


class SessionAuthentication(authentication.SessionAuthentication):
    """Answers 401 rather than 403 when nobody is signed in, so clients can tell them apart."""

    def authenticate_header(self, request: Request) -> str:
        return "Session"
