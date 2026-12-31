from django.apps import AppConfig


class TestingConfig(AppConfig):
    name = "apps.testing"

    def ready(self) -> None:
        from apps.testing import jobs  # noqa: F401  Registers the handler.
