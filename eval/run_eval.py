"""Run the deterministic-fixture or live-model evaluation suite.

    python -m eval.run_eval                 # all splits
    python -m eval.run_eval --split holdout # one split
    python -m eval.run_eval --delay 2.5     # pause between live calls (free-tier rate limits)

With QUERYLENS_TEST_MODE=1 the planner replays exact-match fixtures; questions
without a fixture are reported as ``skipped``, and the report is labelled
``deterministic_fixture_coverage`` - never LLM accuracy.

Live mode measures the planner's first answer (``first_pass``) and the answer
after bounded self-correction (``with_correction``) separately.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import statistics
import time
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from typing import Any

from eval.golden_set import GOLDEN_SET, GOLDEN_SET_VERSION, alternatives_for, gold_sql_for
from eval.scorer import score
from querylens.agent.fixtures import FALLBACK_PLANS
from querylens.agent.planner import PROMPT_VERSION, attempt_self_correction, model_name, plan_sql
from querylens.agent.schema import format_schema_context
from querylens.db import (
    DATABASE_URL,
    _connect_sqlite_readonly,
    _pg_connect,
    get_schema_rows,
    get_sql_dialect,
    get_table_names,
)
from querylens.safety.sql_guard import validate_sql

# Large enough that the row cap never changes a result: eval measures correctness.
EVAL_ROW_LIMIT = 100_000
# Stop after this many provider failures in a row (bad model id, auth, quota):
# such runs measure the provider, not the model, and would waste free quota.
MAX_CONSECUTIVE_PROVIDER_ERRORS = 3
CLARIFY_CATEGORIES = {"ambiguous", "unanswerable"}


def _percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round(pct / 100 * (len(ordered) - 1))))
    return round(ordered[index], 1)


def _evaluate_item(item: dict[str, Any], schema_context: str, validator, conn, dialect: str) -> dict[str, Any]:
    plan = plan_sql(item["question"], schema_context)
    scoring = {"ordered": item.get("order_matters", False), "alternatives": alternatives_for(item, dialect)}
    if item["category"] in CLARIFY_CATEGORIES:
        passed = bool(plan.get("clarification_needed")) and not plan.get("sql")
        return {"first_pass": passed, "with_correction": passed, "corrections": 0,
                "predicted_sql": plan.get("sql", ""),
                "failure_category": None if passed else "answered_instead_of_clarifying"}
    if plan.get("clarification_needed"):
        return {"first_pass": False, "with_correction": False, "corrections": 0, "predicted_sql": "",
                "failure_category": "unnecessary_clarification"}

    raw_sql = plan.get("sql", "")
    try:
        predicted_sql = validator(raw_sql)
        first_pass, reason = score(predicted_sql, gold_sql_for(item, dialect), conn, dialect, **scoring)
        error_for_correction = None if reason != "predicted_sql_error" else "execution failed"
    except Exception as exc:  # validation rejected the candidate
        predicted_sql, first_pass, reason = raw_sql, False, f"rejected:{type(exc).__name__}"
        error_for_correction = str(exc)

    result = {"first_pass": first_pass, "with_correction": first_pass, "corrections": 0,
              "predicted_sql": predicted_sql, "failure_category": reason}
    # The API only self-corrects on validation or execution errors, so mirror that here.
    if error_for_correction:
        corrected, _, attempts, error = attempt_self_correction(
            item["question"], schema_context, predicted_sql, error_for_correction, validator=validator)
        result["corrections"] = attempts
        if corrected and not error:
            ok, corrected_reason = score(corrected, gold_sql_for(item, dialect), conn, dialect, **scoring)
            result.update(with_correction=ok, corrected_sql=corrected,
                          failure_category=None if ok else corrected_reason)
    return result


def run_eval(split: str | None = None, delay: float = 0.0, limit: int | None = None) -> dict:
    test_mode = os.getenv("QUERYLENS_TEST_MODE", "") == "1"
    # One run measures one model: no silent fallback to another model mid-run.
    os.environ["GROQ_FALLBACK_MODELS"] = ""
    items = [item for item in GOLDEN_SET if split in (None, item["split"])][:limit]
    dataset_payload = json.dumps(GOLDEN_SET, sort_keys=True).encode("utf-8")
    columns, foreign_keys = get_schema_rows()
    schema_context = format_schema_context(columns, foreign_keys)
    allowed_tables = get_table_names(columns)
    dialect = get_sql_dialect()

    def validator(candidate: str) -> str:
        return validate_sql(candidate, row_limit=EVAL_ROW_LIMIT, dialect=dialect, allowed_tables=allowed_tables)

    conn = _connect_sqlite_readonly() if DATABASE_URL.startswith("sqlite") else _pg_connect()

    results = []
    consecutive_provider_errors = 0
    aborted_reason = None
    try:
        for index, item in enumerate(items):
            if aborted_reason:
                results.append({"id": item["id"], "split": item["split"], "category": item["category"],
                                "status": "not_run", "failure_category": "aborted_after_provider_errors"})
                continue
            base = {"id": item["id"], "split": item["split"], "category": item["category"]}
            if test_mode and item["question"].strip().lower() not in FALLBACK_PLANS:
                results.append({**base, "status": "skipped", "failure_category": "no_fixture"})
                continue
            if delay and index and not test_mode:
                time.sleep(delay)
            started = perf_counter()
            try:
                outcome = _evaluate_item(item, schema_context, validator, conn, dialect)
            except Exception as exc:  # provider/network failure: not a model answer
                consecutive_provider_errors += 1
                results.append({**base, "status": "provider_error",
                                "failure_category": f"provider_error:{type(exc).__name__}",
                                "error": str(exc)[:300]})
                if consecutive_provider_errors >= MAX_CONSECUTIVE_PROVIDER_ERRORS:
                    aborted_reason = f"{consecutive_provider_errors} consecutive provider errors ({type(exc).__name__})"
                continue
            consecutive_provider_errors = 0
            outcome["duration_ms"] = round((perf_counter() - started) * 1000, 1)
            results.append({**base, "status": "scored", **outcome})
    finally:
        conn.close()

    scored = [r for r in results if r["status"] == "scored"]

    def summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
        total = len(rows)
        first = sum(r["first_pass"] for r in rows)
        corrected = sum(r["with_correction"] for r in rows)
        return {"scored": total, "first_pass": first, "with_correction": corrected,
                "first_pass_rate": round(first / total, 4) if total else None,
                "with_correction_rate": round(corrected / total, 4) if total else None}

    by_split: dict[str, list] = defaultdict(list)
    by_category: dict[str, list] = defaultdict(list)
    failures: dict[str, int] = defaultdict(int)
    for r in scored:
        by_split[r["split"]].append(r)
        by_category[r["category"]].append(r)
        if not r["with_correction"]:
            failures[r["failure_category"] or "unknown"] += 1
    durations = [r["duration_ms"] for r in scored]

    report = {
        "timestamp_utc": datetime.now(UTC).isoformat(),
        "mode": "deterministic_fixture_coverage" if test_mode else "live_model",
        "provider": "deterministic_fixture" if test_mode else "groq",
        "model": None if test_mode else model_name(),
        "prompt_version": PROMPT_VERSION,
        "dataset_version": GOLDEN_SET_VERSION,
        "dataset_sha256": hashlib.sha256(dataset_payload).hexdigest(),
        "database_engine": "sqlite" if DATABASE_URL.startswith("sqlite") else "postgresql",
        "split_filter": split,
        "warning": "Fixture coverage is not an LLM accuracy measurement." if test_mode else None,
        "dataset_size": len(items),
        "skipped": sum(r["status"] == "skipped" for r in results),
        "provider_errors": sum(r["status"] == "provider_error" for r in results),
        "not_run": sum(r["status"] == "not_run" for r in results),
        "aborted_reason": aborted_reason,
        "overall": summary(scored),
        "splits": {name: summary(rows) for name, rows in sorted(by_split.items())},
        "categories": {name: summary(rows) for name, rows in sorted(by_category.items())},
        "failure_breakdown": dict(sorted(failures.items(), key=lambda kv: -kv[1])),
        "latency_ms": {"p50": _percentile(durations, 50), "p95": _percentile(durations, 95),
                       "mean": round(statistics.fmean(durations), 1) if durations else None},
        "results": results,
    }
    output = Path("eval/results")
    output.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = output / f"evaluation_{stamp}.json"
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    overall = report["overall"]
    print(f"Mode: {report['mode']}  model: {report['model']}  prompt: {PROMPT_VERSION}  dataset: {GOLDEN_SET_VERSION}")
    print(f"Scored {overall['scored']} / {len(items)} (skipped {report['skipped']}, "
          f"provider errors {report['provider_errors']}, not run {report['not_run']})")
    if aborted_reason:
        print(f"ABORTED: {aborted_reason}. These are provider failures, not model accuracy.")
    for name, row in report["splits"].items():
        print(f"  {name:8} first-pass {row['first_pass']}/{row['scored']}  with-correction {row['with_correction']}/{row['scored']}")
    if failures:
        print(f"Failures: {report['failure_breakdown']}")
    if test_mode:
        print("NOTE: deterministic fixture coverage is not model accuracy.")
    print(f"Report: {path}")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="QueryLens evaluation runner")
    parser.add_argument("--split", choices=["dev", "holdout"], default=None)
    parser.add_argument("--delay", type=float, default=0.0, help="seconds between live model calls")
    parser.add_argument("--limit", type=int, default=None, help="evaluate only the first N items")
    args = parser.parse_args()
    run_eval(split=args.split, delay=args.delay, limit=args.limit)


if __name__ == "__main__":
    main()
