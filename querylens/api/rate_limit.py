"""In-process rate limiting for the public demo.

Two limits protect a free-tier model quota:
- a per-client sliding window (``QUERYLENS_RATE_LIMIT_PER_MINUTE``, default 10);
- a global daily budget of query requests (``QUERYLENS_DAILY_QUERY_BUDGET``, default 500).

State is per process and resets on restart. That is adequate for a single
small instance; a multi-instance deployment would need a shared store.
"""
from __future__ import annotations

import os
import threading
import time
from collections import deque
from datetime import UTC, datetime

from fastapi import Request


def _env_int(name: str, default: int) -> int:
    try:
        return max(0, int(os.getenv(name, str(default))))
    except ValueError:
        return default


class RateLimiter:
    def __init__(self, per_minute: int, daily_budget: int, window_seconds: float = 60.0,
                 clock=time.monotonic) -> None:
        self.per_minute = per_minute
        self.daily_budget = daily_budget
        self.window_seconds = window_seconds
        self._clock = clock
        self._hits: dict[str, deque[float]] = {}
        self._day = ""
        self._day_count = 0
        self._lock = threading.Lock()

    def check(self, client_id: str) -> tuple[bool, int, str]:
        """Return (allowed, retry_after_seconds, reason)."""
        now = self._clock()
        today = datetime.now(UTC).strftime("%Y-%m-%d")
        with self._lock:
            if today != self._day:
                self._day, self._day_count = today, 0
            if self.daily_budget and self._day_count >= self.daily_budget:
                return False, 3600, "daily_budget_exhausted"

            hits = self._hits.setdefault(client_id, deque())
            while hits and now - hits[0] >= self.window_seconds:
                hits.popleft()
            if self.per_minute and len(hits) >= self.per_minute:
                retry_after = int(self.window_seconds - (now - hits[0])) + 1
                return False, retry_after, "rate_limited"

            hits.append(now)
            self._day_count += 1
            if len(self._hits) > 10_000:  # bound memory under many distinct clients
                stale = [key for key, value in self._hits.items() if not value or now - value[-1] >= self.window_seconds]
                for key in stale:
                    del self._hits[key]
            return True, 0, ""


def client_id(request: Request) -> str:
    """Identify the caller. X-Forwarded-For is trusted only behind a known proxy.

    Each trusted proxy appends the address it saw, so with N trusted hops
    (``QUERYLENS_TRUSTED_PROXY_HOPS``, default 1) the client is the N-th entry
    from the right. Entries further left are client-supplied and can be spoofed.
    """
    if os.getenv("QUERYLENS_TRUST_PROXY", "") == "1":
        forwarded = request.headers.get("x-forwarded-for", "")
        entries = [part.strip() for part in forwarded.split(",") if part.strip()]
        hops = max(1, _env_int("QUERYLENS_TRUSTED_PROXY_HOPS", 1))
        if entries:
            return entries[-min(hops, len(entries))]
    return request.client.host if request.client else "unknown"


def from_env() -> RateLimiter:
    return RateLimiter(
        per_minute=_env_int("QUERYLENS_RATE_LIMIT_PER_MINUTE", 10),
        daily_budget=_env_int("QUERYLENS_DAILY_QUERY_BUDGET", 500),
    )
