"""What FINGO needs from an AI company. Nothing outside this package knows which one it is."""

from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal


@dataclass(frozen=True)
class Message:
    role: Literal["user", "assistant"]
    text: str


@dataclass(frozen=True)
class Prompt:
    system: str
    messages: tuple[Message, ...]
    schema: dict[str, Any]  # JSON Schema that the answer has to follow.


@dataclass(frozen=True)
class Answer:
    text: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    cut_off: bool = False  # The answer reached the maximum length and is not complete.


class AIError(Exception):
    """Base of everything that can go wrong with a provider."""


class AIUnavailable(AIError):
    """Busy, down or interrupted. The same request may work a little later."""


class AIQuotaExceeded(AIError):
    """No requests are left for today."""


class AIRefused(AIError):
    """The provider does not want to answer this request."""


class AIMisconfigured(AIError):
    """A wrong key, model or request. Only a developer can fix it."""


class AIProvider(ABC):
    name: str
    company: str | None = None  # Who receives what users write. The page tells them.

    def __init__(self, model: str) -> None:
        self.model = model

    @classmethod
    def from_settings(cls, model: str) -> "AIProvider":
        return cls(model)

    @abstractmethod
    def generate(self, prompt: Prompt, on_text: Callable[[str], None]) -> Answer:
        """Return the whole answer, and pass on each piece of it as it arrives."""

    @abstractmethod
    def check(self) -> None:
        """Raise AIError unless the key works and the model exists. Costs nothing."""
