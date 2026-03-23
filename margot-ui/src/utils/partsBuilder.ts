/**
 * partsBuilder.ts
 *
 * Pure functions for building an ordered AssistantPart[] timeline during
 * SSE streaming. The builder consumes raw SSE events directly and only
 * uses traceRef as a secondary enrichment source for richer metadata.
 *
 * No React hooks or state — only data transformations.
 *
 * Ticket: ICF-001, ICF-002
 */

import type {
  AssistantPart,
  TextPart,
  ReasoningPart,
  ToolPart,
  StatusPart,
  PartsBuilderState,
} from '../types/parts';
import type { ExecutionTrace, TraceEvent, ToolTrace } from '../types/trace';

// ---------------------------------------------------------------------------
// Factory
// ---------------------------------------------------------------------------

export function createPartsBuilder(messageId: string = ''): PartsBuilderState {
  return {
    parts: [],
    nextId: 0,
    activeToolParts: new Map(),
    activeReasoningIndex: null,
    currentStepNumber: 0,
    messageId,
  };
}

// ---------------------------------------------------------------------------
// ID generation
// ---------------------------------------------------------------------------

function nextPartId(builder: PartsBuilderState): string {
  return `part-${builder.nextId++}`;
}

function finalizeActiveReasoning(builder: PartsBuilderState): void {
  if (builder.activeReasoningIndex === null) return;
  const part = builder.parts[builder.activeReasoningIndex];
  if (part?.type === 'reasoning') {
    part.running = false;
  }
  builder.activeReasoningIndex = null;
}

// ---------------------------------------------------------------------------
// Text ingestion
// ---------------------------------------------------------------------------

/**
 * Called when a `content` SSE event arrives.
 * If the last part is a TextPart, appends to it.
 * Otherwise starts a new TextPart — this is the key interleaving fix.
 */
export function ingestTextChunk(builder: PartsBuilderState, chunk: string): void {
  if (!chunk) return;

  const last = builder.parts[builder.parts.length - 1];
  if (last && last.type === 'text') {
    (last as TextPart).content += chunk;
  } else {
    // Close any active reasoning (a text chunk after reasoning = new phase)
    finalizeActiveReasoning(builder);
    builder.parts.push({
      type: 'text',
      id: nextPartId(builder),
      messageId: builder.messageId,
      content: chunk,
    });
  }
}

// ---------------------------------------------------------------------------
// Trace event ingestion
// ---------------------------------------------------------------------------

/**
 * Find a ToolTrace by callId within the ExecutionTrace.
 * Used to enrich ToolPart with metadata from useTrace.
 */
function findToolTraceInRef(
  traceRef: { current: ExecutionTrace | null } | null | undefined,
  callId: string,
): ToolTrace | undefined {
  const trace = traceRef?.current;
  if (!trace) return undefined;
  for (const step of trace.steps) {
    const found = step.toolCalls.find(t => t.callId === callId);
    if (found) return found;
  }
  return undefined;
}

/**
 * Called when a `trace` SSE event arrives.
 * Consumes the raw event and dispatches on event type.
 * traceRef is optional — used only for richer metadata enrichment.
 */
