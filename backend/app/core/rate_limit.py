"""In-process token-bucket rate limiter.

Spec 10.4 says start without Redis. This implementation is correct for a
single API instance; `RateLimiter` is an interface boundary so a Redis-backed
implementation can replace it when we actually scale horizontally, without any
call site changing.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field


@dataclass
class _Bucket:
    tokens: float
    updated_at: float


@dataclass
class RateLimiter:
    """Token bucket keyed by an opaque client identity string."""

    rate_per_minute: int
    burst: int | None = None
    _buckets: dict[str, _Bucket] = field(default_factory=dict, repr=False)
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock, repr=False)

    def __post_init__(self) -> None:
        self._capacity = float(self.burst or self.rate_per_minute)
        self._refill_per_second = self.rate_per_minute / 60.0

    async def allow(self, key: str) -> bool:
        now = time.monotonic()
        async with self._lock:
            bucket = self._buckets.get(key)
            if bucket is None:
                self._buckets[key] = _Bucket(tokens=self._capacity - 1.0, updated_at=now)
                return True

            elapsed = now - bucket.updated_at
            bucket.tokens = min(
                self._capacity, bucket.tokens + elapsed * self._refill_per_second
            )
            bucket.updated_at = now

            if bucket.tokens < 1.0:
                return False
            bucket.tokens -= 1.0

            # Opportunistic eviction so the dict cannot grow unbounded.
            if len(self._buckets) > 10_000:
                cutoff = now - 300
                stale = [k for k, b in self._buckets.items() if b.updated_at < cutoff]
                for k in stale:
                    self._buckets.pop(k, None)

            return True
