/**
 * chatEventParser.ts
 *
 * Pure functions for SSE line parsing, JSON event parsing,
 * and event type classification.
 * No React hooks or state -- only data transformations.
 */

/** Result of splitting a raw SSE chunk buffer into complete events and a remainder. */
export interface BufferSplitResult {
  /** Complete SSE data lines ready for processing. */
  lines: string[];
  /** Remaining incomplete data to carry over to the next chunk. */
  remainder: string;
}

/**
 * Splits an accumulated SSE buffer into complete event lines and a remainder.
 * SSE events are separated by double newlines; individual data lines within
 * events are separated by single newlines.
 */
export function splitSSEBuffer(buffer: string): BufferSplitResult {
  const events = buffer.split('\n\n');
  const remainder = events.pop() || '';

  const lines: string[] = [];
  for (const event of events) {
    const eventLines = event.split('\n');
    lines.push(...eventLines);
  }

  return { lines, remainder };
}

/** The payload extracted from a single SSE `data:` line. */
export type SSELineResult =
  | { kind: 'skip' }          // blank line or non-data line
  | { kind: 'done' }          // [DONE] sentinel
  | { kind: 'parsed'; data: Record<string, unknown> }
  | { kind: 'error'; raw: string; error: unknown };

/**
 * Parses a single SSE line.
 *
 * - Lines that are blank or don't start with `data: ` are skipped.
 * - The `[DONE]` sentinel yields `{ kind: 'done' }`.
 * - Otherwise the JSON payload is parsed and returned.
 */
export function parseSSELine(line: string): SSELineResult {
  if (!line.trim()) {
    return { kind: 'skip' };
  }

  if (!line.startsWith('data: ')) {
    return { kind: 'skip' };
  }

  const data = line.slice(6).trim();

  if (data === '[DONE]') {
    return { kind: 'done' };
  }

  if (!data) {
    return { kind: 'skip' };
  }

  try {
    const parsed = JSON.parse(data) as Record<string, unknown>;
    return { kind: 'parsed', data: parsed };
  } catch (error) {
    return { kind: 'error', raw: data, error };
  }
}

// ----- Event type classification -----

/** Known top-level event types emitted by the backend. */
export type ChatEventType =
  | 'heartbeat'
  | 'status'
  | 'title_update'
  | 'research_progress'
  | 'deep_v2_qualifying'
  | 'deep_v2_clarification'
  | 'deep_v2_angles_generated'
  | 'deep_v2_round1_started'
  | 'deep_v2_agent_started'
  | 'deep_v2_agent_search'
  | 'deep_v2_agent_source'
  | 'deep_v2_agent_finding'
  | 'deep_v2_agent_report_chunk'
  | 'deep_v2_agent_complete'
  | 'deep_v2_round1_complete'
  | 'deep_v2_round2_started'
  | 'deep_v2_round2_complete'
  | 'deep_v2_synthesizing'
  | 'deep_v2_synthesis_chunk'
  | 'deep_v2_complete'
  | 'deep_v2_error'
  | 'deep_v2_essay_start'
  | 'deep_v2_essay_complete'
  | 'deep_v2_essay_error'
  | 'reasoning'
  | 'tool_call'
  | 'tool_result'
  | 'images'
  | 'video'
  | 'searchImages'
  | 'trace'
  | 'content'
  | 'done'
  | 'error'
  | 'legacy_tool_status'
  | 'legacy_status'
  | 'legacy_tool_calls'
  | 'legacy_content'
  | 'unknown';

/**
 * Determines the event type from a parsed SSE JSON payload.
 *
 * Handles both the new `{ type: "..." }` format and the legacy
 * OpenAI-compatible `{ choices: [...] }` / `{ status: "..." }` format.
 */
export function classifyEvent(parsed: Record<string, unknown>): ChatEventType {
  // New typed events
  if (typeof parsed.type === 'string') {
    const known: ChatEventType[] = [
      'status', 'title_update', 'research_progress',
      'heartbeat',
      'deep_v2_qualifying', 'deep_v2_clarification', 'deep_v2_angles_generated',
      'deep_v2_round1_started', 'deep_v2_agent_started', 'deep_v2_agent_search',
      'deep_v2_agent_source', 'deep_v2_agent_finding', 'deep_v2_agent_report_chunk',
      'deep_v2_agent_complete', 'deep_v2_round1_complete', 'deep_v2_round2_started',
      'deep_v2_round2_complete', 'deep_v2_synthesizing', 'deep_v2_synthesis_chunk',
      'deep_v2_complete', 'deep_v2_error', 'deep_v2_essay_start',
      'deep_v2_essay_complete', 'deep_v2_essay_error',
      'reasoning', 'tool_call', 'tool_result',
      'images', 'video', 'searchImages', 'trace', 'content', 'done', 'error',
    ];
    if (known.includes(parsed.type as ChatEventType)) {
      return parsed.type as ChatEventType;
    }
    return 'unknown';
  }

  // Legacy format: tool execution status
  if (parsed.status === 'executing_tool') {
    return 'legacy_tool_status';
  }

  // Legacy format: other status updates
  if (typeof parsed.status === 'string') {
    return 'legacy_status';
  }

  // Legacy format: tool calls in choices
  const choices = parsed.choices as Array<{ delta?: { tool_calls?: unknown; content?: string } }> | undefined;
  if (choices?.[0]?.delta?.tool_calls) {
    return 'legacy_tool_calls';
  }

  // Legacy format: content in choices
  if (choices?.[0]?.delta?.content || parsed.content) {
    return 'legacy_content';
  }

  return 'unknown';
}