export function ingestTraceEvent(
  builder: PartsBuilderState,
  rawEvent: TraceEvent,
  traceRef?: { current: ExecutionTrace | null } | null,
): void {
  const { event: eventType, data } = rawEvent;

  switch (eventType) {
    // ----- Step lifecycle -----
    case 'step_start': {
      clearTrailingStatus(builder);
      builder.currentStepNumber = data.step as number;
      // No part emitted — step boundaries derived at render time
      break;
    }

    case 'step_complete': {
      finalizeActiveReasoning(builder);
      break;
    }

    // ----- Coordinator reasoning -----
    case 'reasoning': {
      clearTrailingStatus(builder);
      const text = (data.text as string) || '';
      if (!text) break;

      if (
        builder.activeReasoningIndex !== null &&
        builder.parts[builder.activeReasoningIndex]?.type === 'reasoning' &&
        (builder.parts[builder.activeReasoningIndex] as ReasoningPart).source === 'coordinator'
      ) {
        // Append to existing coordinator reasoning part
        const part = builder.parts[builder.activeReasoningIndex] as ReasoningPart;
        part.text += text;
        part.running = true;
      } else {
        // Start new reasoning part
        builder.activeReasoningIndex = builder.parts.length;
        builder.parts.push({
          type: 'reasoning',
          id: nextPartId(builder),
          messageId: builder.messageId,
          text,
          source: 'coordinator',
          running: true,
        });
      }
      break;
    }

    // ----- Provider reasoning -----
    case 'provider_reasoning': {
      clearTrailingStatus(builder);
      const text = (data.text as string) || '';
      // Provider reasoning may also arrive via data.details, but we
      // keep this simple — useTrace handles the complex normalization.
      // We use traceRef to get the enriched ProviderReasoningState.

      if (
        builder.activeReasoningIndex !== null &&
        builder.parts[builder.activeReasoningIndex]?.type === 'reasoning' &&
        (builder.parts[builder.activeReasoningIndex] as ReasoningPart).source === 'provider'
      ) {
        // Update existing provider reasoning part
        const part = builder.parts[builder.activeReasoningIndex] as ReasoningPart;
        if (text) part.text += text;
        part.running = true;
        // Enrich from traceRef if available
        const trace = traceRef?.current;
        if (trace) {
          const lastStep = trace.steps[trace.steps.length - 1];
          if (lastStep?.providerReasoning) {
            part.providerReasoning = lastStep.providerReasoning;
          }
        }
      } else {
        // Start new provider reasoning part
        builder.activeReasoningIndex = builder.parts.length;
        const part: ReasoningPart = {
          type: 'reasoning',
          id: nextPartId(builder),
          messageId: builder.messageId,
          text: text || '',
          source: 'provider',
          running: true,
        };
        // Enrich from traceRef
        const trace = traceRef?.current;
        if (trace) {
          const lastStep = trace.steps[trace.steps.length - 1];
          if (lastStep?.providerReasoning) {
            part.providerReasoning = lastStep.providerReasoning;
          }
        }
        builder.parts.push(part);
      }
      break;
    }

    // ----- Tool lifecycle -----
    case 'tool_start': {
      clearTrailingStatus(builder);
      const callId = data.call_id as string;
      // Close any active reasoning (tool activity after reasoning = new phase)
      finalizeActiveReasoning(builder);

      // Build ToolTrace from raw event data first
      const toolTrace: ToolTrace = {
        callId,
        toolName: (data.tool_name as string) || '',
        displayName: (data.display_name as string) || '',
        category: (data.category as ToolTrace['category']) || 'tool',
        status: 'running',
        inputSummary: (data.input_summary as string) || '',
        inputFull: (data.input_full as Record<string, any>) || {},
        startedAt: rawEvent.timestamp,
        parallelGroup: (data.parallel_group as string) || null,
      };

      // Optionally enrich from traceRef (may have more complete data)
      const enriched = findToolTraceInRef(traceRef, callId);
      if (enriched) {
        Object.assign(toolTrace, enriched);
      }

      const idx = builder.parts.length;
      builder.parts.push({
        type: 'tool',
        id: nextPartId(builder),
        messageId: builder.messageId,
        tool: toolTrace,
        stepNumber: builder.currentStepNumber,
      });
      builder.activeToolParts.set(callId, idx);
      break;
    }

    case 'tool_progress': {
      const callId = data.call_id as string;
      const idx = builder.activeToolParts.get(callId);
      if (idx !== undefined && builder.parts[idx]?.type === 'tool') {
        const part = builder.parts[idx] as ToolPart;
        part.tool = { ...part.tool, outputSummary: data.progress_text as string };
      }
      break;
    }

    case 'tool_complete': {
      const callId = data.call_id as string;
      const idx = builder.activeToolParts.get(callId);
      if (idx !== undefined && builder.parts[idx]?.type === 'tool') {
        const part = builder.parts[idx] as ToolPart;
        // Prefer traceRef for complete tool data
        const enriched = findToolTraceInRef(traceRef, callId);
        if (enriched) {
          part.tool = { ...enriched };
        } else {
          part.tool = {
            ...part.tool,
            status: 'success',
            outputSummary: data.output_summary as string | undefined,
            outputFull: data.output_full,
            outputType: (data.output_type as ToolTrace['outputType']) || 'text',
            durationMs: data.duration_ms as number | undefined,
            tokenUsage: data.token_usage as ToolTrace['tokenUsage'],
            completedAt: rawEvent.timestamp,
          };
        }
        builder.activeToolParts.delete(callId);
      }
      break;
    }

    case 'tool_error': {
      const callId = data.call_id as string;
      const idx = builder.activeToolParts.get(callId);
      if (idx !== undefined && builder.parts[idx]?.type === 'tool') {
        const part = builder.parts[idx] as ToolPart;
        const enriched = findToolTraceInRef(traceRef, callId);
        if (enriched) {
          part.tool = { ...enriched };
        } else {
          part.tool = {
            ...part.tool,
            status: 'error',
            error: data.error as string | undefined,
            errorType: data.error_type as string | undefined,
            durationMs: data.duration_ms as number | undefined,
            completedAt: rawEvent.timestamp,
          };
        }
        builder.activeToolParts.delete(callId);
      }
      break;
    }

    // Subagent, fallback — no parts emitted (handled by existing trace system)
    default:
      break;
  }
}

