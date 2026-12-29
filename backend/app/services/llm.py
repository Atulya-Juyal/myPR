"""LLM client abstraction and Gemini implementation with structured outputs."""

from __future__ import annotations

from typing import Any, Protocol, TypeVar

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from pydantic import BaseModel

from app.config import Settings
from app.graph.prompts import (
    FILE_REVIEW_SYSTEM_PROMPT,
    SUMMARY_SYSTEM_PROMPT,
    build_file_review_user_prompt,
    build_summary_user_prompt,
)
from app.observability.errors import ErrorCode, PRLensError
from app.schemas.diff import ParsedFile, SkippedFile
from app.schemas.review import (
    FileReviewOutput,
    Finding,
    PRMetadata,
    PRSummaryOutput,
    TokenUsage,
)

SchemaT = TypeVar("SchemaT", bound=BaseModel)


class ReviewerLLM(Protocol):
    """Protocol decoupling LangGraph nodes from concrete model SDKs."""

    async def review_file(
        self,
        metadata: PRMetadata,
        parsed_file: ParsedFile,
        *,
        surrounding_context: str | None = None,
    ) -> tuple[FileReviewOutput, TokenUsage]: ...

    async def summarize_pr(
        self,
        metadata: PRMetadata,
        findings: list[Finding],
        skipped_files: list[SkippedFile],
        *,
        partial_failures: list[str],
        truncated: bool,
        truncation_reason: str | None,
    ) -> tuple[PRSummaryOutput, TokenUsage]: ...


def extract_token_usage(raw_message: Any) -> TokenUsage:
    """Safely extract token usage from a LangChain AIMessage response."""
    usage = getattr(raw_message, "usage_metadata", None)
    if not isinstance(usage, dict):
        return TokenUsage()
    input_tokens = int(usage.get("input_tokens") or 0)
    output_tokens = int(usage.get("output_tokens") or 0)
    total_tokens = int(usage.get("total_tokens") or (input_tokens + output_tokens))
    return TokenUsage(
        input_tokens=max(0, input_tokens),
        output_tokens=max(0, output_tokens),
        total_tokens=max(0, total_tokens),
    )


def sum_token_usage(usages: list[TokenUsage]) -> TokenUsage:
    """Aggregate token usage records across parallel file analyses."""
    input_total = sum(u.input_tokens for u in usages)
    output_total = sum(u.output_tokens for u in usages)
    total = sum(u.total_tokens for u in usages)
    return TokenUsage(
        input_tokens=input_total,
        output_tokens=output_total,
        total_tokens=total,
    )


def classify_llm_error(exc: Exception) -> PRLensError:
    """Map provider/SDK exceptions into canonical PRLensError codes."""
    if isinstance(exc, PRLensError):
        return exc

    name_lower = type(exc).__name__.lower()
    msg_lower = str(exc).lower()

    if any(tok in name_lower or tok in msg_lower for tok in ("quota", "resourceexhausted", "429")):
        return PRLensError(ErrorCode.LLM_QUOTA_EXCEEDED)

    if any(tok in name_lower or tok in msg_lower for tok in ("timeout", "deadlineexceeded")):
        return PRLensError(ErrorCode.LLM_TIMEOUT)

    if any(tok in name_lower or tok in msg_lower for tok in ("validation", "json", "parse")):
        return PRLensError(ErrorCode.LLM_OUTPUT_INVALID)

    return PRLensError(
        ErrorCode.INTERNAL_ERROR,
        "The AI review provider returned an unexpected error.",
    )


class GeminiReviewerLLM:
    """Gemini reviewer backed by `langchain-google-genai` structured output."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str = "gemini-3.5-flash-lite",
        prompt_version: str = "v1",
        temperature: float | None = None,
        request_timeout_seconds: float = 45.0,
        max_retries: int = 2,
    ) -> None:
        self._prompt_version = prompt_version
        init_kwargs: dict[str, Any] = {
            "model": model,
            "google_api_key": api_key,
            "timeout": request_timeout_seconds,
            "max_retries": max_retries,
        }
        if temperature is not None:
            init_kwargs["temperature"] = temperature
        self._chat = ChatGoogleGenerativeAI(**init_kwargs)
        self._file_runnable = self._chat.with_structured_output(
            FileReviewOutput,
            include_raw=True,
        )
        self._summary_runnable = self._chat.with_structured_output(
            PRSummaryOutput,
            include_raw=True,
        )

    async def _invoke_structured(
        self,
        runnable: Any,
        schema: type[SchemaT],
        system_prompt: str,
        user_prompt: str,
    ) -> tuple[SchemaT, TokenUsage]:
        messages = [SystemMessage(content=system_prompt), HumanMessage(content=user_prompt)]
        try:
            result = await runnable.ainvoke(messages)
        except Exception as exc:
            raise classify_llm_error(exc) from exc

        if not isinstance(result, dict):
            raise PRLensError(ErrorCode.LLM_OUTPUT_INVALID)

        parsing_error = result.get("parsing_error")
        parsed = result.get("parsed")
        usage = extract_token_usage(result.get("raw"))

        if parsing_error is not None or not isinstance(parsed, schema):
            raise PRLensError(ErrorCode.LLM_OUTPUT_INVALID)

        return parsed, usage

    async def review_file(
        self,
        metadata: PRMetadata,
        parsed_file: ParsedFile,
        *,
        surrounding_context: str | None = None,
    ) -> tuple[FileReviewOutput, TokenUsage]:
        user_prompt = build_file_review_user_prompt(
            metadata,
            parsed_file,
            surrounding_context=surrounding_context,
            prompt_version=self._prompt_version,
        )
        return await self._invoke_structured(
            self._file_runnable,
            FileReviewOutput,
            FILE_REVIEW_SYSTEM_PROMPT,
            user_prompt,
        )

    async def summarize_pr(
        self,
        metadata: PRMetadata,
        findings: list[Finding],
        skipped_files: list[SkippedFile],
        *,
        partial_failures: list[str],
        truncated: bool,
        truncation_reason: str | None,
    ) -> tuple[PRSummaryOutput, TokenUsage]:
        user_prompt = build_summary_user_prompt(
            metadata,
            findings,
            skipped_files,
            partial_failures=partial_failures,
            truncated=truncated,
            truncation_reason=truncation_reason,
        )
        return await self._invoke_structured(
            self._summary_runnable,
            PRSummaryOutput,
            SUMMARY_SYSTEM_PROMPT,
            user_prompt,
        )


def build_reviewer_llm(settings: Settings) -> GeminiReviewerLLM:
    """Instantiate the configured Gemini ReviewerLLM, failing clearly if key is absent."""
    if not settings.is_gemini_configured or settings.gemini_api_key is None:
        raise PRLensError(
            ErrorCode.INTERNAL_ERROR,
            "GEMINI_API_KEY is not configured on this server.",
        )
    return GeminiReviewerLLM(
        api_key=settings.gemini_api_key.get_secret_value(),
        model=settings.gemini_model,
        prompt_version=settings.prompt_version,
    )
