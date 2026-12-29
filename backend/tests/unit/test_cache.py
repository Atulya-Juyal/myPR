"""Unit tests for the bounded TTL/LRU ReviewCache."""

from __future__ import annotations

import time

from app.schemas.review import PRMetadata, PRSummary, ReviewResult
from app.services.cache import CachedReviewEntry, ReviewCache, make_review_cache_key


def _entry(pr_ref: str = "acme/demo#1") -> CachedReviewEntry:
    meta = PRMetadata(
        pr_ref=pr_ref,
        title="Demo",
        author="octocat",
        repo="acme/demo",
        number=1,
        base_ref="main",
        head_ref="feat",
        head_sha="sha123",
        additions=1,
        deletions=0,
        changed_files=1,
    )
    summary = PRSummary(
        verdict="APPROVE",
        risk_score=5,
        executive_summary="Looks clean with no major findings.",
    )
    return CachedReviewEntry(
        result=ReviewResult(run_id="r1", metadata=meta, summary=summary),
        parsed_files=[],
        skipped_files=[],
        truncated=False,
        truncation_reason=None,
    )


def test_cache_key_hit_lru_eviction_and_disabled_mode() -> None:
    key1 = make_review_cache_key(pr_ref="a/b#1", head_sha="aaa", prompt_version="v1")
    key2 = make_review_cache_key(pr_ref="a/b#2", head_sha="bbb", prompt_version="v1")
    key3 = make_review_cache_key(pr_ref="a/b#3", head_sha="ccc", prompt_version="v1")
    assert key1 == "public:a/b#1:aaa:v1"
    assert (
        make_review_cache_key(pr_ref="a/b#1", head_sha="aaa", prompt_version="v1", scope="user:42")
        == "user:42:a/b#1:aaa:v1"
    )

    cache = ReviewCache(enabled=True, max_items=2, ttl_seconds=60)
    cache.set(key1, _entry("a/b#1"))
    cache.set(key2, _entry("a/b#2"))
    # Touch key1 so key2 becomes LRU.
    assert cache.get(key1) is not None
    cache.set(key3, _entry("a/b#3"))
    assert len(cache) == 2
    assert cache.get(key2) is None
    assert cache.get(key1) is not None
    assert cache.get(key3) is not None

    disabled = ReviewCache(enabled=False, max_items=2, ttl_seconds=60)
    disabled.set(key1, _entry())
    assert disabled.get(key1) is None


def test_cache_ttl_expiration(monkeypatch) -> None:
    now = {"t": 100.0}
    monkeypatch.setattr(time, "monotonic", lambda: now["t"])
    cache = ReviewCache(enabled=True, max_items=4, ttl_seconds=10)
    cache.set("k", _entry())
    assert cache.get("k") is not None
    now["t"] = 111.0
    assert cache.get("k") is None
