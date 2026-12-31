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
