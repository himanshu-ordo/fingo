"""The only way from the test browser to the internet.

A generated page may use fonts or pictures from other websites, but it must not reach anything
inside our own network. So this looks up each name itself, and connects only to public addresses.
"""

import asyncio
import contextlib
import ipaddress
import socket

LOOKUP_SECONDS = 5
CONNECT_SECONDS = 8


async def start() -> asyncio.Server:
    return await asyncio.start_server(_serve, "127.0.0.1", 0)


def is_public(address: str) -> bool:
    ip = ipaddress.ip_address(address)
    return ip.version == 4 and ip.is_global and not ip.is_multicast


async def _open(host: str) -> tuple[asyncio.StreamReader, asyncio.StreamWriter] | None:
    loop = asyncio.get_running_loop()
    async with asyncio.timeout(LOOKUP_SECONDS):
        found = await loop.getaddrinfo(host, 443, family=socket.AF_INET, type=socket.SOCK_STREAM)
    addresses = [entry[4][0] for entry in found]
    if not addresses or not all(is_public(address) for address in addresses):
        return None
    # Connects to the address that was checked. Looking the name up again could give another one.
    async with asyncio.timeout(CONNECT_SECONDS):
        return await asyncio.open_connection(addresses[0], 443)


async def _serve(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    other = None
    try:
        async with asyncio.timeout(LOOKUP_SECONDS):
            head = await reader.readuntil(b"\r\n\r\n")
        method, target, *_ = head.decode("latin-1").split(" ")
        host, _, port = target.rpartition(":")
        # Plain HTTP does not come as CONNECT. Browsers would not load it in a safe page anyway.
        if method == "CONNECT" and port == "443":
            other = await _open(host)
        if not other:
            writer.write(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\n\r\n")
            await writer.drain()
            return
        writer.write(b"HTTP/1.1 200 OK\r\n\r\n")
        await asyncio.gather(_copy(reader, other[1]), _copy(other[0], writer))
    except (OSError, ValueError, TimeoutError, asyncio.IncompleteReadError, UnicodeError):
        pass  # The browser reports that the address did not load.
    except asyncio.LimitOverrunError:
        pass
    finally:
        for one in (writer, other[1] if other else None):
            if one:
                one.close()


async def _copy(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    with contextlib.suppress(OSError):
        while data := await reader.read(64 * 1024):
            writer.write(data)
            await writer.drain()
    with contextlib.suppress(OSError):
        writer.write_eof()
