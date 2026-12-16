# Deployment

QueryPilot ships as one container: FastAPI serves the API and the static UI, and the
bundled read-only `data/chinook.db` is the database. No database server is needed.

Free-tier terms change; check the provider's current limits before relying on them.

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `GROQ_API_KEY` | none | Required for live planning. Store it as a platform **secret**, never in the image. |
| `GROQ_MODEL` | `llama-3.3-70b-versatile` | Groq model id. |
| `SQLSENSE_TEST_MODE` | `0` in the image | `1` = deterministic fixtures only (no key needed). |
| `DATABASE_URL` | bundled Chinook | Override to point at another SQLite file or a PostgreSQL read-only role. |
| `SQLSENSE_RATE_LIMIT_PER_MINUTE` | `10` | Per-visitor requests per minute. `0` disables. |
| `SQLSENSE_DAILY_QUERY_BUDGET` | `500` | Global queries per UTC day, protecting the free model quota. `0` disables. |
| `SQLSENSE_TRUST_PROXY` | `1` in the image | Use the proxy-observed `X-Forwarded-For` entry as the client id. Set `0` when not behind a proxy. |
| `PORT` | `7860` | Listen port. |

## Option A: Hugging Face Spaces (Docker SDK)

1. Create a new Space, choose **Docker** as the SDK and the free CPU hardware.
2. In **Settings → Variables and secrets**, add a secret `GROQ_API_KEY`.
3. Push this repository to the Space. The Space's `README.md` must start with this
   front matter (add it in the Space copy; it is not needed on GitHub):

   ```yaml
   ---
   title: QueryPilot
   sdk: docker
   app_port: 7860
   ---
   ```

4. The Space builds the `Dockerfile`. Check `https://<space>.hf.space/healthz`.

## Option B: Render (free web service)

1. New → Web Service → connect the GitHub repository; Render detects the `Dockerfile`.
2. Add the environment variable `GROQ_API_KEY` (secret). Render sets `PORT` itself.
3. Health check path: `/healthz`. Free instances spin down when idle, so the first request is slow.

## Local container

```powershell
docker build -t querypilot .
docker run --rm -p 7860:7860 -e GROQ_API_KEY=$env:GROQ_API_KEY -e SQLSENSE_TRUST_PROXY=0 querypilot
```

## Before sharing the link

- Run `pytest -q` and the live evaluation; put the measured numbers (and the report
  file) in the README rather than estimates.
- Confirm the rate limit by sending more than the per-minute limit and expecting HTTP 429.
- Never point a public deployment at a database containing real or personal data.
