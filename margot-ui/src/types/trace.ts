/**
 * Type definitions for interactive reasoning traces.
 *
 * These types mirror the backend Pydantic models and define the
 * shape of SSE trace events and the derived UI state.
 *
 * Ticket: MARGOT-TRACE-001
 */

// ---------------------------------------------------------------------------
// SSE Event Types (from backend)
// ---------------------------------------------------------------------------

export interface TraceEvent {
  type: "trace";
  trace_id: string;
  event: TraceEventType;
  data: Record<string, any>;
  timestamp: string;
}

export type TraceEventType =
  | "step_start"
  | "reasoning"
  | "provider_reasoning"
  | "tool_start"
  | "tool_progress"
  | "tool_complete"
  | "tool_error"
  | "step_complete"
  | "subagent_start"
  | "subagent_step"
  | "subagent_complete"
  | "fallback";

// ---------------------------------------------------------------------------
// Tool Categories (for icon mapping)
// ---------------------------------------------------------------------------

export type ToolCategory =
  | "search"
  | "file"
  | "github"
  | "analytics"
  | "email"
  | "drive"
  | "browser"
  | "calendar"
  | "sheets"
  | "voice"
  | "image"
  | "video"
  | "coding"
  | "research"
  | "tool";

export type OutputType = "json" | "text" | "markdown" | "diff" | "image" | "error";

// ---------------------------------------------------------------------------
// Derived UI State
// ---------------------------------------------------------------------------

/** State for a single tool call within a trace step. */
export interface ToolTrace {
  callId: string;
  toolName: string;
  displayName: string;
  category: ToolCategory;
  status: "pending" | "running" | "success" | "error" | "timeout";
  inputSummary: string;
  inputFull: Record<string, any>;
  outputSummary?: string;
  outputFull?: any;
  outputType?: OutputType;
  error?: string;
  errorType?: string;
  durationMs?: number;
  tokenUsage?: { input: number; output: number };
  startedAt: string;
  completedAt?: string;
  parallelGroup?: string | null;
}

/** Accumulated provider reasoning for a single step. */
export interface ProviderReasoningState {
  text: string;
  displayText?: string;
  unlocked?: boolean;
  details: Array<Record<string, any>>;
  isPartial: boolean;
  hasOpaque?: boolean;
}

/** State for one ReAct iteration (step). */
export interface TraceStep {
  step: number;
  reasoning?: string;
  reasoningPartial?: boolean;
  providerReasoning?: ProviderReasoningState;
  toolCalls: ToolTrace[];
  status: "running" | "complete";
  startedAt: string;
  completedAt?: string;
  optimistic?: boolean;
}

/** State for a subagent delegation. */
export interface SubagentTrace {
  agentName: string;
  displayName: string;
  taskSummary: string;
  model?: string;
  status: "running" | "complete" | "error";
  steps: Array<{
    step: number;
    toolName?: string;
    displayName?: string;
    status: string;
    summary?: string;
  }>;
  durationMs?: number;
  sourcesCount?: number;
  factsCount?: number;
}

/** Info about a coordinator fallback event. */
export interface FallbackInfo {
  originalModel: string;
  fallbackModel: string;
  reason: string;
}

/** Full execution trace for one assistant turn. */
export interface ExecutionTrace {
  traceId: string;
  steps: TraceStep[];
  subagents: SubagentTrace[];
  status: "running" | "complete" | "error";
  fallbackInfo?: FallbackInfo;
}

export interface ConversationTraceEntry {
  traceId: string;
  anchorMessageIndex: number;
  trace: ExecutionTrace;
}

// ---------------------------------------------------------------------------
// Component Props
// ---------------------------------------------------------------------------

export interface TraceViewProps {
  trace: ExecutionTrace;
  /** Whether to show compact summary instead of full trace */
  compact?: boolean;
}

export interface TraceStepProps {
  step: TraceStep;
  stepIndex: number;
  isLast: boolean;
  defaultExpanded: boolean;
}

export interface ToolCallCardProps {
  tool: ToolTrace;
  defaultExpanded?: boolean;
}

export interface ToolOutputProps {
  output: any;
  outputType: OutputType;
  maxHeight?: number;
}

export interface ReasoningBlockProps {
  text: string;
  defaultExpanded?: boolean;
}

export interface StatusIndicatorProps {
  status: "pending" | "running" | "success" | "error" | "timeout";
  size?: "sm" | "md";
}

// ---------------------------------------------------------------------------
// Utility Types
// ---------------------------------------------------------------------------

/** Compact summary shown after trace completes. */
export interface TraceSummary {
  toolCount: number;
  totalDurationMs: number;
  toolNames: string[];
  errorCount: number;
  stepCount: number;
}
