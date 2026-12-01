import pytest

from sqlsense.safety.sql_guard import UnsafeSQLError, validate_sql


def test_select_gets_row_cap():
    assert validate_sql("SELECT * FROM album").upper().endswith("LIMIT 200")


def test_existing_limit_is_preserved_when_below_cap():
    assert validate_sql("SELECT * FROM album LIMIT 10").upper().endswith("LIMIT 10")


def test_existing_limit_is_clamped_to_cap():
    assert validate_sql("SELECT * FROM album LIMIT 10000").upper().endswith("LIMIT 200")


@pytest.mark.parametrize("sql", [
    "DROP TABLE album", "DELETE FROM album", "UPDATE album SET title='x'",
    "INSERT INTO album(title) VALUES ('x')", "SELECT * INTO backup FROM album",
    "SELECT * FROM album; DROP TABLE album", "SELECT pg_sleep(100)",
    "SELECT * FROM album FOR UPDATE", "SELECT * FROM album LIMIT -1",
])
def test_unsafe_sql_is_rejected(sql):
    with pytest.raises(UnsafeSQLError):
        validate_sql(sql)


def test_cte_select_is_allowed():
    safe = validate_sql("WITH recent AS (SELECT * FROM album) SELECT * FROM recent")
    assert "WITH" in safe.upper()
    assert safe.upper().endswith("LIMIT 200")


def test_empty_sql_is_rejected():
    with pytest.raises(UnsafeSQLError):
        validate_sql("  ")
