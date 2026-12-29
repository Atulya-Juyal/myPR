"""Bounded per-IP sliding-window rate limiter for the public review sandbox."""

from __future__ import annotations

import math
import threading
import time
from collections import OrderedDict, deque

from fastapi import Request


def extract_client_ip(request: Request, *, trusted_proxy_hops: int = 0) -> str:
    """Resolve client IP while safely respecting configured reverse-proxy hops."""
    if trusted_proxy_hops > 0:
        forwarded_for = request.headers.get("x-forwarded-for", "")
        if forwarded_for:
            parts = [part.strip() for part in forwarded_for.split(",") if part.strip()]
            if parts:
                idx = max(0, len(parts) - trusted_proxy_hops)
                return parts[idx]
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


class SlidingWindowRateLimiter:
    """Thread-safe per-IP sliding-window rate limiter with bounded bucket eviction."""

    def __init__(
        self,
        *,
        max_requests: int = 10,
        window_seconds: float = 60.0,
        max_clients: int = 4096,
    ) -> None:
        self._max_requests = max(1, max_requests)
        self._window_seconds = max(1.0, window_seconds)
        self._max_clients = max(16, max_clients)
        self._lock = threading.Lock()
        self._buckets: OrderedDict[str, deque[float]] = OrderedDict()

    def check(self, client_key: str) -> tuple[bool, int | None]:
        """Record a request if allowed; otherwise return `(False, retry_after_seconds)`."""
        now = time.monotonic()
        cutoff = now - self._window_seconds

        with self._lock:
            bucket = self._buckets.get(client_key)
            if bucket is None:
                if len(self._buckets) >= self._max_clients:
                    self._buckets.popitem(last=False)
                bucket = deque()
                self._buckets[client_key] = bucket
            else:
                self._buckets.move_to_end(client_key)

            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            if len(bucket) >= self._max_requests:
                oldest = bucket[0]
                retry_after = max(1, math.ceil((oldest + self._window_seconds) - now))
                return False, retry_after

            bucket.append(now)
            return True, None

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()
