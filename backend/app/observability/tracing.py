"""LangSmith tracing configuration, metadata builders, and gated trace URL helper."""

from __future__ import annotations

import os
from typing import Any
from urllib.parse import urlsplit

from app.config import Settings

_LANGSMITH_TRACE_APP_URL = "https://smith.langchain.com"


def configure_langsmith_env(settings: Settings) -> None:
    """Export standard LangSmith env vars only when tracing is explicitly configured."""
    if not settings.is_langsmith_configured or settings.langsmith_api_key is None:
        os.environ.setdefault("LANGSMITH_TRACING", "false")
        return

    os.environ["LANGSMITH_TRACING"] = "true"
    os.environ["LANGSMITH_API_KEY"] = settings.langsmith_api_key.get_secret_value()
    os.environ["LANGSMITH_PROJECT"] = settings.langsmith_project
    os.environ["LANGSMITH_ENDPOINT"] = settings.langsmith_endpoint


def build_run_config(
    settings: Settings,
    *,
    run_id: str,
    pr_ref: str,
    is_sample: bool,
    head_sha: str | None = None,
) -> dict[str, Any]:
    """Build LangGraph/LangSmith runnable config with non-PII tags and metadata."""
    source_tag = "source:sample" if is_sample else "source:github"
    tags = [
        "pr-lens",
        f"env:{settings.app_env}",
        source_tag,
        f"prompt:{settings.prompt_version}",
    ]
    metadata: dict[str, Any] = {
        "run_id": run_id,
        "pr_ref": pr_ref,
        "is_sample": is_sample,
        "prompt_version": settings.prompt_version,
        "model": settings.gemini_model,
    }
    if head_sha:
        metadata["head_sha"] = head_sha

    return {
        "run_id": run_id,
        "run_name": "pr_lens.review",
        "tags": tags,
        "metadata": metadata,
    }


def build_trace_url(run_id: str, settings: Settings) -> str | None:
    """Return a LangSmith trace link only when tracing and UI exposure are both enabled."""
    if not (settings.is_langsmith_configured and settings.expose_trace_url):
        return None
    endpoint_host = (urlsplit(settings.langsmith_endpoint).hostname or "").lower()
    if endpoint_host.endswith("eu.api.smith.langchain.com"):
        base = "https://eu.smith.langchain.com"
    else:
        base = _LANGSMITH_TRACE_APP_URL
    return f"{base}/o/default/projects/p/{settings.langsmith_project}/r/{run_id}"
