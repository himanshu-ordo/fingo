"""Connects FINGO to Supabase Storage. Run with `make storage`.

Asks for a secret key without showing it, creates one private bucket for production and one
for local development, and proves that a file can be saved, read back and deleted. The key is
written to backend/.env (local bucket) and backend/.env.storage (production bucket). Git
ignores both.
"""

import re
import sys
from pathlib import Path

import httpx
from prompt import ask_secret

URL = "https://wvruhqncgqiejyoowynf.supabase.co"
BACKEND = Path(__file__).resolve().parent.parent / "backend"
BUCKETS = {"fingo-assets": BACKEND / ".env.storage", "fingo-assets-dev": BACKEND / ".env"}
# The most that Supabase takes on its free plan, and MAX_ZIP_BYTES in apps/exports/export.py.
# For uploads, FINGO itself has a lower limit.
MAX_BYTES = 50 * 1024 * 1024


def check(response: httpx.Response) -> httpx.Response:
    if response.is_success:
        return response
    if response.status_code in (401, 403) or "Invalid Compact JWS" in response.text:
        sys.exit("Supabase rejected the key. Is it a secret key? Nothing was saved.")
    sys.exit(f"Supabase answered {response.status_code}: {response.text[:300]}")


def prepare(client: httpx.Client, bucket: str) -> None:
    """Create the bucket, or bring an existing one to the same private settings."""
    settings = {"id": bucket, "name": bucket, "public": False, "file_size_limit": MAX_BYTES}
    existing = {item["name"] for item in check(client.get("/bucket")).json()}
    if bucket in existing:
        check(client.put(f"/bucket/{bucket}", json=settings))
    else:
        check(client.post("/bucket", json=settings))

    content = b"FINGO storage check"
    check(client.post(f"/object/{bucket}/check.txt", content=content, headers={"x-upsert": "true"}))
    body = check(client.get(f"/object/authenticated/{bucket}/check.txt")).content
    check(client.request("DELETE", f"/object/{bucket}", json={"prefixes": ["check.txt"]}))
    if body != content:
        sys.exit(f"{bucket} returned a different file than was saved.")
    print(f"{bucket}: private, and saving, reading and deleting work")


def save(path: Path, bucket: str, key: str) -> None:
    text = path.read_text() if path.exists() else ""
    text = re.sub(r"(?m)^SUPABASE_(URL|SECRET_KEY|STORAGE_BUCKET)=.*\n?", "", text).rstrip("\n")
    path.touch(mode=0o600)
    path.chmod(0o600)
    path.write_text(
        f"{text}\n\nSUPABASE_URL={URL}\nSUPABASE_SECRET_KEY={key}\nSUPABASE_STORAGE_BUCKET={bucket}\n".lstrip()
    )


def main() -> None:
    key = ask_secret("Supabase secret key (starts with sb_secret_)").strip()
    with httpx.Client(
        base_url=f"{URL}/storage/v1",
        headers={"apikey": key, "Authorization": f"Bearer {key}"},
        timeout=20,
    ) as client:
        for bucket in BUCKETS:
            prepare(client, bucket)
    for bucket, path in BUCKETS.items():
        save(path, bucket, key)
    print("The key is saved for local development and ready for the host.")


if __name__ == "__main__":
    main()
