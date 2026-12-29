"""Optional bounded in-memory TTL/LRU cache for completed PR reviews."""

from __future__ import annotations

import threading
import time
from collections import OrderedDict
from dataclasses import dataclass

from app.schemas.diff import ParsedFile, SkippedFile
from app.schemas.review import ReviewResult


@dataclass(frozen=True, slots=True)
class CachedReviewEntry:
    """Cached review payload including parsed diffs for fast SSE replay."""

    result: ReviewResult
    parsed_files: list[ParsedFile]
    skipped_files: list[SkippedFile]
    truncated: bool
    truncation_reason: str | None


def make_review_cache_key(
    *,
    pr_ref: str,
    head_sha: str,
    prompt_version: str,
    scope: str = "public",
) -> str:
    """Build deterministic cache key scoped by tenant/user, PR commit SHA, and prompt version."""
    return f"{scope}:{pr_ref}:{head_sha}:{prompt_version}"


class ReviewCache:
    """Thread-safe bounded LRU cache with monotonic TTL expiration."""

    def __init__(
        self,
        *,
        enabled: bool = True,
        max_items: int = 128,
        ttl_seconds: int = 1800,
    ) -> None:
        self._enabled = enabled
        self._max_items = max(1, max_items)
        self._ttl_seconds = max(1, ttl_seconds)
        self._lock = threading.Lock()
        self._entries: OrderedDict[str, tuple[float, CachedReviewEntry]] = OrderedDict()

    @property
    def enabled(self) -> bool:
        return self._enabled

    def get(self, key: str) -> CachedReviewEntry | None:
        if not self._enabled:
            return None
        now = time.monotonic()
        with self._lock:
            item = self._entries.get(key)
            if item is None:
                return None
            expires_at, entry = item
            if now >= expires_at:
                self._entries.pop(key, None)
                return None
            self._entries.move_to_end(key)
            return entry

    def set(self, key: str, entry: CachedReviewEntry) -> None:
        if not self._enabled:
            return
        expires_at = time.monotonic() + self._ttl_seconds
        with self._lock:
            self._entries[key] = (expires_at, entry)
            self._entries.move_to_end(key)
            while len(self._entries) > self._max_items:
                self._entries.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()

    def __len__(self) -> int:
        with self._lock:
            return len(self._entries)
