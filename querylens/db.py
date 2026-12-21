"""Database access with read-only execution and bounded resource use."""

from __future__ import annotations

import os
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import psycopg
from dotenv import load_dotenv

from querylens.safety.sql_guard import validate_sql

load_dotenv()
PROJECT_ROOT = Path(__file__).resolve().parents[1]
BUNDLED_CHINOOK = PROJECT_ROOT / "data" / "chinook.db"
DATABASE_URL = os.getenv("DATABASE_URL") or f"sqlite:///{BUNDLED_CHINOOK.as_posix()}"
DEFAULT_TIMEOUT_MS = 5_000
DEFAULT_ROW_LIMIT = 200
# Schema metadata changes rarely; caching it saves a round trip per request,
# which matters on serverless Postgres such as Neon. 0 disables the cache.
SCHEMA_CACHE_SECONDS = float(os.getenv("QUERYLENS_SCHEMA_CACHE_SECONDS", "300"))
PG_CONNECT_TIMEOUT_SECONDS = 10

_schema_cache: dict[str, tuple[float, tuple[list[dict[str, Any]], list[dict[str, Any]]]]] = {}
_schema_lock = threading.Lock()


def clear_schema_cache() -> None:
    with _schema_lock:
        _schema_cache.clear()


def _pg_connect(**kwargs: Any):
    # psycopg is imported at module load, not here: a lazy import raced when the
    # first two requests (e.g. /readyz and /v1/schema) arrived together and one
    # failed with "ImportError: cannot import name Row".
    return psycopg.connect(
        DATABASE_URL,
        connect_timeout=PG_CONNECT_TIMEOUT_SECONDS,
        application_name="querylens",
        **kwargs,
    )


def get_sql_dialect() -> str:
    return "sqlite" if DATABASE_URL.startswith("sqlite") else "postgres"


def _sqlite_path(database_url: str) -> Path:
    parsed = urlparse(database_url)
    raw_path = parsed.path or parsed.netloc
    # sqlite:///./file.db is parsed as /./file.db; remove only that URL slash.
    if raw_path.startswith("/./"):
        raw_path = raw_path[1:]
    elif len(raw_path) > 2 and raw_path[0] == "/" and raw_path[2] == ":":
        # Windows absolute URLs are parsed as /C:/path; remove the URL-only slash.
        raw_path = raw_path[1:]
    elif raw_path.startswith("/") and not (len(raw_path) > 2 and raw_path[2] == ":"):
        raw_path = raw_path[1:]
    path = Path(raw_path or ".tmp_querylens.db")
    if not path.is_absolute():
        path = (Path.cwd() / path).resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _ensure_sqlite_schema(conn: sqlite3.Connection) -> None:
    """Create a small demo schema only when the configured DB is empty."""
    existing = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
    ).fetchall()
    if existing:
        return
    conn.executescript("""
        CREATE TABLE artist (artist_id INTEGER PRIMARY KEY, name TEXT NOT NULL);
        CREATE TABLE album (album_id INTEGER PRIMARY KEY, title TEXT NOT NULL, artist_id INTEGER REFERENCES artist(artist_id));
        CREATE TABLE track (track_id INTEGER PRIMARY KEY, name TEXT NOT NULL, album_id INTEGER REFERENCES album(album_id), genre_id INTEGER);
        CREATE TABLE customer (customer_id INTEGER PRIMARY KEY, first_name TEXT, last_name TEXT, country TEXT);
        CREATE TABLE invoice (invoice_id INTEGER PRIMARY KEY, customer_id INTEGER REFERENCES customer(customer_id), total REAL);
        CREATE TABLE invoice_line (invoice_line_id INTEGER PRIMARY KEY, invoice_id INTEGER REFERENCES invoice(invoice_id), track_id INTEGER REFERENCES track(track_id), quantity INTEGER);
        CREATE TABLE genre (genre_id INTEGER PRIMARY KEY, name TEXT);
        INSERT INTO artist VALUES (1, 'AC/DC'), (2, 'Aerosmith');
        INSERT INTO album VALUES (1, 'Back in Black', 1), (2, 'Aerosmith', 2);
        INSERT INTO track VALUES (1, 'Hells Bells', 1, 1), (2, 'Dream On', 2, 1);
        INSERT INTO customer VALUES (1, 'Alice', 'Smith', 'Canada'), (2, 'Bob', 'Jones', 'USA');
        INSERT INTO invoice VALUES (1, 1, 20.0), (2, 2, 5.0);
        INSERT INTO invoice_line VALUES (1, 1, 1, 2), (2, 2, 2, 1);
        INSERT INTO genre VALUES (1, 'Rock');
    """)
    conn.commit()


def _connect_sqlite(*, initialize_demo: bool = True) -> sqlite3.Connection:
    path = _sqlite_path(DATABASE_URL)
    conn = sqlite3.connect(path, timeout=5.0)
    conn.row_factory = sqlite3.Row
    if initialize_demo:
        _ensure_sqlite_schema(conn)
    return conn


def get_table_names(columns: list[dict[str, Any]]) -> set[str]:
    """Return the discovered table names, used as the validator allowlist."""
    return {column["table_name"].lower() for column in columns}


