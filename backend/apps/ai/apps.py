from django.apps import AppConfig


class AIConfig(AppConfig):
    name = "apps.ai"

    def ready(self) -> None:
        from apps.ai import jobs  # noqa: F401  Registers the handler.
