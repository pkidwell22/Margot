/**
 * useTrace — Reactive state management for execution traces.
 *
 * Processes SSE trace events from the backend and maintains a structured
 * ExecutionTrace that the TraceView components render.
 *
 * Usage in useChat.ts:
 *   const { trace, handleTraceEvent, resetTrace, traceSummary } = useTrace();
 *
 *   // In SSE handler:
 *   if (parsed.type === 'trace') handleTraceEvent(parsed);
 *
 *   // On new message send:
 *   resetTrace();
 *
 * Ticket: MARGOT-TRACE-001
 */

import { useState, useCallback, useRef, useMemo } from 'react';
import type {
  ExecutionTrace,
  ToolTrace,
  TraceEvent,
  TraceSummary,
} from '../types/trace';

export function finalizeExecutionTrace(
  trace: ExecutionTrace,
  outcome: 'complete' | 'error' = 'complete',
  timestamp: string = new Date().toISOString(),
): ExecutionTrace {
  if (trace.status === 'complete') return trace;

  const updated = structuredClone(trace);
  for (const step of updated.steps) {
    for (const tool of step.toolCalls) {
      if (tool.status === 'running' || tool.status === 'pending') {
        tool.status = outcome === 'error' ? 'error' : 'success';
        if (outcome === 'error' && !tool.error) {
          tool.error = 'Stream ended before tool completed';
        }
        tool.completedAt = tool.completedAt || timestamp;
      }
    }
    if (step.status === 'running') {
      step.status = 'complete';
      step.completedAt = step.completedAt || timestamp;
    }
  }

  for (const agent of updated.subagents) {
    if (agent.status === 'running') {
      agent.status = outcome === 'error' ? 'error' : 'complete';
    }
  }

  updated.status = 'complete';
  return updated;
}


