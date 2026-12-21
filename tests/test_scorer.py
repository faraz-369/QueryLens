import sqlite3

from eval.scorer import execution_match


def test_alias_differences_do_not_fail_value_comparison():
    conn = sqlite3.connect(":memory:")
    assert execution_match("SELECT 1 AS actual", "SELECT 1 AS expected", conn)


def test_unordered_results_compare_as_multisets():
    conn = sqlite3.connect(":memory:")
    assert execution_match("SELECT 'a' AS value UNION ALL SELECT 'b'", "SELECT 'b' AS value UNION ALL SELECT 'a'", conn)


def test_ordered_results_preserve_requested_order():
    conn = sqlite3.connect(":memory:")
    assert not execution_match("SELECT 'b' AS value UNION ALL SELECT 'a'", "SELECT 'a' AS value UNION ALL SELECT 'b' ORDER BY value", conn)


def test_extra_predicted_columns_are_tolerated():
    conn = sqlite3.connect(":memory:")
    assert execution_match("SELECT 7 AS id, 'Rock' AS name", "SELECT 'Rock'", conn)


def test_missing_columns_fail():
    from eval.scorer import score
    conn = sqlite3.connect(":memory:")
    assert score("SELECT 'Rock'", "SELECT 7, 'Rock'", conn) == (False, "missing_columns")


def test_float_noise_is_normalised():
    conn = sqlite3.connect(":memory:")
    assert execution_match("SELECT 0.1 + 0.2", "SELECT 0.3", conn)
    assert execution_match("SELECT 5.0", "SELECT 5", conn)


def test_order_mismatch_is_reported_separately():
    from eval.scorer import score
    conn = sqlite3.connect(":memory:")
    passed, reason = score("SELECT 'b' UNION ALL SELECT 'a'", "SELECT 'a' AS v UNION ALL SELECT 'b' ORDER BY v", conn)
    assert not passed and reason == "order_mismatch"


def test_empty_prediction_against_nonempty_gold_fails():
    from eval.scorer import score
    conn = sqlite3.connect(":memory:")
    assert score("SELECT 1 WHERE 0", "SELECT 1", conn) == (False, "row_count_mismatch")


def test_subquery_order_by_does_not_force_ordered_comparison():
    conn = sqlite3.connect(":memory:")
    gold = "SELECT v FROM (SELECT 'a' AS v UNION ALL SELECT 'b' ORDER BY v)"
    assert execution_match("SELECT 'b' UNION ALL SELECT 'a'", gold, conn)


def test_ties_on_the_order_key_may_appear_in_any_order():
    # Regression: rows tied on the gold ORDER BY key were scored as order_mismatch.
    from eval.scorer import score
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE c (country TEXT, n INT)")
    conn.executemany("INSERT INTO c VALUES (?, ?)", [("USA", 13), ("Brazil", 5), ("Chile", 5), ("Peru", 1)])
    gold = "SELECT country, n FROM c ORDER BY n DESC, country"
    tie_swapped = "SELECT country, n FROM c ORDER BY n DESC, country DESC"
    assert score(tie_swapped, gold, conn, ordered=True) == (True, None)
    wrong = "SELECT country, n FROM c ORDER BY n ASC"
    assert score(wrong, gold, conn, ordered=True) == (False, "order_mismatch")


def test_order_by_alias_key_is_resolved_for_ties():
    from eval.scorer import with_order_key
    keyed = with_order_key("SELECT country, COUNT(*) AS cnt FROM c GROUP BY country ORDER BY cnt DESC, country")
    assert "COUNT(*) AS __querylens_order_key" in keyed


def test_unordered_question_ignores_gold_order_by():
    from eval.scorer import score
    conn = sqlite3.connect(":memory:")
    assert score("SELECT 'b' UNION ALL SELECT 'a'", "SELECT 'a' AS v UNION ALL SELECT 'b' ORDER BY v", conn,
                 ordered=False) == (True, None)


def test_numeric_strings_equal_numbers():
    # Regression: a formatted year '2021' failed against EXTRACT(YEAR) = 2021.
    conn = sqlite3.connect(":memory:")
    assert execution_match("SELECT 2021, 5", "SELECT '2021', '05'", conn)
    assert not execution_match("SELECT 2022", "SELECT '2021'", conn)


def test_alternative_gold_sql_is_accepted():
    from eval.scorer import score
    conn = sqlite3.connect(":memory:")
    gold = "SELECT 'Ada' AS first_name, 'Lovelace' AS last_name"
    alt = "SELECT 'Ada Lovelace' AS full_name"
    assert score("SELECT 'Ada Lovelace'", gold, conn) == (False, "missing_columns")
    assert score("SELECT 'Ada Lovelace'", gold, conn, alternatives=[alt]) == (True, None)
