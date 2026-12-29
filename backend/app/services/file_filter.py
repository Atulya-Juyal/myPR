"""Deterministic file filtering, budget enforcement, and risk-based prioritization."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import cast

from app.schemas.diff import FileChangeStatus, ParsedFile, SkippedFile
from app.schemas.samples import RawChangedFile
from app.services.diff_parser import detect_language, parse_unified_patch

_VALID_STATUSES: set[str] = {"added", "modified", "removed", "renamed", "copied", "changed"}

_LOCKFILE_NAMES: frozenset[str] = frozenset(
    {
        "uv.lock",
        "package-lock.json",
        "pnpm-lock.yaml",
        "yarn.lock",
        "bun.lock",
        "bun.lockb",
        "cargo.lock",
        "poetry.lock",
        "pipfile.lock",
        "gemfile.lock",
        "composer.lock",
        "go.sum",
        "podfile.lock",
    }
)

_SKIP_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".png",
        ".jpg",
        ".jpeg",
        ".gif",
        ".webp",
        ".svg",
        ".ico",
        ".bmp",
        ".tiff",
        ".pdf",
        ".zip",
        ".tar",
        ".gz",
        ".bz2",
        ".7z",
        ".rar",
        ".wasm",
        ".so",
        ".dll",
        ".dylib",
        ".exe",
        ".pyc",
        ".pyo",
        ".class",
        ".jar",
        ".woff",
        ".woff2",
        ".ttf",
        ".otf",
        ".eot",
        ".mp3",
        ".mp4",
        ".wav",
        ".mov",
        ".avi",
        ".sqlite",
        ".db",
        ".map",
        ".snap",
    }
)

_SKIP_DIR_SEGMENTS: frozenset[str] = frozenset(
    {
        "node_modules",
        ".next",
        "dist",
        "build",
        "vendor",
        "coverage",
        "__pycache__",
        ".venv",
    }
)

_GENERATED_SUFFIXES: tuple[str, ...] = (
    ".min.js",
    ".min.css",
    ".bundle.js",
    ".generated.ts",
    ".generated.js",
    ".generated.py",
    ".g.dart",
    "_pb2.py",
    "_pb2_grpc.py",
    ".pb.go",
    ".d.ts",
)

_HIGH_RISK_PATH_RE = re.compile(
    r"(?i)(auth|login|signin|oauth|jwt|token|session|crypto|cipher|hash|secret|password|passwd|"
    r"permission|rbac|acl|admin|sql|query|database|db|migration|exec|shell|subprocess|"
    r"upload|download|file|path|proxy|fetch|http|client|redirect|webhook|payment|billing|"
    r"middleware|route|router|endpoint|api|security|config|settings|dockerfile|\.github/workflows)"
)

_HIGH_RISK_CODE_PATTERNS: tuple[tuple[re.Pattern[str], int], ...] = (
    (
        re.compile(
            r"(?i)\b(execute|executemany|raw\(|SELECT\s+.*FROM|INSERT\s+INTO|DELETE\s+FROM)"
        ),
        18,
    ),
    (
        re.compile(r"\b(subprocess|os\.system|os\.popen|eval\(|exec\(|pickle\.loads|yaml\.load\()"),
        20,
    ),
    (re.compile(r"\b(dangerouslySetInnerHTML|innerHTML|outerHTML|document\.write)\b"), 18),
    (re.compile(r"(?i)\b(verify\s*=\s*False|rejectUnauthorized\s*:\s*false|disable_ssl)\b"), 18),
    (re.compile(r"(?i)\b(jwt|bearer|hmac|bcrypt|argon2|sha256|md5|secret_key|password)\b"), 12),
    (re.compile(r"\b(async\s+def|await\s+|asyncio\.|create_task|Promise\.all|useEffect\()"), 10),
    (
        re.compile(r"\b(httpx\.|requests\.|urllib\.request|fetch\(|open\(|os\.path\.join|Path\()"),
        10,
    ),
    (re.compile(r"\b(AbortController|try:|except\s+Exception|catch\s*\()"), 6),
)

_CODE_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".py",
        ".ts",
        ".tsx",
        ".js",
        ".jsx",
        ".mjs",
        ".cjs",
        ".go",
        ".rs",
        ".java",
        ".kt",
        ".rb",
        ".php",
        ".sql",
    }
)

_DOC_EXTENSIONS: frozenset[str] = frozenset({".md", ".mdx", ".rst", ".txt"})
_TEST_PATH_RE = re.compile(r"(?i)(^|/)(tests?|__tests__|spec)(/|$)|\.(test|spec)\.[a-z]+$")


@dataclass(frozen=True, slots=True)
class TriageResult:
    """Output of deterministic filtering, diff parsing, and risk ranking."""

    files: list[ParsedFile]
    skipped_files: list[SkippedFile]
    truncated: bool
    truncation_reason: str | None
    total_patch_bytes: int


def _normalize_status(raw_status: str) -> FileChangeStatus:
    lowered = raw_status.lower()
    if lowered in _VALID_STATUSES:
        return cast(FileChangeStatus, lowered)
    return "changed"


def _get_skip_reason(file_entry: RawChangedFile) -> str | None:
    path = file_entry.path
    pure = PurePosixPath(path)
    name_lower = pure.name.lower()
    parts_lower = {part.lower() for part in pure.parts[:-1]}

    if name_lower in _LOCKFILE_NAMES:
        return "Lockfile skipped to focus review on source changes"
    if parts_lower & _SKIP_DIR_SEGMENTS:
        return "Generated or vendored directory skipped"
    if any(name_lower.endswith(suffix) for suffix in _GENERATED_SUFFIXES):
        return "Minified, declaration, or generated artifact skipped"
    if pure.suffix.lower() in _SKIP_EXTENSIONS:
        return f"Binary, snapshot, or non-code asset ({pure.suffix.lower()}) skipped"
    if not file_entry.patch or not file_entry.patch.strip():
        return "No text diff available (binary file or patch omitted by GitHub)"
    return None


def compute_risk_score(path: str, patch: str, additions: int, deletions: int) -> int:
    """Compute a deterministic 0-100 risk score used to prioritize review order."""
    score = 20
    pure = PurePosixPath(path)
    ext = pure.suffix.lower()

    if ext in _CODE_EXTENSIONS:
        score += 12
    elif ext in _DOC_EXTENSIONS:
        score -= 12

    if _HIGH_RISK_PATH_RE.search(path):
        score += 22

    if _TEST_PATH_RE.search(path):
        score -= 10

    added_or_context = "\n".join(
        line[1:] for line in patch.splitlines() if line.startswith("+") or line.startswith(" ")
    )
    pattern_bonus = 0
    for pattern, weight in _HIGH_RISK_CODE_PATTERNS:
        if pattern.search(added_or_context):
            pattern_bonus += weight
    score += min(pattern_bonus, 38)

    churn = additions + deletions
    if churn >= 150:
        score += 10
    elif churn >= 40:
        score += 6
    elif churn >= 10:
        score += 3

    return max(0, min(100, score))


def triage_pr_files(
    raw_files: list[RawChangedFile],
    *,
    max_files: int = 20,
    max_diff_bytes: int = 250_000,
    max_lines_per_file: int = 1200,
) -> TriageResult:
    """Filter noise files, parse unified diffs, rank by risk, and enforce budgets."""
    candidates: list[tuple[ParsedFile, int]] = []
    skipped: list[SkippedFile] = []

    for raw in raw_files:
        status = _normalize_status(raw.status)
        skip_reason = _get_skip_reason(raw)
        if skip_reason is not None:
            skipped.append(
                SkippedFile(
                    path=raw.path,
                    status=status,
                    reason=skip_reason,
                    additions=raw.additions,
                    deletions=raw.deletions,
                )
            )
            continue

        patch_text = raw.patch or ""
        patch_lines = patch_text.count("\n") + 1
        if patch_lines > max_lines_per_file:
            skipped.append(
                SkippedFile(
                    path=raw.path,
                    status=status,
                    reason=(
                        f"Diff exceeds per-file limit ({patch_lines} lines > {max_lines_per_file})"
                    ),
                    additions=raw.additions,
                    deletions=raw.deletions,
                )
            )
            continue

        hunks = parse_unified_patch(patch_text)
        if not hunks:
            skipped.append(
                SkippedFile(
                    path=raw.path,
                    status=status,
                    reason="Patch contained no parseable unified diff hunks",
                    additions=raw.additions,
                    deletions=raw.deletions,
                )
            )
            continue

        risk_score = compute_risk_score(raw.path, patch_text, raw.additions, raw.deletions)
        parsed = ParsedFile(
            path=raw.path,
            previous_path=raw.previous_path,
            status=status,
            language=detect_language(raw.path),
            additions=raw.additions,
            deletions=raw.deletions,
            risk_score=risk_score,
            hunks=hunks,
        )
        patch_bytes = len(patch_text.encode("utf-8"))
        candidates.append((parsed, patch_bytes))

    # Highest risk first, then largest churn, then deterministic path order.
    candidates.sort(
        key=lambda item: (
            -item[0].risk_score,
            -(item[0].additions + item[0].deletions),
            item[0].path,
        )
    )

    selected: list[ParsedFile] = []
    total_bytes = 0
    truncated = False
    hit_file_cap = False
    hit_byte_cap = False

    for parsed, patch_bytes in candidates:
        if len(selected) >= max_files:
            truncated = True
            hit_file_cap = True
            skipped.append(
                SkippedFile(
                    path=parsed.path,
                    status=parsed.status,
                    reason=f"Skipped due to max files limit ({max_files})",
                    additions=parsed.additions,
                    deletions=parsed.deletions,
                )
            )
            continue

        if total_bytes + patch_bytes > max_diff_bytes:
            truncated = True
            hit_byte_cap = True
            skipped.append(
                SkippedFile(
                    path=parsed.path,
                    status=parsed.status,
                    reason=f"Skipped due to diff byte budget ({max_diff_bytes:,} bytes)",
                    additions=parsed.additions,
                    deletions=parsed.deletions,
                )
            )
            continue

        selected.append(parsed)
        total_bytes += patch_bytes

    truncation_reason: str | None = None
    if hit_file_cap and hit_byte_cap:
        truncation_reason = (
            f"Review prioritized highest-risk files within limits "
            f"({max_files} files, {max_diff_bytes:,} bytes)."
        )
    elif hit_file_cap:
        truncation_reason = f"Review prioritized the top {max_files} highest-risk files."
    elif hit_byte_cap:
        truncation_reason = (
            f"Review prioritized highest-risk files within the {max_diff_bytes:,}-byte diff budget."
        )

    return TriageResult(
        files=selected,
        skipped_files=skipped,
        truncated=truncated,
        truncation_reason=truncation_reason,
        total_patch_bytes=total_bytes,
    )