export function useTrace() {
  const [trace, setTrace] = useState<ExecutionTrace | null>(null);
  const traceRef = useRef<ExecutionTrace | null>(null);

  const handleTraceEvent = useCallback((event: TraceEvent) => {
    const { trace_id, event: eventType, data } = event;

    setTrace(prev => {
      // Initialize trace on first event, or continue existing
      const current: ExecutionTrace =
        prev && prev.traceId === trace_id
          ? structuredClone(prev)
          : { traceId: trace_id, steps: [], subagents: [], status: 'running' };

      switch (eventType) {
        // ----- Step lifecycle -----
        case 'step_start': {
          const existing = current.steps.find(s => s.step === data.step);
          if (existing) {
            existing.status = 'running';
            existing.startedAt = event.timestamp;
            existing.optimistic = false;
          } else {
            current.steps.push({
              step: data.step,
              toolCalls: [],
              status: 'running',
              startedAt: event.timestamp,
            });
          }
          break;
        }

        case 'step_complete': {
          const step = current.steps.find(s => s.step === data.step);
          if (step) {
            step.status = 'complete';
            step.completedAt = event.timestamp;
          }
          if (!data.has_more) {
            current.status = 'complete';
          }
          break;
        }

        // ----- Reasoning -----
        case 'reasoning': {
          const lastStep = current.steps[current.steps.length - 1];
          if (lastStep) {
            if (data.is_partial) {
              lastStep.reasoning = appendReasoning(lastStep.reasoning, data.text);
              lastStep.reasoningPartial = true;
            } else {
              lastStep.reasoning = data.text;
              lastStep.reasoningPartial = false;
            }
          }
          break;
        }

        // ----- Provider reasoning -----
        case 'provider_reasoning': {
          const lastStep = current.steps[current.steps.length - 1];
          if (lastStep) {
            const pr = lastStep.providerReasoning || {
              text: '', details: [], isPartial: true,
            };

            if (data.text) {
              pr.text = appendInlineReasoning(pr.text || undefined, normalizeReasoningText(data.text));
            }

            if (data.details) {
              pr.details = [...pr.details, ...data.details];
              for (const d of data.details as Array<Record<string, any>>) {
                const dtype = d.type || '';
                if (dtype === 'reasoning.text' && d.text) {
                  pr.text = appendInlineReasoning(pr.text || undefined, normalizeReasoningText(d.text));
                } else if (dtype === 'reasoning.summary' && d.summary) {
                  pr.text = appendReasoning(pr.text || undefined, normalizeReasoningText(d.summary));
                }
              }
            }

            if (data.has_opaque) {
              pr.hasOpaque = true;
            }
            if (data.is_partial !== undefined) {
              pr.isPartial = data.is_partial;
            }
            const displayText = getMeaningfulProviderReasoning(pr.text, pr.unlocked === true);
            if (displayText) {
              pr.displayText = displayText;
              pr.unlocked = true;
            }
            lastStep.providerReasoning = pr;
          }
          break;
        }

        // ----- Tool lifecycle -----
        case 'tool_start': {
          const step = current.steps[current.steps.length - 1];
          if (step) {
            step.toolCalls.push({
              callId: data.call_id,
              toolName: data.tool_name,
              displayName: data.display_name,
              category: data.category || 'tool',
              status: 'running',
              inputSummary: data.input_summary || '',
              inputFull: data.input_full || {},
              startedAt: event.timestamp,
              parallelGroup: data.parallel_group || null,
            });
          }
          break;
        }

        case 'tool_progress': {
          const tool = findToolByCallId(current, data.call_id);
          if (tool) {
            // Update output summary with progress text
            tool.outputSummary = data.progress_text;
          }
          break;
        }

        case 'tool_complete': {
          const tool = findToolByCallId(current, data.call_id);
          if (tool) {
            tool.status = 'success';
            tool.outputSummary = data.output_summary;
            tool.outputFull = data.output_full;
            tool.outputType = data.output_type || 'text';
            tool.durationMs = data.duration_ms;
            tool.tokenUsage = data.token_usage;
            tool.completedAt = event.timestamp;
            ensureNextStepPlaceholder(current, event.timestamp);
          }
          break;
        }

        case 'tool_error': {
          const tool = findToolByCallId(current, data.call_id);
          if (tool) {
            tool.status = 'error';
            tool.error = data.error;
            tool.errorType = data.error_type;
            tool.durationMs = data.duration_ms;
            tool.completedAt = event.timestamp;
            ensureNextStepPlaceholder(current, event.timestamp);
          }
          break;
        }

        // ----- Subagent lifecycle -----
        case 'subagent_start': {
          current.subagents.push({
            agentName: data.agent_name,
            displayName: data.display_name,
            taskSummary: data.task_summary,
            model: data.model,
            status: 'running',
            steps: [],
          });
          break;
        }

        case 'subagent_step': {
          const agent = current.subagents.find(a => a.agentName === data.agent_name);
          if (agent) {
            agent.steps.push({
              step: data.step,
              toolName: data.tool_name,
              displayName: data.display_name,
              status: data.status || 'running',
              summary: data.summary,
            });
          }
          break;
        }

        case 'subagent_complete': {
          const agent = current.subagents.find(a => a.agentName === data.agent_name);
          if (agent) {
            agent.status = data.status === 'error' ? 'error' : 'complete';
            agent.durationMs = data.duration_ms;
            agent.sourcesCount = data.sources_count;
            agent.factsCount = data.facts_count;
          }
          break;
        }

        // ----- Fallback -----
        case 'fallback': {
          current.fallbackInfo = {
            originalModel: data.original_model,
            fallbackModel: data.fallback_model,
            reason: data.reason,
          };
          break;
        }
      }

      traceRef.current = current;
      return current;
    });
  }, []);

  const resetTrace = useCallback(() => {
    setTrace(null);
    traceRef.current = null;
  }, []);

  /** Finalize trace when the stream ends so running items stop animating. */
  const finalizeTrace = useCallback((outcome: 'complete' | 'error' = 'complete') => {
    setTrace(prev => {
      if (!prev || prev.status === 'complete') return prev;
      const updated = finalizeExecutionTrace(prev, outcome);
      traceRef.current = updated;
      return updated;
    });
  }, []);

  const restoreTrace = useCallback((nextTrace: ExecutionTrace | null) => {
    setTrace(nextTrace);
    traceRef.current = nextTrace;
  }, []);

  /** Compute a compact summary when trace is complete. */
  const traceSummary = useMemo((): TraceSummary | null => {
    if (!trace || trace.status !== 'complete') return null;

    const allTools = trace.steps.flatMap(s => s.toolCalls);
    const totalDurationMs = allTools.reduce((sum, t) => sum + (t.durationMs || 0), 0);
    const uniqueNames = [...new Set(allTools.map(t => t.displayName))];
    const errorCount = allTools.filter(t => t.status === 'error').length;

    return {
      toolCount: allTools.length,
      totalDurationMs,
      toolNames: uniqueNames,
      errorCount,
      stepCount: trace.steps.length,
    };
  }, [trace]);

  return {
    trace,
    /** Ref for synchronous access to latest trace state (ICF-002). */
    traceRef,
    traceSummary,
    handleTraceEvent,
    resetTrace,
    finalizeTrace,
    restoreTrace,
    /** Whether trace events have been received for the current turn */
    hasTrace: trace !== null,
    /** Whether the trace is still actively receiving events */
    isTracing: trace?.status === 'running',
  };
}

