import subprocess
import sys


def sandbox_works() -> bool:
    """Chromium locks its pages in with user namespaces, which many container hosts turn off.
    Without them it would not start, unless it is told to do without."""
    if sys.platform != "linux":
        return True
    code = "import os; os.unshare(os.CLONE_NEWUSER)"
    command = [sys.executable, "-c", code]
    return subprocess.run(command, capture_output=True).returncode == 0  # noqa: S603
