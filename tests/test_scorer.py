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
