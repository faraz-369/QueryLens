import pytest

from querylens.safety.sql_guard import UnsafeSQLError, validate_sql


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


# --- Regression tests for Phase 1 guard fixes -------------------------------

@pytest.mark.parametrize("sql", [
    "SELECT name FROM artist UNION SELECT title FROM album",
    "SELECT name FROM artist UNION ALL SELECT title FROM album",
    "SELECT name FROM artist EXCEPT SELECT title FROM album",
])
def test_set_operations_are_allowed_and_capped(sql):
    # Regression: every UNION/EXCEPT used to be rejected as "not a SELECT".
    safe = validate_sql(sql, dialect="sqlite")
    assert safe.upper().endswith("LIMIT 200")


def test_union_existing_limit_is_clamped():
    safe = validate_sql("SELECT name FROM artist UNION SELECT title FROM album LIMIT 5000")
    assert safe.upper().endswith("LIMIT 200")


@pytest.mark.parametrize("sql", [
    "SELECT sql FROM sqlite_master",
    "SELECT * FROM sqlite_schema",
    "SELECT passwd FROM pg_shadow",
    "SELECT * FROM pg_catalog.pg_roles",
    "SELECT * FROM information_schema.tables",
    "SELECT name FROM artist UNION SELECT sql FROM sqlite_master",
    "SELECT * FROM artist WHERE artist_id IN (SELECT 1 FROM pg_user)",
])
def test_system_catalog_tables_are_rejected(sql):
    with pytest.raises(UnsafeSQLError):
        validate_sql(sql)


@pytest.mark.parametrize("sql", [
    "SELECT current_setting('data_directory')",
    "SELECT set_config('statement_timeout', '0', false)",
    "SELECT randomblob(1000000000)",
    "SELECT zeroblob(1000000000)",
    "SELECT PG_READ_FILE('/etc/passwd')",
    "SELECT name FROM artist UNION SELECT pg_sleep(10)",
])
def test_denied_functions_are_rejected_case_insensitively(sql):
    with pytest.raises(UnsafeSQLError):
        validate_sql(sql)


def test_large_offset_is_rejected():
    with pytest.raises(UnsafeSQLError):
        validate_sql("SELECT * FROM album LIMIT 5 OFFSET 1000000")


def test_small_offset_is_allowed():
    assert "OFFSET 10" in validate_sql("SELECT * FROM album LIMIT 5 OFFSET 10").upper()


def test_allowlist_rejects_unknown_tables():
    with pytest.raises(UnsafeSQLError):
        validate_sql("SELECT * FROM secrets", allowed_tables={"album", "artist"})


def test_allowlist_permits_known_tables_and_cte_names():
    safe = validate_sql(
        "WITH a AS (SELECT * FROM Album) SELECT * FROM a JOIN artist USING (artist_id)",
        allowed_tables={"album", "artist"},
    )
    assert "WITH" in safe.upper()


def test_set_config_inside_subquery_is_rejected():
    with pytest.raises(UnsafeSQLError):
        validate_sql("SELECT * FROM (SELECT set_config('a', 'b', true)) AS s")
