"""Unit tests for the per-IP sliding-window rate limiter and proxy-aware IP extraction."""

from __future__ import annotations

import time
from types import SimpleNamespace

from app.services.rate_limiter import SlidingWindowRateLimiter, extract_client_ip


def _fake_request(host: str | None = "127.0.0.1", xff: str | None = None):
    headers: dict[str, str] = {}
    if xff is not None:
        headers["x-forwarded-for"] = xff
    return SimpleNamespace(
        client=SimpleNamespace(host=host) if host is not None else None,
        headers=headers,
    )


def test_extract_client_ip_respects_trusted_proxy_hops() -> None:
    req = _fake_request(host="10.0.0.1", xff="203.0.113.99, 198.51.100.42")
    assert extract_client_ip(req, trusted_proxy_hops=0) == "10.0.0.1"
    assert extract_client_ip(req, trusted_proxy_hops=1) == "198.51.100.42"
    assert extract_client_ip(req, trusted_proxy_hops=2) == "203.0.113.99"
    assert extract_client_ip(req, trusted_proxy_hops=5) == "203.0.113.99"
    assert extract_client_ip(_fake_request(host=None), trusted_proxy_hops=0) == "unknown"


def test_sliding_window_allows_blocks_and_evicts_expired(monkeypatch) -> None:
    now = {"t": 100.0}
    monkeypatch.setattr(time, "monotonic", lambda: now["t"])
    limiter = SlidingWindowRateLimiter(max_requests=2, window_seconds=60.0)

    assert limiter.check("ip-1") == (True, None)
    now["t"] = 110.0
    assert limiter.check("ip-1") == (True, None)

    allowed, retry_after = limiter.check("ip-1")
    assert allowed is False
    assert retry_after == 50  # oldest was at t=100, window expires at t=160

    # Different IP is isolated.
    assert limiter.check("ip-2") == (True, None)

    # Advance past first slot expiration.
    now["t"] = 160.1
    assert limiter.check("ip-1") == (True, None)


def test_rate_limiter_bounds_tracked_ip_buckets() -> None:
    limiter = SlidingWindowRateLimiter(max_requests=1, window_seconds=60.0, max_clients=16)
    for i in range(25):
        limiter.check(f"192.0.2.{i}")
    # Oldest bucket evicted so it is treated as fresh.
    assert limiter.check("192.0.2.0") == (True, None)
