"""Mini ReAct loop simulator for certification (AGNOSTIC-401).

Mirrors the tool-call buffer assembly pattern from chat.py lines 960-977.
Drives the real adapter with mock tool definitions and deterministic results.
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any

from app.services.models.types import (
    CoordinatorRuntimeConfig,
    ModelProfile,
    NormalizedLLMChunk,
)

from .fixtures.tool_results import get_error_result, get_mock_result
from .types import CertTestCase, SimulationResult, TurnResult

logger = logging.getLogger(__name__)


async def simulate(
    test_case: CertTestCase,
    adapter: Any,
    profile: ModelProfile,
    runtime_config: CoordinatorRuntimeConfig,
) -> SimulationResult:
    """Run a multi-turn ReAct simulation against the adapter.

    Args:
        test_case: The certification test case to run.
        adapter: An OpenRouterChatAdapter (or compatible mock).
        profile: The model profile to use.
        runtime_config: The runtime config for the adapter.

    Returns:
        SimulationResult with all turn data, chunks, and timing.
    """
    messages: list[dict] = [
        {"role": "system", "content": test_case.system_prompt},
    ]
    messages.extend(test_case.user_messages)

    all_turns: list[TurnResult] = []
    all_chunks: list[NormalizedLLMChunk] = []
    all_overhead_ns: list[int] = []
    total_prompt_tokens = 0
    total_completion_tokens = 0
    final_content = ""
    final_finish_reason = None

    for iteration in range(test_case.max_turns):
        # Determine tool_choice: fixture's value on first turn, "auto" on subsequent
        effective_tool_choice = test_case.tool_choice if iteration == 0 else "auto"

        turn = TurnResult(iteration=iteration)
        content_buffer = ""
        tool_call_buffer: dict[int, dict] = {}
        finish_reason = None

        # Stream from adapter
        async for chunk in adapter.stream_with_tools(
            messages=messages,
            profile=profile,
            runtime_config=runtime_config,
            tools=test_case.tools,
            tool_choice=effective_tool_choice if test_case.tools else None,
            temperature=0.0,
            max_tokens=4096,
            response_format=test_case.response_format,
        ):
            # Measure only chunk-processing overhead (not network wait)
            t0 = time.perf_counter_ns()

            all_chunks.append(chunk)
            turn.chunk_count += 1

            # Capture finish reason
            if chunk.finish_reason:
                finish_reason = chunk.finish_reason

            # Capture usage
            if chunk.usage:
                total_prompt_tokens += chunk.usage.get("prompt_tokens", 0)
                total_completion_tokens += chunk.usage.get("completion_tokens", 0)

            # Accumulate tool call deltas — mirrors chat.py:960-977
            if chunk.tool_call_deltas:
                for tc_delta in chunk.tool_call_deltas:
                    index = tc_delta["index"]
                    if index not in tool_call_buffer:
                        tool_call_buffer[index] = {
                            "id": "",
                            "function": {"name": "", "arguments": ""},
                        }

                    if tc_delta.get("id"):
                        tool_call_buffer[index]["id"] = tc_delta["id"]
                    func = tc_delta.get("function")
                    if func:
                        if func.get("name"):
                            tool_call_buffer[index]["function"]["name"] = func["name"]
                        if func.get("arguments"):
                            tool_call_buffer[index]["function"]["arguments"] += func["arguments"]

            # Accumulate content
            elif chunk.content_delta:
                content_buffer += chunk.content_delta

            t1 = time.perf_counter_ns()
            overhead = t1 - t0
            turn.adapter_overhead_ns.append(overhead)
            all_overhead_ns.append(overhead)

        turn.content = content_buffer
        turn.finish_reason = finish_reason

        # Process tool calls if any
        if finish_reason == "tool_calls" and tool_call_buffer:
            assembled_tool_calls = list(tool_call_buffer.values())
            turn.tool_calls = assembled_tool_calls

            # Build assistant message with tool calls
            assistant_msg: dict[str, Any] = {"role": "assistant", "content": content_buffer or None}
            tool_calls_for_msg = []
            for tc in assembled_tool_calls:
                tool_calls_for_msg.append({
                    "id": tc["id"],
                    "type": "function",
                    "function": {
                        "name": tc["function"]["name"],
                        "arguments": tc["function"]["arguments"],
                    },
                })
            assistant_msg["tool_calls"] = tool_calls_for_msg
            messages.append(assistant_msg)

            # Execute mock tools and append results
            for tc in assembled_tool_calls:
                tool_name = tc["function"]["name"]
                raw_args = tc["function"]["arguments"]

                # Validate JSON arguments
                try:
                    parsed_args = json.loads(raw_args) if raw_args else {}
                    result = get_mock_result(tool_name, parsed_args)
                except json.JSONDecodeError:
                    # Malformed arguments — return error for recovery test
                    result = get_error_result()

                tool_result = {
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "content": json.dumps(result),
                }
                messages.append(tool_result)
                turn.tool_results.append(tool_result)

        else:
            # No tool calls — this is the final content turn
            if content_buffer:
                final_content = content_buffer
            final_finish_reason = finish_reason

            # Append assistant message
            if content_buffer:
                messages.append({"role": "assistant", "content": content_buffer})

            all_turns.append(turn)
            break

        all_turns.append(turn)

        # If we've exhausted max turns, capture whatever we have
        if iteration == test_case.max_turns - 1:
            final_content = content_buffer
            final_finish_reason = finish_reason

    # Count total tool calls across all turns
    total_tool_calls = sum(len(t.tool_calls) for t in all_turns)

    return SimulationResult(
        turns=all_turns,
        final_content=final_content,
        total_tool_calls=total_tool_calls,
        total_prompt_tokens=total_prompt_tokens,
        total_completion_tokens=total_completion_tokens,
        finish_reason=final_finish_reason,
        adapter_overhead_ns=all_overhead_ns,
        raw_chunks=all_chunks,
    )
