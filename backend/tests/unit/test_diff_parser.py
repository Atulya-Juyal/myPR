"""Unit tests for unified diff parsing and language detection."""

from __future__ import annotations

from app.services.diff_parser import detect_language, parse_unified_patch


def test_parse_empty_or_none_patch() -> None:
    assert parse_unified_patch(None) == []
    assert parse_unified_patch("") == []
    assert parse_unified_patch("   \n\t  ") == []


def test_parse_multi_hunk_patch_with_exact_line_numbers() -> None:
    patch = (
        "@@ -10,4 +10,5 @@ def process():\n"
        " ctx_a\n"
        "-old_b\n"
        "+new_b1\n"
        "+new_b2\n"
        " ctx_c\n"
        "@@ -30,2 +31,1 @@\n"
        "-removed_line\n"
        " kept_line\n"
    )
    hunks = parse_unified_patch(patch)
    assert len(hunks) == 2

    first = hunks[0]
    assert first.old_start == 10
    assert first.old_count == 4
    assert first.new_start == 10
    assert first.new_count == 5
    assert [(ln.kind, ln.old_line, ln.new_line, ln.content) for ln in first.lines] == [
        ("context", 10, 10, "ctx_a"),
        ("deletion", 11, None, "old_b"),
        ("addition", None, 11, "new_b1"),
        ("addition", None, 12, "new_b2"),
        ("context", 12, 13, "ctx_c"),
    ]

    second = hunks[1]
    assert [(ln.kind, ln.old_line, ln.new_line, ln.content) for ln in second.lines] == [
        ("deletion", 30, None, "removed_line"),
        ("context", 31, 31, "kept_line"),
    ]


def test_parse_new_file_omitted_count_and_no_eof_newline() -> None:
    patch = "@@ -0,0 +1,2 @@\n+line_one\n+line_two\n\\ No newline at end of file\n"
    hunks = parse_unified_patch(patch)
    assert len(hunks) == 1
    assert hunks[0].lines[0].new_line == 1
    assert hunks[0].lines[1].new_line == 2
    assert hunks[0].lines[1].no_newline_at_eof is True

    single_line = parse_unified_patch("@@ -5 +5 @@\n-old\n+new\n")
    assert single_line[0].old_count == 1
    assert single_line[0].new_count == 1


def test_parse_deleted_file_with_crlf_and_headers() -> None:
    patch = "--- a/old.py\r\n+++ /dev/null\r\n@@ -1,2 +0,0 @@\r\n-a = 1\r\n-b = 2\r\n"
    hunks = parse_unified_patch(patch)
    assert len(hunks) == 1
    assert [(ln.kind, ln.old_line, ln.new_line) for ln in hunks[0].lines] == [
        ("deletion", 1, None),
        ("deletion", 2, None),
    ]


def test_detect_language() -> None:
    assert detect_language("backend/app/main.py") == "python"
    assert detect_language("frontend/src/App.tsx") == "tsx"
    assert detect_language("Dockerfile") == "dockerfile"
    assert detect_language("Dockerfile.prod") == "dockerfile"
    assert detect_language("unknown/file.customext") is None
