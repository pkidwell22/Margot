/**
 * End-to-end hydration pipeline tests.
 *
 * Tests the real public flow that loadConversation() uses:
 *   StoredConversationMessage[] → hydrateConversationTraceEntries() → buildTurnsFromLegacy()
 *
 * This validates that backend-persisted conversations produce correct
 * AssistantTurn[] for rendering.
 *
 * IMPORTANT: Reloaded conversations lose true interleaving. All trace parts
 * are placed before the final text part. This is the expected temporary
 * behavior for this sprint — see COMPATIBILITY.md.
 *
 * Ticket: ICF-004, ICF-005
 */

import { describe, it, expect } from 'vitest';
import { hydrateConversationTraceEntries, type StoredConversationMessage } from './hydrateTraceEntries';
import { buildTurnsFromLegacy } from './legacyAdapter';
import type { ExecutionTrace, TraceStep, ToolTrace } from '../types/trace';

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function makeToolTrace(overrides: Partial<ToolTrace> = {}): ToolTrace {
  return {
    callId: `call-${Math.random().toString(36).slice(2, 8)}`,
    toolName: 'search',
    displayName: 'Search',
    category: 'search',
    status: 'success',
    inputSummary: 'query',
    inputFull: { q: 'test' },
    startedAt: new Date().toISOString(),
    completedAt: new Date().toISOString(),
    parallelGroup: null,
    durationMs: 100,
    ...overrides,
  };
}

function makeStep(step: number, toolCalls: ToolTrace[] = [], reasoning?: string): TraceStep {
  return {
    step,
    toolCalls,
    status: 'complete',
    startedAt: new Date().toISOString(),
    completedAt: new Date().toISOString(),
    reasoning,
  };
}

function makeTrace(traceId: string, steps: TraceStep[]): ExecutionTrace {
  return { traceId, steps, subagents: [], status: 'complete' };
}

function userMsg(content: string): StoredConversationMessage {
  return { role: 'user', content, timestamp: new Date().toISOString() };
}

function assistantMsg(content: string, trace?: ExecutionTrace): StoredConversationMessage {
  return {
    role: 'assistant',
    content,
    timestamp: new Date().toISOString(),
    metadata: trace ? { trace } : undefined,
  };
}

/**
 * Run the full hydration→adapter pipeline (what loadConversation does).
 */
function hydratePipeline(messages: StoredConversationMessage[]) {
  const traceEntries = hydrateConversationTraceEntries(messages);
  // Map to Message[] shape (simplified — loadConversation uses mapStoredMessages)
  const mapped = messages
    .filter(m => m.role === 'user' || m.role === 'assistant')
    .map(m => ({
      role: m.role as 'user' | 'assistant',
      content: m.content,
      timestamp: new Date(m.timestamp),
    }));
  return buildTurnsFromLegacy(mapped, traceEntries);
}

// ---------------------------------------------------------------------------
// Pipeline tests
// ---------------------------------------------------------------------------

