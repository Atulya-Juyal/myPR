"""Unit tests for file filtering, budget caps, and risk scoring."""

from __future__ import annotations

from app.schemas.samples import RawChangedFile
from app.services.file_filter import compute_risk_score, triage_pr_files


def _simple_patch(lines: int = 3) -> str:
    body = "\n".join(f"+val_{i} = {i}" for i in range(lines))
    return f"@@ -0,0 +1,{lines} @@\n{body}\n"


def test_skips_noise_files_with_reasons() -> None:
    raw = [
        RawChangedFile(path="uv.lock", status="modified", patch=_simple_patch()),
        RawChangedFile(path="dist/bundle.js", status="added", patch=_simple_patch()),
        RawChangedFile(path="public/app.min.js", status="added", patch=_simple_patch()),
        RawChangedFile(path="assets/logo.png", status="added", patch=None),
        RawChangedFile(path="src/binary.bin", status="modified", patch=None),
        RawChangedFile(path="app/main.py", status="modified", additions=3, patch=_simple_patch()),
    ]
    result = triage_pr_files(raw)
    assert [f.path for f in result.files] == ["app/main.py"]
    assert len(result.skipped_files) == 5
    reasons = {s.path: s.reason.lower() for s in result.skipped_files}
    assert "lockfile" in reasons["uv.lock"]
    assert "vendored" in reasons["dist/bundle.js"]
    assert "minified" in reasons["public/app.min.js"]
    assert "binary" in reasons["assets/logo.png"]
    assert "no text diff" in reasons["src/binary.bin"]
    assert result.truncated is False


def test_ranks_high_risk_files_ahead_of_docs_and_tests() -> None:
    auth_patch = (
        "@@ -1,1 +1,2 @@\n-pass\n+conn.execute(f'SELECT * FROM users WHERE email = {email}')\n"
    )
    auth_score = compute_risk_score("app/auth/login.py", auth_patch, 1, 1)
    readme_score = compute_risk_score("README.md", _simple_patch(2), 2, 0)
    test_score = compute_risk_score("tests/test_utils.py", _simple_patch(2), 2, 0)
    assert auth_score > test_score > readme_score


def test_enforces_max_files_per_line_and_byte_budgets() -> None:
    raw = [
        RawChangedFile(
            path="app/auth/login.py",
            status="modified",
            additions=2,
            patch="@@ -0,0 +1,2 @@\n+SELECT * FROM users\n+password = 'x'\n",
        ),
        RawChangedFile(path="app/utils.py", status="modified", additions=3, patch=_simple_patch(3)),
        RawChangedFile(path="README.md", status="modified", additions=3, patch=_simple_patch(3)),
        RawChangedFile(
            path="app/huge.py",
            status="added",
            additions=20,
            patch=_simple_patch(20),
        ),
    ]
    result = triage_pr_files(raw, max_files=2, max_lines_per_file=10, max_diff_bytes=10_000)
    assert result.truncated is True
    assert result.truncation_reason is not None
    assert [f.path for f in result.files] == ["app/auth/login.py", "app/utils.py"]
    skipped_map = {s.path: s.reason for s in result.skipped_files}
    assert "per-file limit" in skipped_map["app/huge.py"]
    assert "max files limit" in skipped_map["README.md"]

    byte_limited = triage_pr_files(
        [
            RawChangedFile(path="a.py", status="added", additions=5, patch=_simple_patch(5)),
            RawChangedFile(path="b.py", status="added", additions=5, patch=_simple_patch(5)),
        ],
        max_files=10,
        max_diff_bytes=len(_simple_patch(5).encode("utf-8")) + 5,
    )
    assert byte_limited.truncated is True
    assert len(byte_limited.files) == 1
    assert "byte budget" in byte_limited.skipped_files[0].reason
