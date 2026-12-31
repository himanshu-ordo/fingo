"""Which files a project may contain, and how their paths may look.

The same rules apply to people and, later, to files written by the AI. A path that passes is
safe to use in a URL, in a ZIP archive and on Windows, macOS and Linux.
"""

import re
from dataclasses import dataclass

MAX_PATH_LENGTH = 200
MAX_DEPTH = 8
MAX_FILES = 200
MAX_TEXT_BYTES = 512 * 1024
MAX_ASSET_BYTES = 20 * 1024 * 1024
MAX_OWNER_ASSET_BYTES = 200 * 1024 * 1024

TEXT_TYPES = {
    "html": "text/html",
    "css": "text/css",
    "js": "text/javascript",
    "json": "application/json",
    "svg": "image/svg+xml",
    "txt": "text/plain",
    "md": "text/markdown",
}


@dataclass(frozen=True)
class AssetType:
    content_type: str
    signature: re.Pattern[bytes]  # What the first bytes of a real file of this type look like.


def _asset(content_type: str, signature: bytes) -> AssetType:
    return AssetType(content_type, re.compile(signature, re.DOTALL))


_JPEG = _asset("image/jpeg", rb"\xff\xd8\xff")
ASSET_TYPES = {
    "png": _asset("image/png", rb"\x89PNG\r\n\x1a\n"),
    "jpg": _JPEG,
    "jpeg": _JPEG,
    "gif": _asset("image/gif", rb"GIF8[79]a"),
    "webp": _asset("image/webp", rb"RIFF.{4}WEBP"),
    "woff2": _asset("font/woff2", rb"wOF2"),
    "mp4": _asset("video/mp4", rb".{4}ftyp"),
    "webm": _asset("video/webm", rb"\x1a\x45\xdf\xa3"),
}
SIGNATURE_BYTES = 16

# Letters, digits, dots, hyphens and underscores. No leading dot, so nothing is hidden and
# "." and ".." cannot appear. No trailing dot, which Windows drops.
_PART = re.compile(r"[A-Za-z0-9_-](?:[A-Za-z0-9._-]*[A-Za-z0-9_-])?")
_WINDOWS_DEVICE = re.compile(r"(?:con|prn|aux|nul|com[0-9]|lpt[0-9])(?:\..*)?", re.IGNORECASE)


class InvalidPath(ValueError):
    """The message is written for the user."""


def check_path(path: str) -> str:
    """Return the path unchanged, or raise InvalidPath."""
    if not path:
        raise InvalidPath("Give the file a name.")
    if len(path) > MAX_PATH_LENGTH:
        raise InvalidPath(f"Use at most {MAX_PATH_LENGTH} characters.")
    parts = path.split("/")
    if len(parts) > MAX_DEPTH:
        raise InvalidPath(f"Use at most {MAX_DEPTH - 1} folders inside each other.")
    for part in parts:
        if not _PART.fullmatch(part):
            raise InvalidPath(
                "Use only letters, digits, dots, hyphens and underscores, "
                "with / between folders. Names cannot start or end with a dot."
            )
        if _WINDOWS_DEVICE.fullmatch(part):
            raise InvalidPath(f"Windows does not allow the name {part}.")
    if extension_of(path) not in TEXT_TYPES | ASSET_TYPES:
        raise InvalidPath("Use one of these types: " + ", ".join(TEXT_TYPES | ASSET_TYPES) + ".")
    return path


def extension_of(path: str) -> str:
    name = path.rpartition("/")[2]
    return name.rpartition(".")[2].lower() if "." in name else ""


def find_clash(path: str, others: list[str]) -> str | None:
    """The existing path that this one cannot live next to, if any.

    Compared without upper and lower case, because Windows and macOS treat "Style.css" and
    "style.css" as one file. A name also cannot be a file and a folder at once.
    """
    wanted = path.lower()
    for other in others:
        existing = other.lower()
        if (
            wanted == existing
            or wanted.startswith(f"{existing}/")
            or existing.startswith(f"{wanted}/")
        ):
            return other
    return None
