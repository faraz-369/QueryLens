"""Load Chinook into a Neon (PostgreSQL) database and create a read-only app role.

Run once from your machine with the Neon *owner* connection string:

    $env:NEON_ADMIN_URL = "postgresql://<owner>:<password>@<host>/<db>?sslmode=require"
    python -m scripts.setup_neon            # load data (skips if tables exist) + create role
    python -m scripts.setup_neon --reset    # drop and reload the Chinook tables first

It then:
1. creates the 11 Chinook tables, foreign keys and indexes, and inserts the data;
2. creates (or updates) the login role ``querypilot_reader`` with SELECT-only grants,
   ``default_transaction_read_only = on`` and a 5 s ``statement_timeout``;
3. proves the role can read but cannot write;
4. prints the DATABASE_URL to give Render (password shown once; store it as a secret).

The owner URL is used only by this script. The application must use the reader URL.
"""
from __future__ import annotations

import argparse
import os
import re
import secrets
import sys
from pathlib import Path
from urllib.parse import quote, urlsplit, urlunsplit

from scripts.build_chinook_sqlite import DEFAULT_SOURCE, split_statements

READER_ROLE = "querypilot_reader"
CHINOOK_TABLES = (
    "playlist_track", "invoice_line", "track", "invoice", "customer", "employee",
    "album", "artist", "genre", "media_type", "playlist",
)
_SKIP = re.compile(r"^\s*(DROP\s+DATABASE|CREATE\s+DATABASE|\\c)\b", re.IGNORECASE)


def chinook_statements(source: Path = DEFAULT_SOURCE) -> list[str]:
    """Statements from the upstream script, without database-level commands."""
    text = re.sub(r"/\*.*?\*/", "", source.read_text(encoding="utf-8"), flags=re.DOTALL)
    return [stmt for stmt in split_statements(text) if not _SKIP.match(stmt)]


def reader_url(admin_url: str, password: str, role: str = READER_ROLE) -> str:
    parts = urlsplit(admin_url)
    host = parts.hostname or ""
    if parts.port:
        host = f"{host}:{parts.port}"
    netloc = f"{quote(role)}:{quote(password, safe='')}@{host}"
    return urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment))


def mask(url: str) -> str:
    return re.sub(r"(://[^:/@]+:)[^@]+@", r"\1****@", url)


def load_data(conn, reset: bool) -> None:
    with conn.cursor() as cur:
        cur.execute("SELECT to_regclass('public.track') IS NOT NULL")
        exists = cur.fetchone()[0]
        if exists and not reset:
            print("Chinook tables already exist; skipping load (use --reset to reload).")
            return
        if reset:
            for table in CHINOOK_TABLES:
                cur.execute(f'DROP TABLE IF EXISTS public."{table}" CASCADE')
        statements = chinook_statements()
        for index, statement in enumerate(statements, 1):
            cur.execute(statement)
            if index % 5 == 0:
                print(f"  executed {index}/{len(statements)} statements", flush=True)
    conn.commit()
    print("Chinook data loaded.")


def ensure_reader(conn, password: str) -> None:
    from psycopg import sql

    role = sql.Identifier(READER_ROLE)
    with conn.cursor() as cur:
        cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (READER_ROLE,))
        verb = "ALTER" if cur.fetchone() else "CREATE"
        cur.execute(sql.SQL(verb + " ROLE {} LOGIN PASSWORD {}").format(role, sql.Literal(password)))
        cur.execute("SELECT current_database()")
        database = sql.Identifier(cur.fetchone()[0])
        for statement in (
            "GRANT CONNECT ON DATABASE {db} TO {role}",
            "GRANT USAGE ON SCHEMA public TO {role}",
            "REVOKE CREATE ON SCHEMA public FROM {role}",
            "GRANT SELECT ON ALL TABLES IN SCHEMA public TO {role}",
            "ALTER ROLE {role} SET default_transaction_read_only = on",
            "ALTER ROLE {role} SET statement_timeout = '5s'",
            "ALTER ROLE {role} CONNECTION LIMIT 20",
        ):
            cur.execute(sql.SQL(statement).format(db=database, role=role))
    conn.commit()
    print(f"Role {READER_ROLE} ready (SELECT only, read-only transactions, 5 s timeout).")


def verify_reader(url: str) -> None:
    import psycopg

    with psycopg.connect(url, connect_timeout=15) as conn, conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM track")
        tracks = cur.fetchone()[0]
        try:
            cur.execute("INSERT INTO genre (genre_id, name) VALUES (999, 'should fail')")
        except psycopg.Error:
            conn.rollback()
        else:
            conn.rollback()
            raise SystemExit("SAFETY CHECK FAILED: the reader role was able to write.")
    print(f"Verified reader role: reads work ({tracks} tracks), writes are refused.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--reset", action="store_true", help="drop and reload the Chinook tables")
    args = parser.parse_args()

    admin_url = os.getenv("NEON_ADMIN_URL", "")
    if not admin_url.startswith(("postgres://", "postgresql://")):
        sys.exit("Set NEON_ADMIN_URL to the Neon owner connection string (postgresql://...).")
    password = os.getenv("QUERYPILOT_READER_PASSWORD") or secrets.token_urlsafe(24)

    import psycopg

    print(f"Connecting to {mask(admin_url)}")
    with psycopg.connect(admin_url, connect_timeout=15) as conn:
        load_data(conn, reset=args.reset)
        ensure_reader(conn, password)

    url = reader_url(admin_url, password)
    verify_reader(url)
    print("\nSet this as DATABASE_URL on Render (secret). It is shown only now:\n")
    print(url)
    print("\nTip: Neon's pooled host (with '-pooler' in the name) is recommended for the app.")


if __name__ == "__main__":
    main()
