"""Checks a Gemini API key and the models with Google and saves them to backend/.env.

Run with `make gemini`. AI_MODEL=... make gemini chooses others: best first, with commas.
"""

import os
import re
import sys
from pathlib import Path

from prompt import ask_secret

BACKEND = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND))

from apps.ai.providers.base import AIError  # noqa: E402
from apps.ai.providers.gemini import GeminiAIProvider  # noqa: E402

ENV_FILE = BACKEND / ".env"
MODELS = os.environ.get("AI_MODEL", "gemini-3.8-flash,gemini-3.6-flash,gemini-3.5-flash-lite")


def main() -> None:
    key = ask_secret("Gemini API key").strip()
    try:
        for model in MODELS.split(","):
            GeminiAIProvider(model.strip(), key).check()
    except AIError as exc:
        sys.exit(f"Google said no. Nothing was changed.\n{str(exc).replace(key, '***')}")
    text = re.sub(r"(?m)^(AI_PROVIDER|AI_MODEL|GEMINI_API_KEY)=.*\n?", "", ENV_FILE.read_text())
    settings = f"AI_PROVIDER=gemini\nAI_MODEL={MODELS}\nGEMINI_API_KEY={key}\n"
    ENV_FILE.write_text(text.rstrip("\n") + "\n\n" + settings)
    ENV_FILE.chmod(0o600)
    print(f"The key works with {MODELS} and is saved in backend/.env.")


if __name__ == "__main__":
    main()
