from django.contrib.auth import authenticate, login, logout
from django.db import IntegrityError, transaction
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from rest_framework import status
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.accounts.serializers import LoginSerializer, RegisterSerializer, UserSerializer
from apps.core.api import success
from apps.core.throttling import IpThrottle, Throttle


class RegisterIpThrottle(IpThrottle):
    scope = "register_ip"


class LoginIpThrottle(IpThrottle):
    scope = "login_ip"


class LoginEmailThrottle(Throttle):
    """Slows down guessing one account's password from many addresses."""

    scope = "login_email"

    def get_cache_key(self, request: Request, view: APIView) -> str | None:
        email = request.data.get("email") if isinstance(request.data, dict) else None
        return self.key(User.objects.normalize_email(email)) if isinstance(email, str) else None


class WrongCredentials(APIException):
    status_code = status.HTTP_400_BAD_REQUEST
    default_detail = "That email and password do not match an account."
    default_code = "wrong_credentials"


@method_decorator(ensure_csrf_cookie, name="dispatch")
class SessionView(APIView):
    """Who is signed in, if anyone. The app calls this first, which also sets the CSRF cookie."""

    permission_classes = [AllowAny]

    def get(self, request: Request) -> Response:
        user = request.user if request.user.is_authenticated else None
        return success({"user": UserSerializer(user).data if user else None})


# DRF checks CSRF only for signed-in users. These two are used before that, and
# without the check another site could sign a visitor in to an account it controls.
@method_decorator(csrf_protect, name="dispatch")
class RegisterView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [RegisterIpThrottle]

    def post(self, request: Request) -> Response:
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            with transaction.atomic():
                user = User.objects.create_user(**serializer.validated_data)
        except IntegrityError as exc:
            message = "An account with this email already exists. Log in instead."
            raise ValidationError({"email": [message]}) from exc
        login(request._request, user)
        return success({"user": UserSerializer(user).data}, status.HTTP_201_CREATED)


@method_decorator(csrf_protect, name="dispatch")
class LoginView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [LoginIpThrottle, LoginEmailThrottle]

    def post(self, request: Request) -> Response:
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        credentials = serializer.validated_data
        user = authenticate(
            request._request, username=credentials["email"], password=credentials["password"]
        )
        if user is None:
            raise WrongCredentials
        login(request._request, user)
        return success({"user": UserSerializer(user).data})


class LogoutView(APIView):
    def post(self, request: Request) -> Response:
        logout(request._request)
        return success({"user": None})