function appendReasoning(existing: string | undefined, next: string): string {
  const current = (existing || '').trim();
  const incoming = normalizeReasoningText(next).trim();

  if (!current) return incoming;
  if (!incoming || current.includes(incoming)) return current;

  return `${current}\n${incoming}`;
}

function appendInlineReasoning(existing: string | undefined, next: string): string {
  const current = existing || '';
  const incoming = normalizeReasoningText(next);

  if (!current) return incoming.trim();
  if (!incoming.trim()) return current;
  if (current.includes(incoming)) return current;

  const needsSpace = !/\s$/.test(current) && !/^\s/.test(incoming);
  return `${current}${needsSpace ? ' ' : ''}${incoming}`;
}

function normalizeReasoningText(text: string): string {
  const raw = text || '';
  if (!raw.includes('\n')) return raw;

  const lines = raw.split('\n');
  const nonEmptyLines = lines.filter(line => line.trim().length > 0);
  if (nonEmptyLines.length < 8) return raw;

  const shortLineCount = nonEmptyLines.filter(line => {
    const trimmed = line.trim();
    const wordCount = trimmed.split(/\s+/).filter(Boolean).length;
    return wordCount <= 3 && trimmed.length <= 24;
  }).length;

  const shortLineRatio = shortLineCount / nonEmptyLines.length;
  if (shortLineRatio < 0.7) return raw;

  return nonEmptyLines
    .map(line => line.trim())
    .filter(Boolean)
    .join(' ')
    .replace(/\s+([.,!?;:])/g, '$1')
    .replace(/([("'])\s+/g, '$1')
    .replace(/\s+([)"])/g, '$1')
    .replace(/[\u2018\u2019]/g, "'")
    .replace(/[\u2013\u2014\u2212\u2011]/g, '-')
    .replace(/[\u00a0\u2000-\u200b\u202f\u2060\ufeff]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

function getMeaningfulProviderReasoning(text: string | undefined, unlocked = false): string | null {
  const normalized = normalizeReasoningText(text || '').trim();
  if (!normalized) return null;

  const stripped = normalized.replace(/^['"`]+|['"`]+$/g, '').trim();
  const wordCount = stripped.split(/\s+/).filter(Boolean).length;

  if (unlocked) {
    if (wordCount < 2 && stripped.length < 10) return null;
    return stripped;
  }

  if (stripped.endsWith('?') && wordCount <= 12) return null;
  if (wordCount < 7 && stripped.length < 40) return null;
  if (!/[.!?]/.test(stripped) && wordCount < 10) return null;

  return stripped;
}

function ensureNextStepPlaceholder(current: ExecutionTrace, timestamp: string) {
  if (current.status !== 'running') return;

  const lastStep = current.steps[current.steps.length - 1];
  if (!lastStep || lastStep.status !== 'running' || lastStep.toolCalls.length === 0) return;

  const allToolsTerminal = lastStep.toolCalls.every(
    (tool) => tool.status === 'success' || tool.status === 'error' || tool.status === 'timeout'
  );
  if (!allToolsTerminal) return;

  const nextStepNumber = lastStep.step + 1;
  const existingNext = current.steps.find((step) => step.step === nextStepNumber);
  if (existingNext) return;

  current.steps.push({
    step: nextStepNumber,
    reasoning: lastStep.reasoning || lastStep.providerReasoning?.displayText || lastStep.providerReasoning?.text,
    reasoningPartial: true,
    toolCalls: [],
    status: 'running',
    startedAt: timestamp,
    optimistic: true,
  });
}


// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function findToolByCallId(
  trace: ExecutionTrace,
  callId: string
): ToolTrace | undefined {
  for (const step of trace.steps) {
    const tool = step.toolCalls.find(t => t.callId === callId);
    if (tool) return tool;
  }
  return undefined;
}
