# Deployment: Neon → Render → Vercel

```mermaid
flowchart LR
    B[Browser] -->|static page| V[Vercel: frontend/]
    B -->|HTTPS fetch, CORS| R[Render: FastAPI container]
    R -->|reader role, TLS| N[(Neon PostgreSQL: Chinook)]
    R -->|HTTPS| G[Groq API]
```

| Piece | Host | Free-tier notes (check current terms) |
|---|---|---|
| Database | Neon | Serverless Postgres; compute suspends when idle, so the first query after a pause is slower. |
| Backend | Render web service (Docker) | Spins down after inactivity; the first request can take tens of seconds. |
| Frontend | Vercel (static) | No server code; `build.mjs` injects the backend URL. |
| Model | Groq | Free tier with per-minute and per-day limits; the API rate limit and daily budget protect it. |

The browser calls Render directly (not through a Vercel rewrite). That way Render sees the
real client address for per-visitor rate limiting.

## 1. Neon: database and read-only role

1. Create a Neon project. Pick region **AWS eu-central-1 (Frankfurt)** to match `render.yaml`.
2. Copy the **owner** connection string (Dashboard → Connect). Use the direct (non-pooled) host for setup.
3. Paste it into `.env` after `NEON_ADMIN_URL=` (one line, no quotes), save, then run:

   ```powershell
   .\.venv\Scripts\Activate.ps1
   python -m scripts.setup_neon
   ```

   The script loads Chinook (11 tables), creates `querypilot_reader` with SELECT-only grants,
   read-only transactions and a 5 s statement timeout, and checks that the role can read but
   not write. It then writes the reader URL into `.env` as `DATABASE_URL` and **clears
   `NEON_ADMIN_URL`**, printing no password (`--print-url` prints the URL instead). Running it
   again without `QUERYLENS_READER_PASSWORD` set rotates the reader password.

4. Optional but recommended: replace the host in the reader URL with Neon's **pooled** host
   (contains `-pooler`).
5. Optional verification against Neon (`DATABASE_URL` is now the reader URL in `.env`):

   ```powershell
   $env:QUERYLENS_TEST_POSTGRES_URL = "<DATABASE_URL from .env>"
   pytest -q tests/test_postgres_integration.py
   python -m eval.run_eval
   ```

   Note: tests and scripts that do not set `DATABASE_URL` themselves now use Neon, because
   `.env` points there. Run `$env:DATABASE_URL = ""` first to use the bundled SQLite database.

The owner URL is used only by the setup script. Never give it to Render.

## 2. Render: backend API

1. Push the repository to GitHub (step 4 below), then in Render choose **New → Blueprint**
   and select the repository. Render reads `render.yaml`.
2. Enter the secrets when prompted:
   - `DATABASE_URL`: the Neon reader URL from step 1.
   - `GROQ_API_KEY`: from the Groq console.
   - `QUERYLENS_CORS_ORIGINS`: the Vercel URL from step 3, e.g. `https://querylens.vercel.app`
     (comma-separate several; no trailing slash needed). You can deploy first and fill this in after step 3.
3. After deploy, check `https://<service>.onrender.com/healthz` (process) and `/readyz` (database).
4. Check that rate limiting tells visitors apart: requests from two different networks should
   each get their own per-minute allowance. If every visitor shares one allowance, Render's
   proxy chain has more hops than configured. Raise `QUERYLENS_TRUSTED_PROXY_HOPS`.

## 3. Vercel: frontend

1. **Add New → Project** → import the repository → set **Root Directory** to `frontend`.
2. Add the environment variable `QUERYLENS_API_BASE = https://<service>.onrender.com`.
3. Deploy. `vercel.json` runs `node build.mjs`, which refuses anything but an `https://` origin.
4. Put the Vercel URL into Render's `QUERYLENS_CORS_ORIGINS` and redeploy the API.

## 4. GitHub

The code lives at <https://github.com/faraz-369/QueryLens>. The live deployment is <https://query-lens-faraz-mubeens-projects.vercel.app> (UI) and <https://querylens-3u9k.onrender.com> (API). CI (`.github/workflows/quality-gate.yml`) runs lint, a database
rebuild check, the tests, the fixture evaluation, a frontend build and a container smoke test.

## Configuration reference (backend)

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | bundled SQLite Chinook | Neon reader URL in production. |
| `GROQ_API_KEY` | none | Required for live planning (secret). |
| `GROQ_MODEL` | `openai/gpt-oss-120b` | Primary Groq model id (check the Groq console for current models). |
| `GROQ_FALLBACK_MODELS` | `qwen/qwen3.8-27b,openai/gpt-oss-20b` | Tried in order when the primary is rate limited (Groq free tier: ~100 requests/day per model). Empty disables. |
| `QUERYLENS_TEST_MODE` | `0` in the image | `1` = deterministic fixtures only. |
| `QUERYLENS_CORS_ORIGINS` | none | Browser origins allowed to call the API. |
| `QUERYLENS_RATE_LIMIT_PER_MINUTE` | `10` | Per-visitor limit; `0` disables. |
| `QUERYLENS_DAILY_QUERY_BUDGET` | `500` (`250` in `render.yaml`) | Global daily limit; `0` disables. Keep it below the models' combined daily quota. |
| `QUERYLENS_TRUST_PROXY` | `1` in the image | Read the client address from `X-Forwarded-For`. |
| `QUERYLENS_TRUSTED_PROXY_HOPS` | `1` | Trusted proxies in front of the app. |
| `QUERYLENS_SCHEMA_CACHE_SECONDS` | `300` | Schema metadata cache; `0` disables. |
| `PORT` | `7860` (Render sets its own) | Listen port. |

## Before sharing the link

- The live evaluation numbers and report files are in the README and `eval/results/`.
- Groq's free tier gives each model about 100 requests a day; one full evaluation run uses most
  of a model's daily quota, so do not run it on the day you demo.
- Never connect the public demo to a database with real or personal data.
