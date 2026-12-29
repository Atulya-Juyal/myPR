"""Unit tests for config, error taxonomy, secret redaction, and SSE event schemas."""

from __future__ import annotations

from app.config import Settings
from app.observability.errors import ERROR_POLICIES, ErrorCode, PRLensError
from app.observability.logging import REDACTED, build_secret_redactor
from app.schemas.events import (
    FindingCreatedEvent,
    RunStartedEvent,
    RunStartedPayload,
    SSEEvent,
)
from app.schemas.review import Finding
from pydantic import TypeAdapter


def test_settings_parses_comma_separated_origins() -> None:
    settings = Settings(allowed_origins="https://pr-lens.vercel.app, http://localhost:3000")  # type: ignore[arg-type]
    assert settings.allowed_origins == [
        "https://pr-lens.vercel.app",
        "http://localhost:3000",
    ]


def test_settings_normalizes_empty_secrets_to_none() -> None:
    settings = Settings(
        gemini_api_key="",  # type: ignore[arg-type]
        github_token="   ",  # type: ignore[arg-type]
        langsmith_api_key="",  # type: ignore[arg-type]
    )
    assert not settings.is_gemini_configured
    assert not settings.is_github_token_configured
    assert not settings.is_langsmith_configured
    assert settings.secret_values() == ()


def test_every_error_code_has_policy_and_serializes_cleanly() -> None:
    for code in ErrorCode:
        assert code in ERROR_POLICIES
        err = PRLensError(code, retry_after_seconds=30)
        detail = err.to_detail(request_id="req-1")
        assert detail.code == code
        assert detail.request_id == "req-1"
        assert detail.retry_after_seconds == 30


def test_secret_redactor_scrubs_keys_and_known_patterns() -> None:
    redactor = build_secret_redactor(["super-secret-value-123"])
    event_dict = {
        "event": "test",
        "api_key": "should-be-hidden",
        "nested": {
            "authorization": "Bearer eyJhbGciOiJIUzI1NiJ9.payload.sig",
            "note": "leaked super-secret-value-123 and ghp_abcdefghijklmnopqrstuvwxyz1234",
            "safe": "hello",
        },
        "msg": "token=lsv2_pt_abcdefghijklmnopqrstuvwxyz1234",
        "github_token_configured": False,
        "count": 42,
    }
    redacted = redactor(None, "info", event_dict)
    assert redacted["api_key"] == REDACTED
    assert redacted["nested"]["authorization"] == REDACTED
    assert "super-secret-value-123" not in redacted["nested"]["note"]
    assert "ghp_" not in redacted["nested"]["note"]
    assert redacted["nested"]["safe"] == "hello"
    assert "lsv2_" not in redacted["msg"]
    assert redacted["github_token_configured"] is False
    assert redacted["count"] == 42


def test_sse_event_discriminated_union_roundtrip() -> None:
    adapter: TypeAdapter[SSEEvent] = TypeAdapter(SSEEvent)

    started = RunStartedEvent(
        event_id="evt-1",
        run_id="run-1",
        payload=RunStartedPayload(
            pr_ref="owner/repo#7",
            is_sample=False,
            prompt_version="v1",
        ),
    )
    decoded_started = adapter.validate_json(started.model_dump_json())
    assert decoded_started.type == "run.started"
    assert decoded_started.payload.pr_ref == "owner/repo#7"

    finding_event = FindingCreatedEvent(
        event_id="evt-2",
        run_id="run-1",
        payload=Finding(
            id="f-1",
            file_path="app/auth.py",
            line_start=12,
            line_end=14,
            severity="critical",
            category="security",
            title="SQL injection via string interpolation",
            explanation="User input is interpolated directly into SQL query execution.",
            suggested_patch="cursor.execute('SELECT * FROM users WHERE id = %s', (user_id,))",
            confidence=0.95,
        ),
    )
    decoded_finding = adapter.validate_json(finding_event.model_dump_json())
    assert decoded_finding.type == "finding.created"
    assert decoded_finding.payload.severity == "critical"
