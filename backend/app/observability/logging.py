"""Structured logging with contextvars propagation and secret redaction."""

from __future__ import annotations

import logging
import re
import sys
from collections.abc import MutableMapping, Sequence
from typing import Any

import structlog
from structlog.typing import EventDict, WrappedLogger

from app.config import LogFormat, LogLevel

REDACTED = "[REDACTED]"

_SENSITIVE_KEY_SUBSTRINGS = (
    "api_key",
    "apikey",
    "authorization",
    "token",
    "secret",
    "password",
    "cookie",
    "set-cookie",
)

_TOKEN_VALUE_PATTERNS = (
    re.compile(r"(?i)\bbearer\s+[A-Za-z0-9\-._~+/]+=*"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bAIza[0-9A-Za-z\-_]{20,}\b"),
    re.compile(r"\blsv2_[A-Za-z0-9_]{20,}\b"),
)


def _is_sensitive_key(key: str, value: Any = None) -> bool:
    if isinstance(value, bool):
        return False
    lowered = key.lower()
    return any(substr in lowered for substr in _SENSITIVE_KEY_SUBSTRINGS)


def _scrub_string(value: str, exact_secrets: tuple[str, ...]) -> str:
    result = value
    for secret in exact_secrets:
        if secret and secret in result:
            result = result.replace(secret, REDACTED)
    for pattern in _TOKEN_VALUE_PATTERNS:
        result = pattern.sub(REDACTED, result)
    return result


def _scrub_value(value: Any, exact_secrets: tuple[str, ...]) -> Any:
    if isinstance(value, str):
        return _scrub_string(value, exact_secrets)
    if isinstance(value, dict):
        return {
            k: REDACTED
            if isinstance(k, str) and _is_sensitive_key(k, v)
            else _scrub_value(v, exact_secrets)
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [_scrub_value(item, exact_secrets) for item in value]
    if isinstance(value, tuple):
        return tuple(_scrub_value(item, exact_secrets) for item in value)
    return value


def build_secret_redactor(exact_secrets: Sequence[str] = ()) -> Any:
    """Create a structlog processor that redacts sensitive keys and known secret tokens."""
    secrets_tuple = tuple(s for s in exact_secrets if s)

    def redact_secrets(
        _logger: WrappedLogger,
        _method_name: str,
        event_dict: EventDict,
    ) -> MutableMapping[str, Any]:
        for key in list(event_dict.keys()):
            if _is_sensitive_key(key, event_dict[key]):
                event_dict[key] = REDACTED
            else:
                event_dict[key] = _scrub_value(event_dict[key], secrets_tuple)
        return event_dict

    return redact_secrets


def configure_logging(
    *,
    log_level: LogLevel = "INFO",
    log_format: LogFormat = "console",
    secrets_to_redact: Sequence[str] = (),
) -> None:
    """Configure stdlib logging and structlog processors for the backend process."""
    shared_processors: list[structlog.typing.Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        build_secret_redactor(secrets_to_redact),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
    ]

    renderer: structlog.typing.Processor = (
        structlog.processors.JSONRenderer()
        if log_format == "json"
        else structlog.dev.ConsoleRenderer(colors=sys.stdout.isatty())
    )

    formatter = structlog.stdlib.ProcessorFormatter(
        foreign_pre_chain=shared_processors,
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            renderer,
        ],
    )

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)

    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.addHandler(handler)
    root_logger.setLevel(getattr(logging, log_level))

    for noisy_logger in ("uvicorn.access", "httpx", "httpcore"):
        logging.getLogger(noisy_logger).setLevel(logging.WARNING)

    structlog.configure(
        processors=[
            *shared_processors,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )


def get_logger(name: str) -> structlog.stdlib.BoundLogger:
    """Return a bound structlog logger."""
    logger: structlog.stdlib.BoundLogger = structlog.get_logger(name)
    return logger
