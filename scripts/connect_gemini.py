"""Checks a Gemini API key with Google and saves it to backend/.env. Run with `make gemini`."""

import re
import sys
from pathlib import Path

import httpx
from prompt import ask_secret

API = "https://generativelanguage.googleapis.com/v1beta"
ENV_FILE = Path(__file__).resolve().parent.parent / "backend" / ".env"


def flash_models(key: str) -> list[str]:
    """Every Flash model this key can use to generate text."""
    headers = {"x-goog-api-key": key}  # In a header, so it never lands in a log as part of a URL.
    response = httpx.get(f"{API}/models", headers=headers, params={"pageSize": 1000}, timeout=20)
    if response.status_code in (400, 401, 403):
        reason = response.json().get("error", {}).get("message", "").replace(key, "***")
        sys.exit(f"Google rejected the key. Nothing was changed.\n{reason}")
    response.raise_for_status()
    return [
        model["name"].removeprefix("models/")
        for model in response.json()["models"]
        if "flash" in model["name"] and "generateContent" in model["supportedGenerationMethods"]
    ]


def main() -> None:
    key = ask_secret("Gemini API key").strip()
    models = flash_models(key)
    text = re.sub(r"(?m)^GEMINI_API_KEY=.*\n?", "", ENV_FILE.read_text()).rstrip("\n")
    ENV_FILE.write_text(f"{text}\n\nGEMINI_API_KEY={key}\n")
    ENV_FILE.chmod(0o600)
    print("The key works and is saved in backend/.env. Flash models it can use:")
    print("\n".join(f"  {model}" for model in models))


if __name__ == "__main__":
    main()
