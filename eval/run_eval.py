"""Run the deterministic or live-model evaluation suite.

Set SQLSENSE_TEST_MODE=1 to exercise the deterministic lookup fixtures. Those
results are reported as fixture coverage, never as LLM accuracy.
"""
from __future__ import annotations

import hashlib
import json
import os
from collections import defaultdict
from datetime import datetime, timezone
from time import perf_counter
from pathlib import Path

from eval.golden_set import GOLDEN_SET, GOLDEN_SET_VERSION
from eval.scorer import execution_match
from sqlsense.agent.planner import plan_sql
from sqlsense.agent.schema import get_schema_context
from sqlsense.db import DATABASE_URL, _connect_sqlite, get_sql_dialect
from sqlsense.safety.sql_guard import validate_sql


def run_eval() -> dict:
    test_mode = os.getenv("SQLSENSE_TEST_MODE", "") == "1"
    results = []
    dataset_payload = json.dumps(GOLDEN_SET, sort_keys=True).encode("utf-8")
    category_counts: dict[str, int] = defaultdict(int)
    category_passes: dict[str, int] = defaultdict(int)
    schema_context = get_schema_context()

    if DATABASE_URL.startswith("sqlite"):
        conn = _connect_sqlite()
    else:
        import psycopg
        conn = psycopg.connect(DATABASE_URL)

    try:
        for item in GOLDEN_SET:
            item_started = perf_counter()
            try:
                plan = plan_sql(item["question"], schema_context)
                if item["category"] == "ambiguous":
                    passed = bool(plan.get("clarification_needed")) and not plan.get("sql")
                    reason = None if passed else "expected_clarification"
                    predicted_sql = plan.get("sql", "")
                else:
                    predicted_sql = validate_sql(plan.get("sql", ""), dialect=get_sql_dialect())
                    passed = execution_match(predicted_sql, item["gold_sql"], conn)
                    reason = None if passed else "result_mismatch"
            except Exception as exc:
                predicted_sql = ""
                passed = False
                reason = type(exc).__name__

            category = item["category"]
            category_counts[category] += 1
            category_passes[category] += int(passed)
            results.append({"id": item["id"], "category": category, "passed": passed,
                            "predicted_sql": predicted_sql, "failure_category": reason,
                            "duration_ms": round((perf_counter() - item_started) * 1000, 2)})
    finally:
        conn.close()

    total = len(results)
    passed_total = sum(item["passed"] for item in results)
    report = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "mode": "deterministic_fixture_coverage" if test_mode else "live_model",
        "provider": "deterministic_fixture" if test_mode else "groq",
        "model": None if test_mode else os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"),
        "prompt_version": "planner-v1",
        "dataset_version": GOLDEN_SET_VERSION,
        "dataset_sha256": hashlib.sha256(dataset_payload).hexdigest(),
        "database_engine": "sqlite" if DATABASE_URL.startswith("sqlite") else "postgresql",
        "warning": "Fixture coverage is not an LLM accuracy measurement." if test_mode else None,
        "dataset_size": total,
        "passed": passed_total,
        "failed": total - passed_total,
        "pass_rate": round(passed_total / total, 4) if total else 0,
        "categories": {name: {"passed": category_passes[name], "total": count}
                       for name, count in sorted(category_counts.items())},
        "results": results,
    }
    output = Path("eval/results")
    output.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = output / f"evaluation_{stamp}.json"
    path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Mode: {report['mode']}")
    print(f"Passed: {passed_total}/{total} ({report['pass_rate']:.1%})")
    if test_mode:
        print("NOTE: deterministic fixture coverage is not model accuracy.")
    print(f"Report: {path}")
    return report


if __name__ == "__main__":
    run_eval()
