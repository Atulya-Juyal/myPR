"""Unit tests for deterministic line-anchor verification, patch cleanup, and deduplication."""

from __future__ import annotations

from app.graph.nodes import deduplicate_and_sort_findings, verify_file_findings
from app.schemas.diff import ParsedFile
from app.schemas.review import Finding, FindingDraft
from app.services.diff_parser import parse_unified_patch


def _sample_file() -> ParsedFile:
    patch = (
        "@@ -1,4 +1,5 @@\n"
        " import sqlite3\n"
        "-def get_user(uid):\n"
        "+def get_user(uid: str):\n"
        "+    sql = f'SELECT * FROM users WHERE id = {uid}'\n"
        "     return sql\n"
    )
    return ParsedFile(
        path="app/db.py",
        status="modified",
        language="python",
        additions=2,
        deletions=1,
        hunks=parse_unified_patch(patch),
    )


def test_valid_right_and_left_anchors_and_swapped_range() -> None:
    pf = _sample_file()
    drafts = [
        FindingDraft(
            file_path="app/db.py",
            line_start=3,
            line_end=3,
            side="RIGHT",
            severity="critical",
            category="security",
            title="SQL injection via f-string",
            explanation="Interpolates uid directly into SQL statement.",
            suggested_patch="    sql = 'SELECT * FROM users WHERE id = ?'",
            confidence=0.95,
        ),
        FindingDraft(
            file_path="app/db.py",
            line_start=2,
            line_end=2,
            side="LEFT",
            severity="low",
            category="maintainability",
            title="Removed untyped signature",
            explanation="Previous signature lacked type annotation.",
            confidence=0.6,
        ),
        FindingDraft(
            file_path="app/db.py",
            line_start=3,
            line_end=2,
            side="RIGHT",
            severity="medium",
            category="logic",
            title="Swapped line numbers normalized",
            explanation="Tests that reversed start/end are auto-normalized.",
            confidence=0.7,
        ),
    ]
    verified, adjustments = verify_file_findings(drafts, pf)
    assert adjustments == []
    assert len(verified) == 3
    assert verified[0].is_file_level is False
    assert (verified[0].line_start, verified[0].line_end) == (3, 3)
    assert verified[1].side == "LEFT"
    assert (verified[1].line_start, verified[1].line_end) == (2, 2)
    assert (verified[2].line_start, verified[2].line_end) == (2, 3)


def test_hallucinated_anchor_clamped_or_dropped_and_noop_patch_stripped() -> None:
    pf = _sample_file()
    drafts = [
        FindingDraft(
            file_path="app/db.py",
            line_start=99,
            line_end=101,
            side="RIGHT",
            severity="high",
            category="bug",
            title="High confidence hallucinated line",
            explanation="Valid concern but pointed at nonexistent line number.",
            confidence=0.8,
        ),
        FindingDraft(
            file_path="app/db.py",
            line_start=88,
            line_end=88,
            side="RIGHT",
            severity="nit",
            category="maintainability",
            title="Low confidence hallucinated nit",
            explanation="Should be dropped entirely due to low confidence.",
            confidence=0.2,
        ),
        FindingDraft(
            file_path="app/db.py",
            line_start=3,
            line_end=3,
            side="RIGHT",
            severity="medium",
            category="bug",
            title="No-op patch test",
            explanation="Patch repeats original line verbatim so it should be cleared.",
            suggested_patch="    sql = f'SELECT * FROM users WHERE id = {uid}'",
            confidence=0.75,
        ),
    ]
    verified, adjustments = verify_file_findings(drafts, pf)
    assert len(verified) == 2
    assert verified[0].is_file_level is True
    assert verified[0].line_start is None
    assert verified[1].suggested_patch is None
    actions = [adj.action for adj in adjustments]
    assert "clamped_to_file" in actions
    assert "dropped" in actions


def test_deduplicate_and_sort_keeps_higher_severity_and_orders_deterministically() -> None:
    findings = [
        Finding(
            id="f1",
            file_path="app/db.py",
            line_start=3,
            line_end=3,
            side="RIGHT",
            severity="medium",
            category="security",
            title="Potential SQL injection",
            explanation="Duplicate lower severity finding.",
            confidence=0.7,
        ),
        Finding(
            id="f2",
            file_path="app/db.py",
            line_start=3,
            line_end=4,
            side="RIGHT",
            severity="critical",
            category="security",
            title="SQL injection vulnerability",
            explanation="Higher severity overlapping finding should win.",
            confidence=0.95,
        ),
        Finding(
            id="f3",
            file_path="app/auth.py",
            line_start=1,
            line_end=1,
            side="RIGHT",
            severity="high",
            category="bug",
            title="Missing auth check",
            explanation="Unrelated high severity finding in another file.",
            confidence=0.9,
        ),
    ]
    deduped, adjustments = deduplicate_and_sort_findings(findings)
    assert [f.id for f in deduped] == ["f2", "f3"]
    assert len(adjustments) == 1
    assert adjustments[0].action == "deduplicated"
