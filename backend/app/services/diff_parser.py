"""Unified diff parser tracking exact old/new line numbers per hunk."""

from __future__ import annotations

import re
from pathlib import PurePosixPath

from app.schemas.diff import DiffHunk, DiffLine, DiffLineKind

_HUNK_HEADER_RE = re.compile(
    r"^@@ -(?P<old_start>\d+)(?:,(?P<old_count>\d+))? "
    r"\+(?P<new_start>\d+)(?:,(?P<new_count>\d+))? @@(?P<section>.*)$"
)

_EXT_LANGUAGE_MAP: dict[str, str] = {
    ".py": "python",
    ".pyi": "python",
    ".ts": "typescript",
    ".tsx": "tsx",
    ".js": "javascript",
    ".jsx": "jsx",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".json": "json",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".toml": "toml",
    ".sql": "sql",
    ".sh": "bash",
    ".bash": "bash",
    ".go": "go",
    ".rs": "rust",
    ".java": "java",
    ".kt": "kotlin",
    ".rb": "ruby",
    ".php": "php",
    ".cs": "csharp",
    ".cpp": "cpp",
    ".c": "c",
    ".h": "c",
    ".html": "html",
    ".css": "css",
    ".scss": "scss",
    ".md": "markdown",
    ".xml": "xml",
    ".tf": "hcl",
    ".env": "dotenv",
}

_FILENAME_LANGUAGE_MAP: dict[str, str] = {
    "dockerfile": "dockerfile",
    "makefile": "makefile",
    "procfile": "yaml",
    ".gitignore": "plaintext",
    ".env.example": "dotenv",
}


def detect_language(path: str) -> str | None:
    """Infer a syntax-highlighting language slug from a repository file path."""
    pure = PurePosixPath(path)
    name_lower = pure.name.lower()
    if name_lower in _FILENAME_LANGUAGE_MAP:
        return _FILENAME_LANGUAGE_MAP[name_lower]
    if name_lower.startswith("dockerfile."):
        return "dockerfile"
    suffix = pure.suffix.lower()
    return _EXT_LANGUAGE_MAP.get(suffix)


def parse_unified_patch(patch: str | None) -> list[DiffHunk]:
    """Parse a GitHub unified diff patch into structured hunks with exact line numbers.

    Returns an empty list when `patch` is `None` or blank (e.g., binary files or patches
    omitted by GitHub due to size).
    """
    if not patch:
        return []

    normalized = patch.replace("\r\n", "\n").replace("\r", "\n")
    if not normalized.strip():
        return []

    hunks: list[DiffHunk] = []
    current_header: str | None = None
    old_start = 0
    old_count = 0
    new_start = 0
    new_count = 0
    old_line_cursor = 0
    new_line_cursor = 0
    current_lines: list[DiffLine] = []

    def _flush_hunk() -> None:
        if current_header is not None:
            hunks.append(
                DiffHunk(
                    header=current_header,
                    old_start=old_start,
                    old_count=old_count,
                    new_start=new_start,
                    new_count=new_count,
                    lines=current_lines.copy(),
                )
            )
            current_lines.clear()

    for raw_line in normalized.split("\n"):
        match = _HUNK_HEADER_RE.match(raw_line)
        if match:
            _flush_hunk()
            current_header = raw_line
            old_start = int(match.group("old_start"))
            old_count = int(match.group("old_count")) if match.group("old_count") is not None else 1
            new_start = int(match.group("new_start"))
            new_count = int(match.group("new_count")) if match.group("new_count") is not None else 1
            old_line_cursor = old_start
            new_line_cursor = new_start
            continue

        # Ignore metadata lines that may appear before the first hunk header.
        if current_header is None:
            continue

        if raw_line.startswith("\\ No newline at end of file"):
            if current_lines:
                prev = current_lines[-1]
                current_lines[-1] = prev.model_copy(update={"no_newline_at_eof": True})
            continue

        if not raw_line:
            # Trailing newline after split produces a final empty string outside hunk counts.
            continue

        prefix = raw_line[0]
        content = raw_line[1:]

        kind: DiffLineKind
        old_num: int | None
        new_num: int | None

        if prefix == "+":
            kind = "addition"
            old_num = None
            new_num = new_line_cursor
            new_line_cursor += 1
        elif prefix == "-":
            kind = "deletion"
            old_num = old_line_cursor
            new_num = None
            old_line_cursor += 1
        elif prefix == " ":
            kind = "context"
            old_num = old_line_cursor
            new_num = new_line_cursor
            old_line_cursor += 1
            new_line_cursor += 1
        else:
            # Defensive fallback: ignore unrecognized trailing marker lines.
            continue

        current_lines.append(
            DiffLine(
                kind=kind,
                content=content,
                old_line=old_num,
                new_line=new_num,
            )
        )

    _flush_hunk()
    return hunks
