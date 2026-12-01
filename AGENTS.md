# Engineering instructions for AI coding agents

- Read `README.md`, `docs/ARCHITECTURE.md`, `docs/SECURITY.md` and relevant ADRs before editing.
- Never execute raw LLM-generated SQL. Pass candidates through `validate_sql` and execute its returned canonical SQL.
- Preserve read-only execution and database-level least privilege.
- Add regression tests for every bug fix.
- Do not use `|| true` or suppress failing tests.
- Do not claim deterministic fixture coverage is LLM accuracy.
- Do not invent production usage, accuracy, latency or business impact.
- Keep credentials and `.env` out of commits and generated archives.
- Prefer small, reviewable changes over rewrites or unnecessary agent frameworks.
- After edits, run `pytest -q`, the evaluation runner when applicable, and report skipped/unavailable checks honestly.
- Update ADRs and documentation when architecture or security behavior changes.
