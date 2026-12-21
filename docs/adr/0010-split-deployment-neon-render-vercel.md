# ADR 0010: Split deployment on Neon, Render and Vercel

- Status: Accepted
- Date: 2026-12-16

## Context

The project must run live, end to end, on free tiers. The previous Vercel configuration
pointed Vercel's Python runtime at the FastAPI app. Serverless functions are a poor fit for
the per-process rate limiter, and the bundled SQLite file is not a real production database.

## Decision

- **Neon PostgreSQL** holds the Chinook data. `scripts/setup_neon.py` loads it with the owner
  role and creates `querypilot_reader` (SELECT only, `default_transaction_read_only`,
  5 s `statement_timeout`), then proves the role cannot write. The app only ever gets the reader URL.
- **Render** runs the FastAPI container (`render.yaml`, Docker, `/healthz`). `/readyz` checks
  the database. Schema metadata is cached (default 300 s) to avoid a metadata round trip per
  request against serverless Postgres.
- **Vercel** serves `frontend/` as a static site. `build.mjs` writes `config.js` with the
  backend origin (https only). The API allows only the configured `QUERYLENS_CORS_ORIGINS`.
- The browser calls Render directly rather than through a Vercel rewrite, so the backend can
  identify visitors for rate limiting. `QUERYLENS_TRUSTED_PROXY_HOPS` sets how many proxy
  entries to skip in `X-Forwarded-For`.
- Gold SQL stays SQLite-authored and is transpiled to PostgreSQL with SQLGlot for evaluation
  on Neon. Optional integration tests run when `QUERYLENS_TEST_POSTGRES_URL` is set.
- The bundled SQLite database stays the zero-setup local default and the CI database.

## Consequences

- Three free services must be configured; `docs/DEPLOYMENT.md` gives the order.
- Free-tier cold starts (Render spin-down, Neon suspend) add first-request latency.
- Rate-limit state is per Render instance; a restart resets it.
- PostgreSQL behaviour is verified only when the optional integration tests run against Neon.
