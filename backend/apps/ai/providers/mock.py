"""A stand-in that needs no key and no network, for tests and for work on everything else."""

import json
import re
import time
from collections.abc import Callable
from html import escape

from apps.ai.providers.base import AIProvider, Answer, Prompt

PIECES = 40
PAUSE_SECONDS = 0.03


class MockAIProvider(AIProvider):
    name = "mock"

    def generate(self, prompt: Prompt, on_text: Callable[[str], None]) -> Answer:
        goal = re.search(r"<goal>\s*(.*?)\s*</goal>", prompt.messages[0].text, re.DOTALL)
        title = escape(goal[1] if goal else "Your website")
        text = json.dumps(
            {
                "summary": "A sample page made without a real AI.",
                "plan": ["A heading with your goal", "A button that reacts"],
                "files": [
                    {
                        "path": "index.html",
                        "content": '<!doctype html>\n<html lang="en">\n<head>\n'
                        '<meta charset="utf-8">\n<title>Sample</title>\n'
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
        )
        size = len(text) // PIECES + 1
        for start in range(0, len(text), size):
            on_text(text[start : start + size])
            time.sleep(PAUSE_SECONDS)
        return Answer(text=text, model="mock")

    def check(self) -> None:
        pass
