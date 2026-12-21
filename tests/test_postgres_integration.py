"""Optional PostgreSQL/Neon integration tests.

Skipped unless QUERYLENS_TEST_POSTGRES_URL points at a database loaded with
`python -m scripts.setup_neon` (use the read-only reader URL).
"""
import os

import pytest

from eval.golden_set import GOLDEN_SET, gold_sql_for
from querylens import db

PG_URL = os.getenv("QUERYLENS_TEST_POSTGRES_URL", "")
pytestmark = pytest.mark.skipif(not PG_URL, reason="QUERYLENS_TEST_POSTGRES_URL not set")
ANSWERABLE = [item for item in GOLDEN_SET if item["gold_sql"]]


@pytest.fixture(autouse=True)
def _use_postgres(monkeypatch):
    monkeypatch.setattr(db, "DATABASE_URL", PG_URL)
    db.clear_schema_cache()


def test_schema_discovery_finds_chinook():
    columns, foreign_keys = db.get_schema_rows()
    assert {"album", "artist", "track", "invoice"} <= db.get_table_names(columns)
    # Regression: information_schema hid foreign keys from the non-owner reader role.
    assert {"table_name": "album", "column_name": "artist_id",
            "referenced_table_name": "artist", "referenced_column_name": "artist_id"} in foreign_keys
    assert len(foreign_keys) == 11


def test_reader_cannot_write():
    import psycopg

    with psycopg.connect(PG_URL) as conn, conn.cursor() as cur, pytest.raises(psycopg.Error):
        cur.execute("INSERT INTO genre (genre_id, name) VALUES (999, 'x')")


def test_query_returns_json_friendly_values():
    rows = db.run_readonly_query("SELECT invoice_date, total FROM invoice ORDER BY invoice_id LIMIT 1")
    assert isinstance(rows[0]["total"], float)
    assert isinstance(rows[0]["invoice_date"], str)


@pytest.mark.parametrize("item", ANSWERABLE, ids=[item["id"] for item in ANSWERABLE])
def test_transpiled_gold_sql_returns_rows_on_postgres(item):
    rows = db.run_readonly_query(gold_sql_for(item, "postgres"), row_limit=100_000)
    assert rows
