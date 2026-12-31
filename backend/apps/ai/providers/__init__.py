"""Chooses the AI provider from the settings.

To add one, write a subclass of AIProvider and add it to `_PROVIDERS`. Nothing else changes.
"""

from django.conf import settings

from apps.ai.providers.base import AIMisconfigured, AIProvider
from apps.ai.providers.gemini import GeminiAIProvider
from apps.ai.providers.mock import MockAIProvider

_PROVIDERS: dict[str, type[AIProvider]] = {
    provider.name: provider for provider in (GeminiAIProvider, MockAIProvider)
}


def is_enabled() -> bool:
    return bool(settings.AI_PROVIDER)


def company() -> str | None:
    provider = _PROVIDERS.get(settings.AI_PROVIDER)
    return provider.company if provider else None


def get_providers() -> list[AIProvider]:
    """One for each model in AI_MODEL, best first. The next one is for when the first is busy."""
    provider = _PROVIDERS.get(settings.AI_PROVIDER)
    if not provider:
        known = ", ".join(_PROVIDERS)
        raise AIMisconfigured(f"AI_PROVIDER is {settings.AI_PROVIDER!r}. Use one of: {known}.")
    models = [model.strip() for model in settings.AI_MODEL.split(",") if model.strip()]
    return [provider.from_settings(model) for model in models or [provider.name]]
