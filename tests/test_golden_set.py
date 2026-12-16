import sqlite3

import pytest

from eval.golden_set import GOLDEN_SET
from sqlsense.agent.fixtures import FALLBACK_PLANS
from sqlsense.db import BUNDLED_CHINOOK

ANSWERABLE = [item for item in GOLDEN_SET if item["gold_sql"]]


def test_ids_are_unique_and_splits_are_valid():
    assert len({item["id"] for item in GOLDEN_SET}) == len(GOLDEN_SET)
    assert {item["split"] for item in GOLDEN_SET} == {"dev", "holdout"}


def test_holdout_questions_have_no_fixtures():
    # Holdout items must never be answerable by replaying a hand-written plan.
    for item in GOLDEN_SET:
        if item["split"] == "holdout":
            assert item["question"].strip().lower() not in FALLBACK_PLANS


@pytest.mark.parametrize("item", ANSWERABLE, ids=[item["id"] for item in ANSWERABLE])
def test_gold_sql_runs_and_returns_rows(item):
    # Regression: on the 2-row demo DB several gold queries returned nothing, so
    # an equally empty wrong prediction counted as a pass.
    conn = sqlite3.connect(f"{BUNDLED_CHINOOK.as_uri()}?mode=ro", uri=True)
    try:
        rows = conn.execute(item["gold_sql"]).fetchall()
    finally:
        conn.close()
    assert rows, f"{item['id']} returns no rows"
    assert rows != [(None,)]


@pytest.mark.parametrize("item", ANSWERABLE, ids=[item["id"] for item in ANSWERABLE])
def test_gold_sql_transpiles_to_postgres(item):
    # Neon runs PostgreSQL; gold SQL is authored for SQLite and transpiled.
    import sqlglot

    from eval.golden_set import gold_sql_for
    pg_sql = gold_sql_for(item, "postgres")
    assert sqlglot.parse_one(pg_sql, read="postgres") is not None
    assert "strftime" not in pg_sql.lower()
