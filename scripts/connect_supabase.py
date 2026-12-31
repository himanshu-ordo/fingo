"""Connects FINGO to its Supabase database. Run with `make supabase`.

Asks for the database password without showing it, finds the right pooler, locks the
tables away from Supabase's public API and runs the migrations. The connection string is
saved to backend/.env.supabase (ignored by Git) and copied to the clipboard for Render.
"""

import getpass
import os
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote

import psycopg

PROJECT = "wvruhqncgqiejyoowynf"
REGION = "eu-west-1"
BACKEND = Path(__file__).resolve().parent.parent / "backend"
PROMPT = f"Database password for Supabase project {PROJECT}"

# Supabase grants its public API roles access to new tables. FINGO never uses that API,
# so take the access away before any table exists.
LOCK_DOWN = """
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM anon, authenticated;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM anon, authenticated;
ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM anon, authenticated;
ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON SEQUENCES FROM anon, authenticated;
"""
EXPOSED = """
SELECT count(*) FROM pg_tables WHERE schemaname = 'public' AND (
    has_table_privilege('anon', format('public.%I', tablename), 'SELECT, INSERT, UPDATE, DELETE')
    OR has_table_privilege(
        'authenticated', format('public.%I', tablename), 'SELECT, INSERT, UPDATE, DELETE'))
"""


def ask_password() -> str:
    if sys.stdin.isatty():
        return getpass.getpass(f"{PROMPT}: ")
    script = (
        f'text returned of (display dialog "{PROMPT}" default answer "" with hidden answer '
        'with title "FINGO" buttons {"Cancel", "Connect"} default button "Connect")'
    )
    result = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)  # noqa: S603, S607
    if result.returncode:
        sys.exit("Cancelled. Nothing was changed.")
    return result.stdout.rstrip("\n")


def find_pooler(password: str) -> str:
    errors = []
    for number in (0, 1):
        host = f"aws-{number}-{REGION}.pooler.supabase.com"
        url = (
            f"postgresql://postgres.{PROJECT}:{quote(password, safe='')}@{host}:5432/postgres"
            "?sslmode=require"
        )
        try:
            psycopg.connect(url, connect_timeout=10).close()
            print(f"Connected through {host}")
            return url
        except psycopg.OperationalError as exc:
            message = str(exc).replace(password, "***")
            if "password authentication failed" in message:
                sys.exit("Supabase rejected the password. Nothing was changed.")
            errors.append(f"{host}: {message}")
    sys.exit("Could not connect. Nothing was changed.\n" + "\n".join(errors))


def main() -> None:
    password = ask_password()
    if not password:
        sys.exit("No password given. Nothing was changed.")
    url = find_pooler(password)

    with psycopg.connect(url) as connection:
        connection.execute(LOCK_DOWN)
    subprocess.run(
        [sys.executable, "manage.py", "migrate"],
        cwd=BACKEND,
        env={**os.environ, "DATABASE_URL": url},
        check=True,
    )
    with psycopg.connect(url) as connection:
        exposed = connection.execute(EXPOSED).fetchone()[0]
    print(f"Tables readable or writable through the public API: {exposed}")
    if exposed:
        sys.exit("Some tables are exposed. Turn off the Data API in Supabase before deploying.")

    target = BACKEND / ".env.supabase"
    target.touch(mode=0o600)
    target.write_text(f"DATABASE_URL={url}\n")
    print(f"Saved to {target}")
    if sys.platform == "darwin":
        subprocess.run(["pbcopy"], input=url, text=True, check=True)  # noqa: S607
        print("Copied to the clipboard, ready to paste into Render as DATABASE_URL")


if __name__ == "__main__":
    main()
