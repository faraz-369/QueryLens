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