// ---------------------------------------------------------------------------
// Status ingestion
// ---------------------------------------------------------------------------

/**
 * Called when a `status` or `tool_call` SSE event arrives.
 * At most one trailing StatusPart exists. Replaces or creates it.
 */
export function ingestStatusEvent(
  builder: PartsBuilderState,
  status: string,
  detail: string,
): void {
  const last = builder.parts[builder.parts.length - 1];
  if (last && last.type === 'status') {
    (last as StatusPart).status = status;
    (last as StatusPart).detail = detail;
  } else {
    builder.parts.push({
      type: 'status',
      id: nextPartId(builder),
      messageId: builder.messageId,
      status,
      detail,
    });
  }
}

/**
 * Called when a status-clearing event arrives (tool_result, content start).
 * Removes the trailing StatusPart if present.
 */
export function clearTrailingStatus(builder: PartsBuilderState): void {
  const last = builder.parts[builder.parts.length - 1];
  if (last && last.type === 'status') {
    builder.parts.pop();
  }
}

export function finalizeParts(
  builder: PartsBuilderState,
  traceRef?: { current: ExecutionTrace | null } | null,
  outcome: 'complete' | 'error' = 'complete',
  timestamp: string = new Date().toISOString(),
): void {
  clearTrailingStatus(builder);
  finalizeActiveReasoning(builder);

  for (const part of builder.parts) {
    if (part.type === 'reasoning') {
      part.running = false;
      continue;
    }

    if (part.type !== 'tool') continue;
    if (part.tool.status !== 'running' && part.tool.status !== 'pending') continue;

    const enriched = findToolTraceInRef(traceRef, part.tool.callId);
    if (enriched) {
      const nextStatus = enriched.status === 'running' || enriched.status === 'pending'
        ? (outcome === 'error' ? 'error' : 'success')
        : enriched.status;
      part.tool = {
        ...enriched,
        status: nextStatus,
        completedAt: enriched.completedAt || timestamp,
        ...(outcome === 'error' && nextStatus === 'error' && !enriched.error
          ? { error: 'Stream ended before tool completed' }
          : {}),
      };
      continue;
    }

    part.tool = {
      ...part.tool,
      status: outcome === 'error' ? 'error' : 'success',
      completedAt: part.tool.completedAt || timestamp,
      ...(outcome === 'error' ? { error: part.tool.error || 'Stream ended before tool completed' } : {}),
    };
  }

  builder.activeToolParts.clear();
}

// ---------------------------------------------------------------------------
// Snapshot
// ---------------------------------------------------------------------------

/**
 * Returns a shallow copy of the parts array for React state.
 * Called when we need to trigger a re-render.
 */
export function snapshotParts(builder: PartsBuilderState): AssistantPart[] {
  return builder.parts.map(part => ({ ...part }));
}
