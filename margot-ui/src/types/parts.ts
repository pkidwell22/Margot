/**
 * Parts-first data model for assistant turn rendering.
 *
 * An assistant turn is an ordered array of typed parts. The renderer walks
 * parts in sequence, producing interleaved text, reasoning, and tool output
 * in the order they actually arrived from the backend.
 *
 * This model is desktop-first but documented as the intended long-term
 * rendering contract. iOS can adopt the same AssistantPart union when ready.
 *
 * Ticket: ICF-001
 */

import type { ToolTrace, ProviderReasoningState } from './trace';
import type { Message } from '../types';

// ---------------------------------------------------------------------------
// Part base
// ---------------------------------------------------------------------------

export interface PartBase {
  /** Stable key for React rendering (monotonic counter, e.g. "part-0"). */
  id: string;
  /** Parent assistant message ID (from conversation). */
  messageId: string;
}

// ---------------------------------------------------------------------------
// Part primitives
// ---------------------------------------------------------------------------

/** A segment of assistant text output within a turn. */
export interface TextPart extends PartBase {
  type: 'text';
  /** Accumulated text content for this part. */
  content: string;
}

/** Coordinator or provider reasoning/thinking. */
export interface ReasoningPart extends PartBase {
  type: 'reasoning';
  /** Reasoning text content. */
  text: string;
  /** Whether this is coordinator-level reasoning or native provider thinking. */
  source: 'coordinator' | 'provider';
  /** Extended provider reasoning state (for display features like unlock, opaque). */
  providerReasoning?: ProviderReasoningState;
  /** True while this reasoning block is still the active work item. */
  running?: boolean;
}

/**
 * One tool invocation within a turn.
 * Reuses the existing ToolTrace interface which already carries all
 * metadata (callId, toolName, category, status, input/output, duration).
 */
export interface ToolPart extends PartBase {
  type: 'tool';
  /** The full tool trace data. */
  tool: ToolTrace;
  /** Which ReAct step this tool belongs to (for optional UI grouping). */
  stepNumber: number;
}

/**
 * Transient status indicator (tool running, searching, etc.).
 * Only exists during live streaming — never persisted, never in adapters.
 */
export interface StatusPart extends PartBase {
  type: 'status';
  status: string;
  detail: string;
}

// ---------------------------------------------------------------------------
// Discriminated union
// ---------------------------------------------------------------------------

/**
 * The primary part type. Discriminated on `type`.
 *
 * Note: StepStartPart is intentionally omitted as a core primitive.
 * Step boundaries are derived at render time from ToolPart.stepNumber
 * and reasoning/tool adjacency. This keeps the model flexible when the
 * stream doesn't always give reliable step boundaries.
 */
export type AssistantPart = TextPart | ReasoningPart | ToolPart | StatusPart;

// ---------------------------------------------------------------------------
// Turn container
// ---------------------------------------------------------------------------

/**
 * A complete assistant turn ready for rendering.
 * Contains the original Message (for metadata like model, media, timestamps)
 * plus an ordered list of parts that define the interleaved content.
 */
export interface AssistantTurn {
  /** Stable React key (e.g., "turn-3"). */
  turnId: string;
  /** Index in messages[] of the user prompt that triggered this turn. */
  userMessageIndex: number;
  /** Index in messages[] of the assistant message. Optional during live streaming. */
  assistantMessageIndex?: number;
  /** The assistant Message object (for model, media, timestamps, etc.). */
  message: Message;
  /** Ordered parts timeline — the primary rendering model. */
  parts: AssistantPart[];
  /** Original trace ID for expansion state key compatibility. Populated by legacy adapter. */
  traceId?: string;
}

// ---------------------------------------------------------------------------
// Builder state (used during streaming ingestion — ICF-002)
// ---------------------------------------------------------------------------

/**
 * Mutable accumulator for building parts during SSE streaming.
 * Stored in a useRef inside useChat, NOT in React state (avoids re-render churn).
 * Snapshots are taken via snapshotParts() when a re-render is needed.
 */
export interface PartsBuilderState {
  /** All parts built so far for the current assistant turn. */
  parts: AssistantPart[];
  /** Monotonic counter for generating stable part IDs. */
  nextId: number;
  /** Maps callId → index in parts[] for updating in-progress tool parts. */
  activeToolParts: Map<string, number>;
  /** Index of the currently active reasoning part (for appending deltas). */
  activeReasoningIndex: number | null;
  /** Current ReAct step number, tracked from step_start events. */
  currentStepNumber: number;
  /** The message ID for parts being built. */
  messageId: string;
}
