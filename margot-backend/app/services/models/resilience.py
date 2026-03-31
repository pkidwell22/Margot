"""Coordinator resilience: failure classification, retry, and fallback (Phase 2).

Provides:
- CoordinatorFailure: structured error classification
- classify_coordinator_error(): maps exceptions to failure taxonomy
- ResilienceOutcome: metadata about retry/fallback decisions
- stream_with_resilience(): wraps adapter streaming with retry + fallback
"""

from __future__ import annotations

import asyncio
import logging
import re
import time
from dataclasses import dataclass, field
from typing import Any, AsyncGenerator

from .types import (
    CoordinatorRuntimeConfig,
    NormalizedLLMChunk,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Failure Classification
# ---------------------------------------------------------------------------

# Canonical error types from the Phase 2 taxonomy
ERROR_TYPE_RATE_LIMIT = "rate_limit"
ERROR_TYPE_TIMEOUT = "timeout"
ERROR_TYPE_NETWORK = "network"
ERROR_TYPE_SERVER_ERROR = "server_error"
ERROR_TYPE_AUTH_ERROR = "auth_error"
ERROR_TYPE_BILLING_ERROR = "billing_error"
ERROR_TYPE_EMPTY_RESPONSE = "empty_response"
ERROR_TYPE_CONTENT_FILTER = "content_filter"
ERROR_TYPE_MALFORMED_TOOL_CALL = "malformed_tool_call"
ERROR_TYPE_UNKNOWN = "unknown"


@dataclass
class CoordinatorFailure:
    """Structured classification of a coordinator LLM error."""

    error_type: str
    retryable: bool
    fallback_eligible: bool
    model_attributable: bool
    original_error: Exception
    http_status: int | None = None
    detail: str = ""


# HTTP status → (error_type, retryable, fallback_eligible, model_attributable)
_STATUS_MAP: dict[int, tuple[str, bool, bool, bool]] = {
    429: (ERROR_TYPE_RATE_LIMIT, False, False, False),
    401: (ERROR_TYPE_AUTH_ERROR, False, False, False),
    403: (ERROR_TYPE_AUTH_ERROR, False, False, False),
    402: (ERROR_TYPE_BILLING_ERROR, False, False, False),
    500: (ERROR_TYPE_SERVER_ERROR, True, True, False),
    502: (ERROR_TYPE_SERVER_ERROR, True, True, False),
    503: (ERROR_TYPE_SERVER_ERROR, True, True, False),
}

# String patterns for non-HTTP errors (checked against lowercased error string)
_STRING_PATTERNS: list[tuple[str, str, bool, bool, bool]] = [
    # (pattern, error_type, retryable, fallback_eligible, model_attributable)
    ("rate limit", ERROR_TYPE_RATE_LIMIT, False, False, False),
    ("quota", ERROR_TYPE_RATE_LIMIT, False, False, False),
    ("too many requests", ERROR_TYPE_RATE_LIMIT, False, False, False),
    ("insufficient credits", ERROR_TYPE_BILLING_ERROR, False, False, False),
    ("billing", ERROR_TYPE_BILLING_ERROR, False, False, False),
    ("timeout", ERROR_TYPE_TIMEOUT, True, False, False),
    ("timed out", ERROR_TYPE_TIMEOUT, True, False, False),
    ("deadline", ERROR_TYPE_TIMEOUT, True, False, False),
    ("connection", ERROR_TYPE_NETWORK, True, False, False),
    ("dns", ERROR_TYPE_NETWORK, True, False, False),
    ("unreachable", ERROR_TYPE_NETWORK, True, False, False),
    ("unauthorized", ERROR_TYPE_AUTH_ERROR, False, False, False),
    ("forbidden", ERROR_TYPE_AUTH_ERROR, False, False, False),
    ("content_filter", ERROR_TYPE_CONTENT_FILTER, False, False, True),
    ("content filter", ERROR_TYPE_CONTENT_FILTER, False, False, True),
    ("server error", ERROR_TYPE_SERVER_ERROR, True, True, False),
    ("internal server error", ERROR_TYPE_SERVER_ERROR, True, True, False),
    ("bad gateway", ERROR_TYPE_SERVER_ERROR, True, True, False),
    ("service unavailable", ERROR_TYPE_SERVER_ERROR, True, True, False),
]


def _extract_http_status(error: Exception) -> int | None:
    """Extract HTTP status code from OpenAI/httpx error objects."""
    # openai.APIStatusError has .status_code
    if hasattr(error, "status_code"):
        return getattr(error, "status_code", None)
    # Some errors wrap an httpx response
    if hasattr(error, "response") and hasattr(error.response, "status_code"):
        return error.response.status_code
    # Try to parse from error string (e.g., "Error code: 429")
    match = re.search(r"(?:status|code)[:\s]*(\d{3})", str(error).lower())
    if match:
        return int(match.group(1))
    return None


def classify_coordinator_error(error: Exception) -> CoordinatorFailure:
    """Classify an exception into the coordinator failure taxonomy.

    Checks HTTP status first (most reliable), then falls back to
    string pattern matching for non-HTTP errors.
    """
    http_status = _extract_http_status(error)
    error_str = str(error).lower()
    detail = str(error)[:500]

    # 1. HTTP status-based classification (highest priority)
    if http_status and http_status in _STATUS_MAP:
        error_type, retryable, fallback_eligible, model_attr = _STATUS_MAP[http_status]
        return CoordinatorFailure(
            error_type=error_type,
            retryable=retryable,
            fallback_eligible=fallback_eligible,
            model_attributable=model_attr,
            original_error=error,
            http_status=http_status,
            detail=detail,
        )

    # 2. String pattern matching
    for pattern, error_type, retryable, fallback_eligible, model_attr in _STRING_PATTERNS:
        if pattern in error_str:
            return CoordinatorFailure(
                error_type=error_type,
                retryable=retryable,
                fallback_eligible=fallback_eligible,
                model_attributable=model_attr,
                original_error=error,
                http_status=http_status,
                detail=detail,
            )

    # 3. JSONDecodeError → malformed_tool_call
    if isinstance(error, (ValueError,)) and "json" in error_str:
        return CoordinatorFailure(
            error_type=ERROR_TYPE_MALFORMED_TOOL_CALL,
            retryable=False,
            fallback_eligible=True,
            model_attributable=True,
            original_error=error,
            http_status=http_status,
            detail=detail,
        )

    # 4. Unknown — conservative: not retryable, not fallback-eligible
    return CoordinatorFailure(
        error_type=ERROR_TYPE_UNKNOWN,
        retryable=False,
        fallback_eligible=False,
        model_attributable=False,
        original_error=error,
        http_status=http_status,
        detail=detail,
    )


# ---------------------------------------------------------------------------
# Resilience Outcome
# ---------------------------------------------------------------------------


@dataclass
class ResilienceOutcome:
    """Metadata about retry/fallback decisions for a coordinator call."""

    was_fallback: bool = False
    was_retry: bool = False
    original_model: str | None = None
    fallback_model: str | None = None
    fallback_reason: str | None = None
    retry_count: int = 0
    total_attempts: int = 1
    failures: list[CoordinatorFailure] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Resilient Streaming Wrapper
# ---------------------------------------------------------------------------

_RETRY_DELAY_SECONDS = 0.5
_MAX_RETRIES = 1


async def stream_with_resilience(
    *,
    adapter: Any,
    messages: list[dict],
    runtime_config: CoordinatorRuntimeConfig,
    catalog: Any,
    tools: list[dict] | None = None,
    tool_choice: str | None = None,
    temperature: float | None = None,
    max_tokens: int | None = None,
    response_format: dict[str, Any] | None = None,
) -> tuple[AsyncGenerator[NormalizedLLMChunk, None], ResilienceOutcome]:
    """Wrap adapter.stream_with_tools() with retry and fallback.

    Returns the resilient stream and an outcome object with metadata.

    Policy:
    - Retry at most 1x on transient errors (timeout, network, server_error)
    - Fallback to catalog default on model-attributable failures or
      server_error after retry exhausted
    - No fallback for content_filter, auth, billing, rate_limit
    - No fallback if primary IS the default (self-fallback guard)
    - No fallback if allow_fallbacks=False on runtime_config
    - Window: before first chunk yielded to caller
    """
    outcome = ResilienceOutcome(
        original_model=runtime_config.effective_chat_model,
    )

    profile = runtime_config.selected_profile

    async def _attempt_stream(
        attempt_profile, attempt_config
    ) -> AsyncGenerator[NormalizedLLMChunk, None]:
        """Attempt to establish a stream, pulling until the first real chunk.

        A "real" chunk has content_delta, tool_call_deltas, or a finish_reason.
        Empty no-op chunks (heartbeats, keep-alives) are buffered but do NOT
        commit the stream — an error during the no-op phase still allows
        retry/fallback.
        """
        stream = adapter.stream_with_tools(
            messages=messages,
            profile=attempt_profile,
            runtime_config=attempt_config,
            tools=tools,
            tool_choice=tool_choice,
            temperature=temperature,
            max_tokens=max_tokens,
            response_format=response_format,
        )
        # Pull chunks until we see a real one (content, tool calls, or finish)
        buffered: list[NormalizedLLMChunk] = []
        t_buffer_start = time.time()
        async for chunk in stream:
            buffered.append(chunk)
            if _is_real_chunk(chunk):
                # Log buffer time only when empty chunks preceded the real one
                buffered_empty = len(buffered) - 1
                if buffered_empty > 0:
                    buffer_ms = (time.time() - t_buffer_start) * 1000
                    logger.info(f"[PERF] resilience_buffer_ms: {buffer_ms:.1f}ms buffered_empty={buffered_empty}")
                # Stream established with real data — yield buffered + rest
                return _chain_buffered(buffered, stream)
        # Stream exhausted without any real chunk — still yield what we got
        # (the caller's ReAct loop handles empty_response detection)
        return _drain_buffered(buffered)

    # --- Attempt 1: Primary model ---
    try:
        gen = await _attempt_stream(profile, runtime_config)
        outcome.total_attempts = 1
        return gen, outcome
    except Exception as primary_error:
        failure = classify_coordinator_error(primary_error)
        outcome.failures.append(failure)
        logger.warning(
            f"[RESILIENCE] Primary attempt failed: {failure.error_type} "
            f"(retryable={failure.retryable}, fallback_eligible={failure.fallback_eligible})"
        )

    # --- Attempt 2: Retry on same model (if retryable) ---
    if failure.retryable:
        await asyncio.sleep(_RETRY_DELAY_SECONDS)
        outcome.retry_count = 1
        outcome.was_retry = True
        outcome.total_attempts = 2
        try:
            gen = await _attempt_stream(profile, runtime_config)
            return gen, outcome
        except Exception as retry_error:
            retry_failure = classify_coordinator_error(retry_error)
            outcome.failures.append(retry_failure)
            logger.warning(
                f"[RESILIENCE] Retry failed: {retry_failure.error_type}"
            )
            # server_error after retry → now fallback-eligible
            if retry_failure.error_type == "server_error":
                failure = retry_failure  # use latest for fallback decision
                failure = CoordinatorFailure(
                    error_type=retry_failure.error_type,
                    retryable=False,
                    fallback_eligible=True,
                    model_attributable=retry_failure.model_attributable,
                    original_error=retry_failure.original_error,
                    http_status=retry_failure.http_status,
                    detail=retry_failure.detail,
                )
    else:
        outcome.total_attempts = 1

    # --- Attempt 3: Fallback to catalog default ---
    can_fallback = (
        failure.fallback_eligible
        and runtime_config.allow_fallbacks
        and runtime_config.fallback_mode != "off"
        and runtime_config.fallback_target_model is not None
        and runtime_config.fallback_target_model != runtime_config.effective_chat_model
    )

    if can_fallback:
        fallback_model_id = runtime_config.fallback_target_model
        try:
            fallback_profile = catalog.resolve(fallback_model_id)
        except KeyError:
            logger.error(
                f"[RESILIENCE] Fallback model '{fallback_model_id}' not in catalog"
            )
            raise outcome.failures[0].original_error

        # Build a fallback runtime config
        fallback_config = CoordinatorRuntimeConfig(
            requested_model=fallback_model_id,
            selected_profile=fallback_profile,
            effective_chat_model=fallback_model_id,
            effective_memory_extraction_model=runtime_config.effective_memory_extraction_model,
            reasoning_enabled=runtime_config.reasoning_enabled and fallback_profile.supports_reasoning_toggle,
            reasoning_level=runtime_config.reasoning_level if fallback_profile.supports_reasoning_levels else "default",
            allow_fallbacks=False,  # No recursive fallback
            fallback_mode="off",
        )

        outcome.total_attempts += 1
        outcome.was_fallback = True
        outcome.fallback_model = fallback_model_id
        outcome.fallback_reason = failure.error_type

        logger.warning(
            f"[FALLBACK] Switching from {runtime_config.effective_chat_model} "
            f"→ {fallback_model_id} (reason: {failure.error_type})"
        )

        try:
            gen = await _attempt_stream(fallback_profile, fallback_config)
            return gen, outcome
        except Exception as fallback_error:
            fallback_failure = classify_coordinator_error(fallback_error)
            outcome.failures.append(fallback_failure)
            logger.error(
                f"[RESILIENCE] Fallback also failed: {fallback_failure.error_type}"
            )
            # Raise the original error — not the fallback error
            raise outcome.failures[0].original_error

    # No fallback possible — raise original error
    raise outcome.failures[0].original_error


def _is_real_chunk(chunk: NormalizedLLMChunk) -> bool:
    """A chunk is 'real' if it carries content, tool call deltas, or a finish_reason."""
    if chunk.content_delta:
        return True
    if chunk.tool_call_deltas:
        return True
    if chunk.finish_reason:
        return True
    return False


async def _chain_buffered(
    buffered: list[NormalizedLLMChunk],
    rest: AsyncGenerator[NormalizedLLMChunk, None],
) -> AsyncGenerator[NormalizedLLMChunk, None]:
    """Yield all buffered chunks, then the rest of the stream."""
    for chunk in buffered:
        yield chunk
    async for chunk in rest:
        yield chunk


async def _drain_buffered(
    buffered: list[NormalizedLLMChunk],
) -> AsyncGenerator[NormalizedLLMChunk, None]:
    """Yield only the buffered chunks (stream exhausted)."""
    for chunk in buffered:
        yield chunk
