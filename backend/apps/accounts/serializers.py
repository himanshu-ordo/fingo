from typing import Any

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from apps.accounts.models import User


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "email"]


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField(
        max_length=254, error_messages={"blank": "Enter your email address."}
    )
    password = serializers.CharField(
        max_length=128,
        trim_whitespace=False,
        error_messages={"blank": "Enter a password."},
    )

    def validate_email(self, value: str) -> str:
        return User.objects.normalize_email(value)


class RegisterSerializer(LoginSerializer):
    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        try:
            validate_password(attrs["password"], user=User(email=attrs["email"]))
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"password": exc.messages}) from exc
        return attrs
