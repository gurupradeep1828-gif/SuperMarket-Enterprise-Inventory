"""Sliding-window rate limiter with PostgreSQL serverless support and in-memory local fallback."""

from collections import defaultdict, deque
from datetime import timedelta
from threading import Lock
import time

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import RateLimitExceededError
from app.database.base import utc_now
from app.models.session import LoginHistory


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter for single-process dev/testing."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check(self, key: str, *, limit: int, window_seconds: int = 60) -> None:
        """Record an event and raise RateLimitExceededError if limit is exceeded."""
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._hits[key]
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                raise RateLimitExceededError(
                    f"Rate limit exceeded ({limit} requests per {window_seconds}s). Please retry shortly."
                )
            bucket.append(now)

    def reset(self) -> None:
        """Clear all recorded buckets (useful in test suites)."""
        with self._lock:
            self._hits.clear()


rate_limiter = SlidingWindowRateLimiter()


def check_login_rate_limit(
    db: Session,
    *,
    ip_address: str | None,
    email: str,
    limit: int,
    window_seconds: int = 60,
    use_db: bool = False,
) -> None:
    """Enforce distributed login rate limiting via LoginHistory in serverless mode, or in-memory locally."""
    normalized_email = email.lower().strip()
    if not use_db:
        rate_limiter.check(f"login:{ip_address}:{normalized_email}", limit=limit, window_seconds=window_seconds)
        return

    cutoff = utc_now() - timedelta(seconds=window_seconds)
    stmt = select(func.count(LoginHistory.id)).where(
        LoginHistory.email_attempted == normalized_email,
        LoginHistory.created_at >= cutoff,
    )
    if ip_address:
        stmt = stmt.where(LoginHistory.ip_address == ip_address)
    attempts = db.scalar(stmt) or 0
    if attempts >= limit:
        raise RateLimitExceededError(
            f"Rate limit exceeded ({limit} login attempts per {window_seconds}s). Please retry shortly."
        )
