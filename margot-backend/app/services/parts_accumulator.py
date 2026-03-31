"""
Ordered rendering-timeline accumulator for metadata.parts persistence.

Runs alongside the existing trace recorder during streaming chat.
Produces an ordered list of AssistantPart-compatible dicts that
preserve the true interleaving of text, reasoning, and tool execution.

metadata.parts is the canonical rendering contract.
metadata.trace remains the canonical execution/debugging contract.
These serve different purposes and are generated from the same event stream.

Ticket: CONV-001
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional


class PartsAccumulator:
    """Builds an ordered list of rendering-ready parts during streaming.

    Usage::

        acc = PartsAccumulator()
        # For each trace event emitted during streaming:
        acc.ingest_trace_event("step_start", {"step": 1})
        acc.ingest_trace_event("reasoning", {"step": 1, "text": "...", "is_partial": False})
        acc.ingest_trace_event("tool_start", {"step": 1, "call_id": "tc1", ...})
        # For each text content chunk:
        acc.ingest_text("Hello ")
        acc.ingest_text("world.")
        # When streaming ends:
        parts = acc.finalize()
    """

    def __init__(self) -> None:
        self.parts: List[Dict[str, Any]] = []
        self._active_tools: Dict[str, int] = {}  # callId -> index in self.parts
        self._pending_text: str = ""
        self._pending_coordinator_reasoning: str = ""
        self._pending_provider_text: str = ""
        self._provider_has_opaque: bool = False
        self._current_step: int = 0

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def ingest_text(self, chunk: str) -> None:
        """Accumulate streaming text content.

        Text arriving after reasoning flushes pending reasoning first,
        preserving the boundary between reasoning and text phases.
        """
        self._flush_reasoning()
        self._pending_text += chunk

    def ingest_trace_event(self, event_name: str, data: Dict[str, Any]) -> None:
        """Process a trace event into the parts timeline.

        Mirrors the events fed to ``record_trace_event()`` in trace.py.
        Only events that produce visible rendering output are converted
        to parts; bookkeeping events (step_start, step_complete, fallback)
        act as flush boundaries.
        """
        if event_name == "step_start":
            self._flush_all_pending()
            self._current_step = data.get("step", self._current_step + 1)

        elif event_name == "reasoning":
            self._flush_text()
            text = data.get("text", "")
            if text.strip():
                if self._pending_coordinator_reasoning:
                    self._pending_coordinator_reasoning += "\n" + text
                else:
                    self._pending_coordinator_reasoning = text

        elif event_name == "provider_reasoning":
            self._flush_text()
            self._ingest_provider_reasoning(data)

        elif event_name == "tool_start":
            self._flush_reasoning()
            self._flush_text()
            call_id = data.get("call_id", "")
            idx = len(self.parts)
            self.parts.append(
                {
                    "type": "tool",
                    "callId": call_id,
                    "toolName": data.get("tool_name", ""),
                    "displayName": data.get("display_name", ""),
                    "category": data.get("category", "tool"),
                    "status": "running",
                    "inputSummary": data.get("input_summary", ""),
                    "step": self._current_step,
                }
            )
            if call_id:
                self._active_tools[call_id] = idx

        elif event_name == "tool_progress":
            call_id = data.get("call_id", "")
            if call_id in self._active_tools:
                idx = self._active_tools[call_id]
                progress = data.get("progress_text")
                if progress:
                    self.parts[idx]["outputSummary"] = progress

        elif event_name == "tool_complete":
            call_id = data.get("call_id", "")
            if call_id in self._active_tools:
                idx = self._active_tools.pop(call_id)
                tool = self.parts[idx]
                tool["status"] = "success"
                if data.get("output_summary") is not None:
                    tool["outputSummary"] = data["output_summary"]
                if data.get("output_type") is not None:
                    tool["outputType"] = data["output_type"]
                if data.get("duration_ms") is not None:
                    tool["durationMs"] = data["duration_ms"]

        elif event_name == "tool_error":
            call_id = data.get("call_id", "")
            if call_id in self._active_tools:
                idx = self._active_tools.pop(call_id)
                tool = self.parts[idx]
                tool["status"] = "error"
                if data.get("error"):
                    tool["error"] = data["error"]
                if data.get("error_type"):
                    tool["errorType"] = data["error_type"]
                if data.get("duration_ms") is not None:
                    tool["durationMs"] = data["duration_ms"]

        elif event_name == "step_complete":
            self._flush_reasoning()
            self._flush_text()

        # fallback events do not produce rendering parts

    def finalize(self) -> List[Dict[str, Any]]:
        """Flush all pending buffers and return the parts array.

        Any tools still in ``running`` status are marked as ``error``
        (stream ended before completion).
        """
        self._flush_all_pending()
        for _call_id, idx in list(self._active_tools.items()):
            if self.parts[idx].get("status") == "running":
                self.parts[idx]["status"] = "error"
        self._active_tools.clear()
        return self.parts

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _ingest_provider_reasoning(self, data: Dict[str, Any]) -> None:
        """Accumulate provider reasoning across multiple chunk events.

        Flushes any pending coordinator reasoning first to preserve the
        natural event ordering: coordinator intro → provider reasoning.
        """
        self._flush_coordinator_reasoning()

        if data.get("text"):
            self._pending_provider_text = _append_inline(
                self._pending_provider_text, data["text"]
            )

        if data.get("details"):
            for detail in data["details"]:
                if not isinstance(detail, dict):
                    continue
                dtype = detail.get("type", "")
                if dtype == "reasoning.text" and detail.get("text"):
                    self._pending_provider_text = _append_inline(
                        self._pending_provider_text, detail["text"]
                    )
                elif dtype == "reasoning.summary" and detail.get("summary"):
                    self._pending_provider_text = _append_block(
                        self._pending_provider_text, detail["summary"]
                    )

        if data.get("has_opaque"):
            self._provider_has_opaque = True

        if not data.get("is_partial", True):
            # Finalization signal — flush accumulated provider reasoning
            self._flush_provider_reasoning()

    def _flush_all_pending(self) -> None:
        self._flush_reasoning()
        self._flush_text()

    def _flush_text(self) -> None:
        # Preserve text as-is (no .strip()) to avoid changing visible
        # content semantics.  Only skip chunks that are entirely whitespace.
        if self._pending_text and not self._pending_text.isspace():
            self.parts.append({"type": "text", "content": self._pending_text})
        self._pending_text = ""

    def _flush_reasoning(self) -> None:
        self._flush_coordinator_reasoning()
        self._flush_provider_reasoning()

    def _flush_coordinator_reasoning(self) -> None:
        text = self._pending_coordinator_reasoning.strip()
        if text:
            self.parts.append(
                {
                    "type": "reasoning",
                    "text": text,
                    "source": "coordinator",
                    "step": self._current_step,
                }
            )
        self._pending_coordinator_reasoning = ""

    def _flush_provider_reasoning(self) -> None:
        text = self._pending_provider_text.strip()
        has_opaque = self._provider_has_opaque

        if text and is_meaningful_reasoning(text):
            part: Dict[str, Any] = {
                "type": "reasoning",
                "text": text,
                "source": "provider",
                "step": self._current_step,
            }
            if has_opaque:
                part["hasOpaque"] = True
            self.parts.append(part)
        elif has_opaque:
            # Provider had opaque/encrypted reasoning but no readable text
            self.parts.append(
                {
                    "type": "reasoning",
                    "text": "",
                    "source": "provider",
                    "step": self._current_step,
                    "hasOpaque": True,
                }
            )

        self._pending_provider_text = ""
        self._provider_has_opaque = False


# ------------------------------------------------------------------
# Module-level helpers
# ------------------------------------------------------------------


def _append_inline(existing: str, incoming: str) -> str:
    """Append text inline (space-separated if needed)."""
    incoming = incoming or ""
    if not existing:
        return incoming.strip()
    if not incoming.strip():
        return existing
    needs_space = existing and not existing[-1].isspace() and not incoming[0].isspace()
    return f"{existing}{' ' if needs_space else ''}{incoming}"


def _append_block(existing: str, incoming: str) -> str:
    """Append text as a new block (newline-separated)."""
    incoming = (incoming or "").strip()
    if not existing:
        return incoming
    if not incoming:
        return existing
    return f"{existing}\n{incoming}"


def is_meaningful_reasoning(text: str) -> bool:
    """Check if provider reasoning text is substantial enough to render.

    Uses a threshold between the web's "locked" and "unlocked" modes:
    include text with at least 5 words or at least 30 characters.
    This filters out noise (single tokens, repeated fragments) while
    keeping any substantive reasoning content.

    The threshold is deliberately inclusive — it's better to persist
    slightly more than to lose meaningful content at write time.
    """
    if not text:
        return False
    stripped = text.strip()
    if not stripped:
        return False
    words = stripped.split()
    return len(words) >= 5 or len(stripped) >= 30
