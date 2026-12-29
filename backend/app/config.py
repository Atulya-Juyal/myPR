"""Application configuration validated via Pydantic Settings."""

from __future__ import annotations

from functools import lru_cache
import json
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

AppEnv = Literal["development", "staging", "production", "test"]
LogFormat = Literal["console", "json"]
LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables and optional `.env` file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "PR-Lens"
    app_env: AppEnv = "development"
    app_version: str = "0.1.0"
    log_level: LogLevel = "INFO"
    log_format: LogFormat = "console"
    allowed_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://127.0.0.1:3000"]
    )
    allowed_origin_regex: str | None = None

    # LLM (Gemini 3.5 Flash-Lite default — official replacement for retired gemini-2.5-flash)
    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-3.5-flash-lite"

    # GitHub API (optional; raises rate limit from 60 to 5,000 req/hr)
    github_token: SecretStr | None = None
    github_api_base_url: str = "https://api.github.com"

    # LangSmith tracing (optional; gracefully disabled when unset)
    langsmith_tracing: bool = False
    langsmith_api_key: SecretStr | None = None
    langsmith_project: str = "pr-lens"
    langsmith_endpoint: str = "https://api.smith.langchain.com"
    expose_trace_url: bool = False

    # Sandbox guardrails & limits
    enable_cache: bool = True
    cache_max_items: int = Field(default=128, ge=1, le=2048)
    cache_ttl_seconds: int = Field(default=1800, ge=60, le=86400)
    rate_limit_rpm: int = Field(default=10, ge=1, le=600)
    trusted_proxy_hops: int = Field(default=0, ge=0, le=5)
    sse_heartbeat_seconds: float = Field(default=15.0, ge=0.05, le=60.0)
    max_files_per_pr: int = Field(default=20, ge=1, le=100)
    max_diff_bytes: int = Field(default=250_000, ge=10_000, le=2_000_000)
    max_lines_per_file: int = Field(default=1200, ge=50, le=10_000)
    max_llm_concurrency: int = Field(default=4, ge=1, le=16)
    review_timeout_seconds: int = Field(default=120, ge=10, le=600)
    prompt_version: str = "v1"

    # Optional self-ping keep-alive (disabled by default for local dev & tests)
    keep_alive_enabled: bool = False
    keep_alive_url: str | None = None
    keep_alive_interval_seconds: float = Field(default=600.0, ge=30.0, le=3600.0)

    @field_validator("log_level", mode="before")
    @classmethod
    def _normalize_log_level(cls, value: object) -> object:
        if isinstance(value, str):
            return value.upper()
        return value

    @field_validator("allowed_origins", mode="before")
    @classmethod
    def _parse_allowed_origins(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return []
            if stripped.startswith("["):
                parsed: object = json.loads(stripped)
                if isinstance(parsed, list):
                    return [str(origin).strip() for origin in parsed if str(origin).strip()]
                raise ValueError("ALLOWED_ORIGINS JSON must be a list of origin strings.")
            return [origin.strip() for origin in stripped.split(",") if origin.strip()]
        return value

    @field_validator("gemini_api_key", "github_token", "langsmith_api_key", mode="before")
    @classmethod
    def _empty_secret_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @property
    def is_gemini_configured(self) -> bool:
        return self.gemini_api_key is not None and bool(self.gemini_api_key.get_secret_value())

    @property
    def is_github_token_configured(self) -> bool:
        return self.github_token is not None and bool(self.github_token.get_secret_value())

    @property
    def is_langsmith_configured(self) -> bool:
        return (
            self.langsmith_tracing
            and self.langsmith_api_key is not None
            and bool(self.langsmith_api_key.get_secret_value())
        )

    def secret_values(self) -> tuple[str, ...]:
        """Return non-empty secret strings for log redaction."""
        values: list[str] = []
        for secret in (self.gemini_api_key, self.github_token, self.langsmith_api_key):
            if secret is not None:
                raw = secret.get_secret_value()
                if raw:
                    values.append(raw)
        return tuple(values)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached runtime settings singleton."""
    return Settings()
