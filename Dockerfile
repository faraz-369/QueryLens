# QueryLens container: works on Hugging Face Spaces (Docker SDK), Render, Fly.io or locally.
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=7860 \
    QUERYLENS_TEST_MODE=0 \
    QUERYLENS_TRUST_PROXY=1

# Run as an unprivileged user (uid 1000 is what Hugging Face Spaces expects).
RUN useradd --create-home --uid 1000 app
WORKDIR /app

COPY pyproject.toml README.md ./
COPY querylens ./querylens
COPY data/chinook.db ./data/chinook.db
# Editable install keeps data/ next to the package so the bundled DB is found.
RUN pip install --upgrade pip && pip install -e . && chown -R app:app /app

USER app
EXPOSE 7860
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request,os;urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"PORT\"]}/healthz')"
CMD ["sh", "-c", "uvicorn querylens.api.main:app --host 0.0.0.0 --port ${PORT}"]
