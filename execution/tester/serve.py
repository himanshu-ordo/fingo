"""Waits for test requests and starts a fresh browser for each of them.

This runs as a user of its own, because it is the only place on our side where generated code
runs. It knows no secrets. It gets the address of one website and gives back what it saw. Between
tests there is no browser, so it takes hardly any memory.
"""

import asyncio
import logging
import os
import signal
import sys
from importlib.util import find_spec
from itertools import chain
from pathlib import Path

from tester.sandbox import sandbox_works

HOST, PORT = "127.0.0.1", 8200
LONGEST_SECONDS = 100
MAX_REPORT_BYTES = 24 * 1024 * 1024

logger = logging.getLogger("tester")
_one_at_a_time = asyncio.Lock()


async def _serve(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    try:
        async with asyncio.timeout(5):
            request = await reader.readline()
        if not request:
            return  # Somebody only looked whether this is here.
        async with _one_at_a_time:
            report = await _browse(request)
        writer.write(report)
        await writer.drain()
    except (OSError, ValueError, TimeoutError):
        logger.exception("The test failed")
    finally:
        writer.close()


async def _browse(request: bytes) -> bytes:
    """Empty if it did not work, so that whoever asked can try again."""
    process = await asyncio.create_subprocess_exec(
        *(sys.executable, "-m", "tester.browse"),
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        start_new_session=True,
    )
    try:
        async with asyncio.timeout(LONGEST_SECONDS):
            report, _ = await process.communicate(request)
        if process.returncode or len(report) > MAX_REPORT_BYTES:
            logger.error("The browser ended with %s, %s bytes", process.returncode, len(report))
            return b""
        return report
    except TimeoutError:
        logger.error("The browser took too long")
        return b""
    finally:
        # The browser has processes of its own, and none may be left over.
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
        await process.wait()
        await asyncio.to_thread(give_memory_back)


def give_memory_back() -> None:
    """Linux keeps the files of the browser in memory for the next start. That is 300 MB, which the
    host counts and charges for all month, and starting without them takes only a moment longer."""
    browsers = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
    playwright = find_spec("playwright")
    if not browsers or not playwright or not playwright.origin or not hasattr(os, "posix_fadvise"):
        return
    # Playwright brings its own Node, which is almost as large as the browser.
    driver = Path(playwright.origin).parent / "driver"
    for path in chain(Path(browsers).rglob("*"), driver.rglob("*")):
        if path.is_symlink() or not path.is_file():
            continue
        try:
            file = os.open(path, os.O_RDONLY)
        except OSError:
            continue
        try:
            os.posix_fadvise(file, 0, 0, os.POSIX_FADV_DONTNEED)
        finally:
            os.close(file)
    logger.info("Memory in use after the test: %s", memory_in_use())


def memory_in_use(folder: Path = Path("/sys/fs/cgroup")) -> str:
    try:
        total = int((folder / "memory.current").read_text())
        parts = dict(line.split() for line in (folder / "memory.stat").read_text().splitlines())
        return f"{total >> 20} MB, of which {int(parts['file']) >> 20} MB are files"
    except (OSError, ValueError, KeyError):
        return "unknown"


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    server = await asyncio.start_server(_serve, HOST, PORT)
    logger.info("Ready. The browser's own sandbox is %s", "on" if sandbox_works() else "off")
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
