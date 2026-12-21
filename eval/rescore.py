"""Re-score a saved evaluation report with the current golden set and scorer.

The model is not called: the predictions stored in the report are executed again
and compared with the current gold SQL. Use it when the scorer or gold answers
change, so old and new numbers describe the *same* model output:

    python -m eval.rescore eval/results/evaluation_20261221_202628.json
"""
from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from eval.golden_set import GOLDEN_SET, GOLDEN_SET_VERSION, alternatives_for, gold_sql_for
from eval.scorer import score
from querylens.db import DATABASE_URL, _connect_sqlite_readonly, _pg_connect, get_sql_dialect


def _summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(rows)
    passed = sum(r["with_correction"] for r in rows)
    first = sum(r["first_pass"] for r in rows)
    return {"scored": total, "first_pass": first, "with_correction": passed,
            "first_pass_rate": round(first / total, 4) if total else None,
            "with_correction_rate": round(passed / total, 4) if total else None}


class _Cursor:
    """Give a psycopg connection the sqlite-style ``execute().fetchall()`` the scorer uses."""

    def __init__(self, conn):
        self.conn, self.cur = conn, conn.cursor()

    def execute(self, sql):
        self.cur.execute(sql)
        return self

    def fetchall(self):
        return self.cur.fetchall()

    def rollback(self):
        self.conn.rollback()


def rescore(report: dict[str, Any], conn: Any, dialect: str) -> dict[str, Any]:
    items = {item["id"]: item for item in GOLDEN_SET}
    results = []
    for old in report["results"]:
        row = dict(old)
        item = items.get(old["id"])
        # Only plain first-pass SQL answers are re-executed; clarification items,
        # corrected answers and provider errors keep their original outcome.
        if (item and old.get("status") == "scored" and item["gold_sql"]
                and old.get("predicted_sql") and not old.get("corrections")):
            passed, reason = score(old["predicted_sql"], gold_sql_for(item, dialect), conn, dialect,
                                   ordered=item.get("order_matters", False),
                                   alternatives=alternatives_for(item, dialect))
            row.update(first_pass=passed, with_correction=passed, failure_category=reason)
        results.append(row)
    scored = [r for r in results if r.get("status") == "scored"]
    by_split: dict[str, list] = defaultdict(list)
    failures: dict[str, int] = defaultdict(int)
    for r in scored:
        by_split[r["split"]].append(r)
        if not r["with_correction"]:
            failures[r["failure_category"] or "unknown"] += 1
    return {
        **{k: v for k, v in report.items() if k not in {"results", "overall", "splits", "categories",
                                                         "failure_breakdown"}},
        "rescored_with_dataset_version": GOLDEN_SET_VERSION,
        "rescored_from_dataset_version": report.get("dataset_version"),
        "note": "Same model predictions as the source report, re-executed with the current scorer and gold SQL.",
        "overall": _summary(scored),
        "splits": {name: _summary(rows) for name, rows in sorted(by_split.items())},
        "failure_breakdown": dict(sorted(failures.items(), key=lambda kv: -kv[1])),
        "results": results,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    report = json.loads(args.report.read_text(encoding="utf-8"))
    dialect = get_sql_dialect()
    if DATABASE_URL.startswith("sqlite"):
        conn = _connect_sqlite_readonly()
        runner = conn
    else:
        conn = _pg_connect()
        runner = _Cursor(conn)
    try:
        new = rescore(report, runner, dialect)
    finally:
        conn.close()
    out = args.report.with_name(args.report.stem + "_rescored.json")
    out.write_text(json.dumps(new, indent=2, ensure_ascii=False), encoding="utf-8")
    for name, row in new["splits"].items():
        print(f"  {name:8} {row['with_correction']}/{row['scored']}")
    print(f"Failures: {new['failure_breakdown']}")
    print(f"Report: {out}")


if __name__ == "__main__":
    main()
