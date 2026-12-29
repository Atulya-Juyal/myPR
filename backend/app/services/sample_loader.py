"""Loader for curated bundled sample PR fixtures."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from app.observability.errors import ErrorCode, PRLensError
from app.schemas.samples import LoadedSample, SampleSummary

_SAMPLES_DIR = Path(__file__).resolve().parents[2] / "data" / "samples"
_DISPLAY_ORDER: tuple[str, ...] = (
    "auth-sql-injection",
    "async-race-resource-leak",
    "ssrf-path-traversal",
    "react-ts-state-edge-cases",
)


@lru_cache(maxsize=1)
def _load_all_samples_cached() -> dict[str, LoadedSample]:
    samples: dict[str, LoadedSample] = {}
    if not _SAMPLES_DIR.is_dir():
        return samples

    for path in sorted(_SAMPLES_DIR.glob("*.json")):
        raw = json.loads(path.read_text(encoding="utf-8"))
        loaded = LoadedSample.model_validate(raw)
        if loaded.summary.id in samples:
            raise ValueError(f"Duplicate sample id: {loaded.summary.id}")
        samples[loaded.summary.id] = loaded
    return samples


def list_samples() -> list[SampleSummary]:
    """Return ordered public metadata for all curated sample PRs."""
    loaded_map = _load_all_samples_cached()
    ordered_ids = [sid for sid in _DISPLAY_ORDER if sid in loaded_map]
    extra_ids = sorted(sid for sid in loaded_map if sid not in _DISPLAY_ORDER)
    return [loaded_map[sid].summary for sid in (*ordered_ids, *extra_ids)]


def load_sample(sample_id: str) -> LoadedSample:
    """Return the full curated sample fixture for `sample_id`, or raise PR_NOT_FOUND."""
    loaded_map = _load_all_samples_cached()
    sample = loaded_map.get(sample_id)
    if sample is None:
        raise PRLensError(
            ErrorCode.PR_NOT_FOUND,
            f"Sample PR '{sample_id}' was not found.",
        )
    return sample
