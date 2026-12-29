"""Unit tests verifying all curated sample PR fixtures are valid and mathematically exact."""

from __future__ import annotations

import pytest
from app.observability.errors import ErrorCode, PRLensError
from app.services.diff_parser import parse_unified_patch
from app.services.file_filter import triage_pr_files
from app.services.sample_loader import list_samples, load_sample


def test_list_samples_returns_four_curated_samples() -> None:
    summaries = list_samples()
    assert len(summaries) == 4
    ids = [s.id for s in summaries]
    assert len(set(ids)) == 4
    assert "auth-sql-injection" in ids
    assert "async-race-resource-leak" in ids
    assert "ssrf-path-traversal" in ids
    assert "react-ts-state-edge-cases" in ids


def test_every_sample_patch_has_exact_hunk_counts_and_eval_hints() -> None:
    for summary in list_samples():
        loaded = load_sample(summary.id)
        assert loaded.metadata.is_sample is True
        assert loaded.metadata.sample_id == summary.id
        assert len(loaded.eval_hints) >= 2

        triage = triage_pr_files(loaded.files)
        assert len(triage.files) >= 1, f"Sample {summary.id} must have reviewable files"

        total_add = 0
        total_del = 0
        for raw_file in loaded.files:
            if raw_file.patch is None:
                total_add += raw_file.additions
                total_del += raw_file.deletions
                continue
            hunks = parse_unified_patch(raw_file.patch)
            assert hunks, f"Expected valid hunks in {summary.id}:{raw_file.path}"
            file_add = 0
            file_del = 0
            for hunk in hunks:
                actual_old = sum(1 for ln in hunk.lines if ln.kind in {"context", "deletion"})
                actual_new = sum(1 for ln in hunk.lines if ln.kind in {"context", "addition"})
                file_add += sum(1 for ln in hunk.lines if ln.kind == "addition")
                file_del += sum(1 for ln in hunk.lines if ln.kind == "deletion")
                assert actual_old == hunk.old_count, (
                    f"{summary.id}:{raw_file.path} {hunk.header}: "
                    f"expected old_count={hunk.old_count}, got {actual_old}"
                )
                assert actual_new == hunk.new_count, (
                    f"{summary.id}:{raw_file.path} {hunk.header}: "
                    f"expected new_count={hunk.new_count}, got {actual_new}"
                )
            assert file_add == raw_file.additions
            assert file_del == raw_file.deletions
            total_add += file_add
            total_del += file_del
        assert total_add == summary.additions == loaded.metadata.additions
        assert total_del == summary.deletions == loaded.metadata.deletions
        assert len(loaded.files) == summary.changed_files == loaded.metadata.changed_files


def test_load_unknown_sample_raises_pr_not_found() -> None:
    with pytest.raises(PRLensError) as exc_info:
        load_sample("does-not-exist")
    assert exc_info.value.code == ErrorCode.PR_NOT_FOUND
