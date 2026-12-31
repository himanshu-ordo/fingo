"""A stand-in that needs no key and no network, for tests and for work on everything else."""

import json
import re
import time
from collections.abc import Callable
from html import escape
from typing import Any

from apps.ai.providers.base import AIProvider, Answer, Prompt

PIECES = 40
PAUSE_SECONDS = 0.03


class MockAIProvider(AIProvider):
    name = "mock"

    def generate(self, prompt: Prompt, on_text: Callable[[str], None]) -> Answer:
        message = prompt.messages[0].text
        text = json.dumps(_change(message) if "<request>" in message else _website(message))
        size = len(text) // PIECES + 1
        for start in range(0, len(text), size):
            on_text(text[start : start + size])
            time.sleep(PAUSE_SECONDS)
        return Answer(text=text, model="mock")

    def check(self) -> None:
        pass


def _between(tag: str, message: str) -> str:
    found = re.search(rf"<{tag}>\s*(.*?)\s*</{tag}>", message, re.DOTALL)
    return found[1] if found else ""


def _website(message: str) -> dict[str, Any]:
    title = escape(_between("goal", message))
    return {
        "summary": "A sample page made without a real AI.",
        "plan": ["A heading with your goal", "A button that reacts"],
        "files": [
            {
                "path": "index.html",
                "content": '<!doctype html>\n<html lang="en">\n<head>\n'
                '<meta charset="utf-8">\n<title>Sample</title>\n'
                '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
                '<link rel="stylesheet" href="css/style.css">\n</head>\n<body>\n'
                f"<h1>{title}</h1>\n<button>Say hello</button>\n"
                '<script src="js/script.js"></script>\n</body>\n</html>\n',
            },
            {"path": "css/style.css", "content": "h1 {\n  color: teal;\n}\n"},
            {
                "path": "js/script.js",
                "content": 'document.querySelector("button").onclick = () => {\n'
                '  document.querySelector("h1").textContent = "Hello!";\n};\n',
            },
        ],
    }


def _change(message: str) -> dict[str, Any]:
    """Adds the request to the start page as a paragraph."""
    page = re.search(r'<file path="index.html">\n(.*?)\n</file>', message, re.DOTALL)
    before, end, after = (page[1] if page else "").rpartition("</body>")
    paragraph = f"<p>{escape(_between('request', message))}</p>\n"
    return {
        "summary": "Added your request as a paragraph, without a real AI.",
        "plan": ["A new paragraph"],
        "files": [{"path": "index.html", "content": before + paragraph + end + after}],
        "deleted": [],
    }
