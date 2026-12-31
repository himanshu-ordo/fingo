"""Google Gemini, through its REST API."""

import json
import logging
import time
from collections.abc import Callable, Iterator
from typing import Any

import httpx
from django.conf import settings

from apps.ai.providers.base import (
    AIMisconfigured,
    AIProvider,
    AIQuotaExceeded,
    AIRefused,
    AIUnavailable,
    Answer,
    Prompt,
)

logger = logging.getLogger(__name__)

API = "https://generativelanguage.googleapis.com/v1beta/models"
# Between two pieces of an answer. The first took up to 30 seconds in our tests.
SILENCE_SECONDS = 60
# Normal is about a minute. Three models and a repair have to fit in a job's 9 minutes.
TOTAL_SECONDS = 130
MAX_OUTPUT_TOKENS = 32_768
MAX_ANSWER_CHARS = 2_000_000

_REFUSALS = {"SAFETY", "RECITATION", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII", "LANGUAGE"}


class GeminiAIProvider(AIProvider):
    name = "gemini"
    company = "Google Gemini"

    def __init__(self, model: str, api_key: str) -> None:
        super().__init__(model)
        # In a header, so that the key never shows up in a log as part of an address.
        self._headers = {"x-goog-api-key": api_key}

    @classmethod
    def from_settings(cls, model: str) -> "GeminiAIProvider":
        if not settings.GEMINI_API_KEY:
            raise AIMisconfigured("Gemini needs GEMINI_API_KEY.")
        return cls(model, settings.GEMINI_API_KEY)

    def generate(self, prompt: Prompt, on_text: Callable[[str], None]) -> Answer:
        parts: list[str] = []
        length = 0
        finish = ""
        usage: dict[str, Any] = {}
        for chunk in self._stream(prompt):
            if blocked := chunk.get("promptFeedback", {}).get("blockReason"):
                raise AIRefused(f"Prompt blocked: {blocked}")
            usage = chunk.get("usageMetadata") or usage
            for candidate in chunk.get("candidates", [])[:1]:
                for part in candidate.get("content", {}).get("parts", []):
                    if part.get("text") and not part.get("thought"):
                        parts.append(part["text"])
                        length += len(part["text"])
                        on_text(part["text"])
                finish = candidate.get("finishReason") or finish
            if length > MAX_ANSWER_CHARS:
                raise AIUnavailable("The answer does not end")
        if finish in _REFUSALS:
            raise AIRefused(f"Answer stopped: {finish}")
        if finish not in ("STOP", "MAX_TOKENS"):
            # Streams sometimes just stop. What arrived so far is not a complete answer.
            raise AIUnavailable(f"Answer ended early: {finish or 'no reason given'}")
        return Answer(
            text="".join(parts),
            model=self.model,
            input_tokens=usage.get("promptTokenCount", 0),
            output_tokens=usage.get("candidatesTokenCount", 0) + usage.get("thoughtsTokenCount", 0),
            cut_off=finish == "MAX_TOKENS",
        )

    def check(self) -> None:
        try:
            response = httpx.get(f"{API}/{self.model}", headers=self._headers, timeout=20)
        except httpx.HTTPError as exc:
            raise AIUnavailable(repr(exc)) from exc
        _raise_for_status(response)
        if "generateContent" not in response.json().get("supportedGenerationMethods", []):
            raise AIMisconfigured(f"{self.model} cannot generate text")

    def _stream(self, prompt: Prompt) -> Iterator[dict[str, Any]]:
        deadline = time.monotonic() + TOTAL_SECONDS
        roles = {"user": "user", "assistant": "model"}
        body = {
            "systemInstruction": {"parts": [{"text": prompt.system}]},
            "contents": [
                {"role": roles[message.role], "parts": [{"text": message.text}]}
                for message in prompt.messages
            ],
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseJsonSchema": prompt.schema,
                "maxOutputTokens": MAX_OUTPUT_TOKENS,
                "thinkingConfig": {"thinkingLevel": "LOW"},  # Needs Gemini 3 or later.
            },
        }
        try:
            with httpx.stream(
                "POST",
                f"{API}/{self.model}:streamGenerateContent",
                params={"alt": "sse"},
                headers=self._headers,
                json=body,
                timeout=httpx.Timeout(10, read=SILENCE_SECONDS),
            ) as response:
                if not response.is_success:
                    response.read()
                    _raise_for_status(response)
                for line in response.iter_lines():
                    if time.monotonic() > deadline:
                        raise AIUnavailable(f"No complete answer in {TOTAL_SECONDS} seconds")
                    if line.startswith("data:"):
                        yield json.loads(line[5:])
        except (httpx.HTTPError, json.JSONDecodeError) as exc:
            raise AIUnavailable(repr(exc)) from exc


def _raise_for_status(response: httpx.Response) -> None:
    status = response.status_code
    if response.is_success:
        return
    detail = f"{status} {response.text[:1000]}"
    if status == 429 and _is_daily_limit(response):
        raise AIQuotaExceeded(detail)
    if status in (408, 429) or status >= 500:
        raise AIUnavailable(detail)
    raise AIMisconfigured(detail)


def _is_daily_limit(response: httpx.Response) -> bool:
    try:
        details = response.json()["error"].get("details", [])
        quotas = [v.get("quotaId", "") for d in details for v in d.get("violations", [])]
    except (ValueError, KeyError, AttributeError, TypeError):
        return False
    return any("PerDay" in quota for quota in quotas)
