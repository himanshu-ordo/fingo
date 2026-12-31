from typing import Any

from django.core.management.base import BaseCommand, CommandError

from apps.ai.providers import get_providers, is_enabled
from apps.ai.providers.base import AIError, AIUnavailable


class Command(BaseCommand):
    help = "Checks that the AI key works and that the models exist. Runs before each deploy."

    def handle(self, *args: Any, **options: Any) -> None:
        if not is_enabled():
            self.stdout.write("AI_PROVIDER is not set, so building with AI is off.")
            return
        try:
            for provider in get_providers():
                provider.check()
                self.stdout.write(f"{provider.name} works with {provider.model}")
        except AIUnavailable as exc:
            # The provider being down for a moment is no reason to stop a deploy.
            self.stderr.write(f"Not checked: {exc}")
        except AIError as exc:
            raise CommandError(str(exc)) from exc
