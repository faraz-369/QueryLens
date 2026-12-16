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
3. From this repository:

   ```powershell
   .\.venv\Scripts\Activate.ps1
   $env:NEON_ADMIN_URL = "postgresql://<owner>:<password>@<host>/neondb?sslmode=require"
   python -m scripts.setup_neon
   ```

   The script loads Chinook (11 tables), creates `querypilot_reader` with SELECT-only grants,
   read-only transactions and a 5 s statement timeout. It also checks that the role can read
   but not write. At the end it prints the reader `DATABASE_URL` **once**. Running it again
   without `QUERYPILOT_READER_PASSWORD` set rotates that password.

4. Optional but recommended: replace the host in the reader URL with Neon's **pooled** host
   (contains `-pooler`).
5. Optional verification against Neon:

   ```powershell
   $env:QUERYPILOT_TEST_POSTGRES_URL = "<reader url>"
   pytest -q tests/test_postgres_integration.py
   $env:DATABASE_URL = "<reader url>"; $env:SQLSENSE_TEST_MODE = "1"; python -m eval.run_eval
   ```

The owner URL is used only by the setup script. Never give it to Render.

## 2. Render: backend API

1. Push the repository to GitHub (step 4 below), then in Render choose **New → Blueprint**
   and select the repository. Render reads `render.yaml`.
2. Enter the secrets when prompted:
   - `DATABASE_URL`: the Neon reader URL from step 1.
   - `GROQ_API_KEY`: from the Groq console.
   - `SQLSENSE_CORS_ORIGINS`: the Vercel URL from step 3, e.g. `https://querypilot.vercel.app`
     (comma-separate several; no trailing slash needed). You can deploy first and fill this in after step 3.
3. After deploy, check `https://<service>.onrender.com/healthz` (process) and `/readyz` (database).
4. Check that rate limiting tells visitors apart: requests from two different networks should
   each get their own per-minute allowance. If every visitor shares one allowance, Render's
   proxy chain has more hops than configured. Raise `SQLSENSE_TRUSTED_PROXY_HOPS`.

## 3. Vercel: frontend

1. **Add New → Project** → import the repository → set **Root Directory** to `frontend`.
2. Add the environment variable `QUERYPILOT_API_BASE = https://<service>.onrender.com`.
3. Deploy. `vercel.json` runs `node build.mjs`, which refuses anything but an `https://` origin.
4. Put the Vercel URL into Render's `SQLSENSE_CORS_ORIGINS` and redeploy the API.

## 4. GitHub

Create the repository and push. CI (`.github/workflows/quality-gate.yml`) runs lint, a database
rebuild check, the tests, the fixture evaluation, a frontend build and a container smoke test.

## Configuration reference (backend)

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | bundled SQLite Chinook | Neon reader URL in production. |
| `GROQ_API_KEY` | none | Required for live planning (secret). |
| `GROQ_MODEL` | `llama-3.3-70b-versatile` | Groq model id. |
| `SQLSENSE_TEST_MODE` | `0` in the image | `1` = deterministic fixtures only. |
| `SQLSENSE_CORS_ORIGINS` | none | Browser origins allowed to call the API. |
| `SQLSENSE_RATE_LIMIT_PER_MINUTE` | `10` | Per-visitor limit; `0` disables. |
| `SQLSENSE_DAILY_QUERY_BUDGET` | `500` | Global daily limit; `0` disables. |
| `SQLSENSE_TRUST_PROXY` | `1` in the image | Read the client address from `X-Forwarded-For`. |
| `SQLSENSE_TRUSTED_PROXY_HOPS` | `1` | Trusted proxies in front of the app. |
| `SQLSENSE_SCHEMA_CACHE_SECONDS` | `300` | Schema metadata cache; `0` disables. |
| `PORT` | `7860` (Render sets its own) | Listen port. |

## Before sharing the link

- Run the live evaluation and put the measured numbers (with the report file) in the README.
- Never connect the public demo to a database with real or personal data.