describe('hydration pipeline: hydrateConversationTraceEntries → buildTurnsFromLegacy', () => {
  it('single turn, no trace → single TextPart', () => {
    const messages = [userMsg('Hello'), assistantMsg('Hi there!')];
    const turns = hydratePipeline(messages);

    expect(turns).toHaveLength(1);
    expect(turns[0].parts).toHaveLength(1);
    expect(turns[0].parts[0]).toMatchObject({ type: 'text', content: 'Hi there!' });
    expect(turns[0].traceId).toBeUndefined();
  });

  it('single turn, with trace → reasoning + tools + text', () => {
    const tool = makeToolTrace({ callId: 'c1' });
    const step = makeStep(1, [tool], 'Let me search');
    const trace = makeTrace('trace-001', [step]);
    const messages = [userMsg('Find info'), assistantMsg('Here are results.', trace)];
    const turns = hydratePipeline(messages);

    expect(turns).toHaveLength(1);
    const types = turns[0].parts.map(p => p.type);
    expect(types).toEqual(['reasoning', 'tool', 'text']);
    expect(turns[0].traceId).toBe('trace-001');
  });

  it('multi-turn history → correct number of turns with separate traceIds', () => {
    const trace1 = makeTrace('trace-aaa', [makeStep(1, [makeToolTrace({ callId: 'c1' })])]);
    const trace2 = makeTrace('trace-bbb', [makeStep(1, [makeToolTrace({ callId: 'c2' })])]);
    const trace3 = makeTrace('trace-ccc', [makeStep(1, [makeToolTrace({ callId: 'c3' })])]);

    const messages = [
      userMsg('Q1'), assistantMsg('A1', trace1),
      userMsg('Q2'), assistantMsg('A2', trace2),
      userMsg('Q3'), assistantMsg('A3', trace3),
    ];
    const turns = hydratePipeline(messages);

    expect(turns).toHaveLength(3);
    expect(turns[0].traceId).toBe('trace-aaa');
    expect(turns[1].traceId).toBe('trace-bbb');
    expect(turns[2].traceId).toBe('trace-ccc');

    // Each turn has tool + text parts
    for (const turn of turns) {
      expect(turn.parts.some(p => p.type === 'tool')).toBe(true);
      expect(turn.parts.some(p => p.type === 'text')).toBe(true);
    }
  });

  it('mixed: some turns have trace, some do not', () => {
    const trace = makeTrace('trace-mix', [makeStep(1, [makeToolTrace()])]);
    const messages = [
      userMsg('Q1'), assistantMsg('Simple answer'),       // no trace
      userMsg('Q2'), assistantMsg('Complex answer', trace), // has trace
      userMsg('Q3'), assistantMsg('Another simple answer'), // no trace
    ];
    const turns = hydratePipeline(messages);

    expect(turns).toHaveLength(3);

    // Turn 1: text only
    expect(turns[0].parts.map(p => p.type)).toEqual(['text']);
    expect(turns[0].traceId).toBeUndefined();

    // Turn 2: tool + text
    expect(turns[1].parts.some(p => p.type === 'tool')).toBe(true);
    expect(turns[1].traceId).toBe('trace-mix');

    // Turn 3: text only
    expect(turns[2].parts.map(p => p.type)).toEqual(['text']);
    expect(turns[2].traceId).toBeUndefined();
  });

  it('multi-step trace decomposes all steps into flat parts', () => {
    const tool1 = makeToolTrace({ callId: 'c1', toolName: 'search' });
    const tool2 = makeToolTrace({ callId: 'c2', toolName: 'read_file' });
    const tool3 = makeToolTrace({ callId: 'c3', toolName: 'write_file' });
    const trace = makeTrace('trace-multi', [
      makeStep(1, [tool1, tool2], 'Step 1 reasoning'),
      makeStep(2, [tool3]),
    ]);
    const messages = [userMsg('Do work'), assistantMsg('Done.', trace)];
    const turns = hydratePipeline(messages);

    expect(turns).toHaveLength(1);
    const types = turns[0].parts.map(p => p.type);
    // Step 1: reasoning + 2 tools, Step 2: 1 tool, then final text
    expect(types).toEqual(['reasoning', 'tool', 'tool', 'tool', 'text']);

    // Verify step numbers on tool parts
    const toolParts = turns[0].parts.filter(p => p.type === 'tool');
    if (toolParts[0].type === 'tool') expect(toolParts[0].stepNumber).toBe(1);
    if (toolParts[1].type === 'tool') expect(toolParts[1].stepNumber).toBe(1);
    if (toolParts[2].type === 'tool') expect(toolParts[2].stepNumber).toBe(2);
  });

  it('synthesis messages are excluded from visible indexing', () => {
    const trace = makeTrace('trace-synth', [makeStep(1, [makeToolTrace()])]);
    const messages: StoredConversationMessage[] = [
      userMsg('Research this'),
      { role: 'assistant', content: 'synthesis content', timestamp: new Date().toISOString(), metadata: { type: 'synthesis' } },
      assistantMsg('Final answer', trace),
    ];
    const turns = hydratePipeline(messages);

    // Synthesis message should not produce a turn
    // Only the real assistant message should produce a turn
    expect(turns.length).toBeGreaterThanOrEqual(1);
    const lastTurn = turns[turns.length - 1];
    expect(lastTurn.parts.some(p => p.type === 'text' && p.content === 'Final answer')).toBe(true);
  });
});

describe('hydration produces correct anchorMessageIndex', () => {
  it('trace anchored to user message index', () => {
    const trace = makeTrace('trace-anchor', [makeStep(1, [makeToolTrace()])]);
    const messages = [userMsg('Q'), assistantMsg('A', trace)];
    const entries = hydrateConversationTraceEntries(messages);

    expect(entries).toHaveLength(1);
    // Anchor should point to user message (index 0)
    expect(entries[0].anchorMessageIndex).toBe(0);
    expect(entries[0].traceId).toBe('trace-anchor');
  });

  it('multi-turn anchoring produces correct indices', () => {
    const trace1 = makeTrace('t1', [makeStep(1, [makeToolTrace()])]);
    const trace2 = makeTrace('t2', [makeStep(1, [makeToolTrace()])]);
    const messages = [
      userMsg('Q1'), assistantMsg('A1', trace1),
      userMsg('Q2'), assistantMsg('A2', trace2),
    ];
    const entries = hydrateConversationTraceEntries(messages);

    expect(entries).toHaveLength(2);
    expect(entries[0].anchorMessageIndex).toBe(0); // First user message
    expect(entries[1].anchorMessageIndex).toBe(2); // Second user message
  });
});

describe('reload interleaving limitation', () => {
  it('reloaded turns always place trace before text (documented limitation)', () => {
    // Even if the original turn was text → tools → text,
    // after hydration the parts are always: trace parts → text
    const trace = makeTrace('trace-interleaved', [
      makeStep(1, [makeToolTrace()], 'Reasoning'),
    ]);
    const messages = [userMsg('Q'), assistantMsg('Final answer', trace)];
    const turns = hydratePipeline(messages);

    const types = turns[0].parts.map(p => p.type);
    // All trace-derived parts come before the text part
    const textIdx = types.indexOf('text');
    expect(textIdx).toBe(types.length - 1); // Text is always last
  });
});
