# ADR 0009: Discovered-schema allowlist, wider SQL policy and public-demo rate limits

- Status: Accepted
- Date: 2026-12-16

## Context

A guard probe showed that validated SQL could read system catalogs (`sqlite_master`,
`pg_shadow`), call `current_setting`/`set_config`, allocate huge blobs (`randomblob`)
and use unbounded `OFFSET`. It also wrongly rejected every `UNION`/`INTERSECT`/`EXCEPT`
query. A public deployment additionally exposes a free-tier model quota to abuse.

## Decision

- Accept a top-level set operation of SELECTs; apply SELECT-level checks to every SELECT node.
- Reject system schemas and `sqlite_*`/`pg_*` tables unconditionally.
- The API and evaluator pass the tables discovered from database metadata as an
  allowlist; queries referencing any other base table are rejected (CTE names are exempt).
- Extend the function denylist (settings, sleeps, file access, blobs, sequences, locks,
  extension loading). Match typed and anonymous functions case-insensitively.
- Cap `OFFSET` at 10,000.
- SQLite queries run on a connection opened with `mode=ro`, in addition to `PRAGMA query_only`.
- `/v1/query` has a per-client sliding-window limit and a global daily budget, both
  configurable. `X-Forwarded-For` is trusted only with `QUERYLENS_TRUST_PROXY=1`, and then
  only its right-most (proxy-observed) entry.

## Consequences

- The allowlist is only as narrow as the database account's visibility; least-privilege
  database roles remain the real boundary.
- Rate-limit state is in-process: it resets on restart and is not shared across instances.
- Cross-join explosions are still bounded only by the execution timeout and row cap.
