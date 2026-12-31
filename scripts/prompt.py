"""Asks for a secret without showing it: in the terminal, or in a macOS dialog without one."""

import getpass
import subprocess
import sys


def ask_secret(question: str) -> str:
    if sys.stdin.isatty():
        secret = getpass.getpass(f"{question}: ")
    else:
        script = (
            f'text returned of (display dialog "{question}" default answer "" with hidden answer '
            'with title "FINGO" buttons {"Cancel", "Save"} default button "Save")'
        )
        command = ["osascript", "-e", script]
        result = subprocess.run(command, capture_output=True, text=True)  # noqa: S603
        if result.returncode:
            sys.exit("Cancelled. Nothing was changed.")
        secret = result.stdout.rstrip("\n")
    if not secret:
        sys.exit("Nothing was entered. Nothing was changed.")
    return secret