def get_schema_rows() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return (columns, foreign_keys), cached per database URL for a short TTL."""
    key = DATABASE_URL
    now = time.monotonic()
    if SCHEMA_CACHE_SECONDS > 0:
        with _schema_lock:
            hit = _schema_cache.get(key)
            if hit and now - hit[0] < SCHEMA_CACHE_SECONDS:
                return hit[1]
    rows = _discover_schema_rows()
    if SCHEMA_CACHE_SECONDS > 0 and rows[0]:
        with _schema_lock:
            _schema_cache[key] = (now, rows)
    return rows


def _discover_schema_rows() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Discover tables, columns and foreign keys from the configured database."""
    if DATABASE_URL.startswith("sqlite"):
        with _connect_sqlite() as conn:
            table_names = [
                r[0]
                for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
                )
            ]
            columns: list[dict[str, Any]] = []
            foreign_keys: list[dict[str, Any]] = []
            for table in table_names:
                # Table names come from sqlite_master, not user input.
                safe_table = table.replace('"', '""')
                for row in conn.execute(f'PRAGMA table_info("{safe_table}")'):
                    columns.append(
                        {
                            "table_name": table,
                            "column_name": row[1],
                            "data_type": row[2] or "UNKNOWN",
                        }
                    )
                for row in conn.execute(f'PRAGMA foreign_key_list("{safe_table}")'):
                    foreign_keys.append(
                        {
                            "table_name": table,
                            "column_name": row[3],
                            "referenced_table_name": row[2],
                            "referenced_column_name": row[4],
                        }
                    )
            return columns, foreign_keys

    with _pg_connect() as conn, conn.cursor() as cur:
        cur.execute("""
                SELECT table_name, column_name, data_type
                FROM information_schema.columns
                WHERE table_schema = current_schema()
                ORDER BY table_name, ordinal_position
            """)
        columns = [
            {"table_name": r[0], "column_name": r[1], "data_type": r[2]} for r in cur.fetchall()
        ]
        # Read foreign keys from pg_constraint, not information_schema:
        # constraint_column_usage only lists tables *owned* by the current role,
        # so a least-privilege reader role saw no relationships at all.
        cur.execute("""
                SELECT src.relname, src_col.attname, ref.relname, ref_col.attname
                FROM pg_constraint con
                JOIN pg_class src ON src.oid = con.conrelid
                JOIN pg_namespace ns ON ns.oid = src.relnamespace
                JOIN pg_class ref ON ref.oid = con.confrelid
                CROSS JOIN LATERAL unnest(con.conkey, con.confkey) AS key(src_num, ref_num)
                JOIN pg_attribute src_col ON src_col.attrelid = con.conrelid AND src_col.attnum = key.src_num
                JOIN pg_attribute ref_col ON ref_col.attrelid = con.confrelid AND ref_col.attnum = key.ref_num
                WHERE con.contype = 'f' AND ns.nspname = current_schema()
                ORDER BY src.relname, src_col.attname
            """)
        foreign_keys = [
            {
                "table_name": r[0],
                "column_name": r[1],
                "referenced_table_name": r[2],
                "referenced_column_name": r[3],
            }
            for r in cur.fetchall()
        ]
        return columns, foreign_keys


def _connect_sqlite_readonly() -> sqlite3.Connection:
    """Open the SQLite file in read-only URI mode: writes fail at the driver level."""
    path = _sqlite_path(DATABASE_URL)
    if not path.exists():
        # Create/initialise once through the normal path, then reopen read-only.
        _connect_sqlite().close()
    conn = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True, timeout=5.0)
    conn.row_factory = sqlite3.Row
    return conn


def run_readonly_query(
    sql: str,
    timeout_ms: int = DEFAULT_TIMEOUT_MS,
    row_limit: int = DEFAULT_ROW_LIMIT,
    allowed_tables: set[str] | None = None,
) -> list[dict[str, Any]]:
    """Validate again at the DB boundary and execute the canonical SQL read-only."""
    safe_sql = validate_sql(
        sql, row_limit=row_limit, dialect=get_sql_dialect(), allowed_tables=allowed_tables
    )
    if DATABASE_URL.startswith("sqlite"):
        conn = _connect_sqlite_readonly()
        try:
            conn.execute("PRAGMA query_only = ON")
            deadline = time.monotonic() + max(timeout_ms, 1) / 1000
            conn.set_progress_handler(lambda: 1 if time.monotonic() >= deadline else 0, 1_000)
            rows = conn.execute(safe_sql).fetchmany(row_limit)
            return [dict(row) for row in rows]
        finally:
            conn.close()

    from psycopg.rows import dict_row

    with _pg_connect(row_factory=dict_row) as conn, conn.cursor() as cur:
        cur.execute("SET TRANSACTION READ ONLY")
        cur.execute("SELECT set_config('statement_timeout', %s, true)", (str(timeout_ms),))
        # No parameters are passed, so psycopg does not interpret % in LIKE patterns.
        cur.execute(safe_sql)
        return [{key: _json_value(value) for key, value in row.items()} for row in cur.fetchmany(row_limit)]


def _json_value(value: Any) -> Any:
    """Make PostgreSQL values JSON-friendly: NUMERIC -> float, dates -> ISO text."""
    from datetime import date, datetime
    from datetime import time as dt_time
    from decimal import Decimal

    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime, date, dt_time)):
        return value.isoformat()
    if isinstance(value, (bytes, memoryview)):
        return "<binary>"
    return value
