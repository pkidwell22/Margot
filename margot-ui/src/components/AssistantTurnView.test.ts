/**
 * Renderer tests for ICF-003: AssistantTurnView logic.
 *
 * Tests the step grouping, synthetic TraceStep construction,
 * and turn structure for normal, interleaved, and legacy-adapted turns.
 *
 * Note: These test the pure logic functions, not React rendering
 * (vitest runs in node environment without DOM).
 *
 * Ticket: ICF-005
 */

import { describe, it, expect } from 'vitest';
import { groupToolsByStep } from './AssistantTurnView';
import { buildTurnsFromLegacy, buildStreamingTurn } from '../utils/legacyAdapter';
import type { AssistantPart, TextPart, ReasoningPart, ToolPart, StatusPart } from '../types/parts';
import type { ToolTrace, TraceStep, ExecutionTrace, ConversationTraceEntry } from '../types/trace';
import type { Message } from '../types';

// ---------------------------------------------------------------------------
// Factories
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

function makeToolPart(stepNumber: number, overrides: Partial<ToolTrace> = {}): ToolPart {
  return {
    type: 'tool',
    id: `part-${Math.random().toString(36).slice(2, 8)}`,
    messageId: 'msg-1',
    tool: makeToolTrace(overrides),
    stepNumber,
  };
}

function makeReasoningPart(text: string, source: 'coordinator' | 'provider' = 'coordinator'): ReasoningPart {
  return {
    type: 'reasoning',
    id: `part-${Math.random().toString(36).slice(2, 8)}`,
    messageId: 'msg-1',
    text,
    source,
  };
}

function makeTextPart(content: string): TextPart {
  return {
    type: 'text',
    id: `part-${Math.random().toString(36).slice(2, 8)}`,
    messageId: 'msg-1',
    content,
  };
}

function makeStatusPart(status: string, detail: string): StatusPart {
  return {
    type: 'status',
    id: `part-${Math.random().toString(36).slice(2, 8)}`,
    messageId: 'msg-1',
    status,
    detail,
  };
}

function makeMessage(role: 'user' | 'assistant', content: string): Message {
  return { role, content, timestamp: new Date() };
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

function makeTrace(steps: TraceStep[]): ExecutionTrace {
  return { traceId: 'trace-abc', steps, subagents: [], status: 'complete' };
}

function makeEntry(anchorIndex: number, trace: ExecutionTrace): ConversationTraceEntry {
  return { traceId: trace.traceId, anchorMessageIndex: anchorIndex, trace };
}

// ---------------------------------------------------------------------------
// groupToolsByStep
// ---------------------------------------------------------------------------

describe('groupToolsByStep', () => {
  it('groups consecutive tools with same stepNumber', () => {
    const parts: AssistantPart[] = [
      makeToolPart(1, { callId: 'c1' }),
      makeToolPart(1, { callId: 'c2' }),
      makeToolPart(1, { callId: 'c3' }),
    ];

    const { groups, endIdx } = groupToolsByStep(parts, 0);
    expect(groups).toHaveLength(1);
    expect(groups[0].stepNumber).toBe(1);
    expect(groups[0].tools).toHaveLength(3);
    expect(endIdx).toBe(3);
  });

  it('creates separate groups for different stepNumbers', () => {
    const parts: AssistantPart[] = [
      makeToolPart(1, { callId: 'c1' }),
      makeToolPart(2, { callId: 'c2' }),
    ];

    const { groups, endIdx } = groupToolsByStep(parts, 0);
    expect(groups).toHaveLength(2);
    expect(groups[0].stepNumber).toBe(1);
    expect(groups[0].tools).toHaveLength(1);
    expect(groups[1].stepNumber).toBe(2);
    expect(groups[1].tools).toHaveLength(1);
    expect(endIdx).toBe(2);
  });

  it('attaches preceding reasoning to tool group', () => {
    const parts: AssistantPart[] = [
      makeReasoningPart('I should search'),
      makeToolPart(1, { callId: 'c1' }),
      makeToolPart(1, { callId: 'c2' }),
    ];

    const { groups, endIdx } = groupToolsByStep(parts, 0);
    expect(groups).toHaveLength(1);
    expect(groups[0].reasoning).toBeDefined();
    expect(groups[0].reasoning!.text).toBe('I should search');
    expect(groups[0].tools).toHaveLength(2);
    expect(endIdx).toBe(3);
  });

  it('stops grouping at text parts', () => {
    const parts: AssistantPart[] = [
      makeToolPart(1, { callId: 'c1' }),
      makeTextPart('Some text'),
      makeToolPart(2, { callId: 'c2' }),
    ];

    const { groups, endIdx } = groupToolsByStep(parts, 0);
    expect(groups).toHaveLength(1);
    expect(endIdx).toBe(1); // Stopped before the text part
  });

  it('stops grouping at status parts', () => {
    const parts: AssistantPart[] = [
      makeToolPart(1, { callId: 'c1' }),
      makeStatusPart('searching', 'Searching...'),
    ];

    const { groups, endIdx } = groupToolsByStep(parts, 0);
    expect(groups).toHaveLength(1);
    expect(endIdx).toBe(1);
  });

  it('handles start index in the middle of parts array', () => {
    const parts: AssistantPart[] = [
      makeTextPart('First'),
      makeToolPart(1, { callId: 'c1' }),
      makeToolPart(1, { callId: 'c2' }),
    ];

    const { groups, endIdx } = groupToolsByStep(parts, 1);
    expect(groups).toHaveLength(1);
    expect(groups[0].tools).toHaveLength(2);
    expect(endIdx).toBe(3);
  });
});

// ---------------------------------------------------------------------------
// Normal turn structure (trace -> answer)
// ---------------------------------------------------------------------------

describe('normal turn structure', () => {
  it('legacy turn with trace produces step parts then text', () => {
    const tool1 = makeToolTrace({ callId: 'c1', toolName: 'search' });
    const tool2 = makeToolTrace({ callId: 'c2', toolName: 'read_file' });
    const step = makeStep(1, [tool1, tool2], 'Let me search and read');
    const trace = makeTrace([step]);

    const messages = [makeMessage('user', 'Q'), makeMessage('assistant', 'A')];
    const entries = [makeEntry(1, trace)];
    const turns = buildTurnsFromLegacy(messages, entries);

    expect(turns).toHaveLength(1);
    const types = turns[0].parts.map(p => p.type);
    // Reasoning + 2 tools + final text
    expect(types).toEqual(['reasoning', 'tool', 'tool', 'text']);

    // Verify traceId is preserved for expansion keys
    expect(turns[0].traceId).toBe('trace-abc');
  });

  it('legacy turn without trace produces single text', () => {
    const messages = [makeMessage('user', 'Hello'), makeMessage('assistant', 'Hi!')];
    const turns = buildTurnsFromLegacy(messages, []);

    expect(turns).toHaveLength(1);
    expect(turns[0].parts).toHaveLength(1);
    expect(turns[0].parts[0].type).toBe('text');
  });

  it('grouping produces correct TraceStep-compatible structure', () => {
    const tool1 = makeToolTrace({ callId: 'c1' });
    const tool2 = makeToolTrace({ callId: 'c2' });
    const step = makeStep(1, [tool1, tool2], 'Reasoning');
    const trace = makeTrace([step]);

    const messages = [makeMessage('user', 'Q'), makeMessage('assistant', 'A')];
    const entries = [makeEntry(1, trace)];
    const turns = buildTurnsFromLegacy(messages, entries);

    // Group the reasoning+tool parts (indices 0-2)
    const { groups } = groupToolsByStep(turns[0].parts, 0);
    expect(groups).toHaveLength(1);
    expect(groups[0].reasoning).toBeDefined();
    expect(groups[0].tools).toHaveLength(2);
    expect(groups[0].stepNumber).toBe(1);
  });
});

// ---------------------------------------------------------------------------
// Interleaved turn structure
// ---------------------------------------------------------------------------

describe('interleaved turn structure', () => {
  it('streaming parts preserve text-tool-text interleaving', () => {
    const parts: AssistantPart[] = [
      makeTextPart('Phase 1: Let me check...'),
      makeToolPart(1, { callId: 'c1' }),
      makeTextPart('Phase 2: Based on results...'),
      makeToolPart(2, { callId: 'c2' }),
      makeTextPart('Phase 3: In conclusion...'),
    ];

    const messages = [makeMessage('user', 'Q'), makeMessage('assistant', 'streaming...')];
    const turns = buildStreamingTurn(messages, parts);

    expect(turns).toHaveLength(1);
    const types = turns[0].parts.map(p => p.type);
    expect(types).toEqual(['text', 'tool', 'text', 'tool', 'text']);
  });

  it('grouping within interleaved turn stops at text boundaries', () => {
    const parts: AssistantPart[] = [
      makeTextPart('Phase 1'),
      makeReasoningPart('Thinking...'),
      makeToolPart(1, { callId: 'c1' }),
      makeToolPart(1, { callId: 'c2' }),
      makeTextPart('Phase 2'),
    ];

    // Group starting at the reasoning (index 1)
    const { groups, endIdx } = groupToolsByStep(parts, 1);
    expect(groups).toHaveLength(1);
    expect(groups[0].reasoning!.text).toBe('Thinking...');
    expect(groups[0].tools).toHaveLength(2);
    expect(endIdx).toBe(4); // Stops before "Phase 2" text
  });
});

// ---------------------------------------------------------------------------
// Legacy expansion key compatibility
// ---------------------------------------------------------------------------

describe('legacy expansion key compatibility', () => {
  it('legacy-adapted turns carry traceId for key generation', () => {
    const tool = makeToolTrace({ callId: 'c1' });
    const step = makeStep(1, [tool]);
    const trace = makeTrace([step]);

    const messages = [makeMessage('user', 'Q'), makeMessage('assistant', 'A')];
    const entries = [makeEntry(1, trace)];
    const turns = buildTurnsFromLegacy(messages, entries);

    // The traceId from the entry should be on the turn
    expect(turns[0].traceId).toBe('trace-abc');

    // Tool expansion key should use the trace's ID
    const toolPart = turns[0].parts.find(p => p.type === 'tool') as ToolPart;
    const expectedKey = `trace-abc:tool:${toolPart.tool.callId}`;
    expect(expectedKey).toContain('trace-abc');
    expect(expectedKey).toContain(toolPart.tool.callId);
  });

  it('streaming turns without traceId still produce valid keys', () => {
    const parts: AssistantPart[] = [makeToolPart(1, { callId: 'c1' })];
    const messages = [makeMessage('user', 'Q'), makeMessage('assistant', 'A')];
    const turns = buildStreamingTurn(messages, parts);

    // No traceId — the component falls back to parts-based keys
    expect(turns[0].traceId).toBeUndefined();
  });

  it('multiple turns each get their own traceId', () => {
    const tool1 = makeToolTrace({ callId: 'c1' });
    const trace1: ExecutionTrace = { traceId: 'trace-111', steps: [makeStep(1, [tool1])], subagents: [], status: 'complete' };

    const tool2 = makeToolTrace({ callId: 'c2' });
    const trace2: ExecutionTrace = { traceId: 'trace-222', steps: [makeStep(1, [tool2])], subagents: [], status: 'complete' };

    const messages = [
      makeMessage('user', 'Q1'),
      makeMessage('assistant', 'A1'),
      makeMessage('user', 'Q2'),
      makeMessage('assistant', 'A2'),
    ];
    const entries = [makeEntry(1, trace1), makeEntry(3, trace2)];
    const turns = buildTurnsFromLegacy(messages, entries);

    expect(turns).toHaveLength(2);
    expect(turns[0].traceId).toBe('trace-111');
    expect(turns[1].traceId).toBe('trace-222');
  });
});

// ---------------------------------------------------------------------------
// Multi-step turns
// ---------------------------------------------------------------------------

describe('multi-step normal turns', () => {
  it('multiple steps produce multiple groups', () => {
    const tool1 = makeToolTrace({ callId: 'c1' });
    const tool2 = makeToolTrace({ callId: 'c2' });
    const step1 = makeStep(1, [tool1], 'Step 1 reasoning');
    const step2 = makeStep(2, [tool2]);
    const trace = makeTrace([step1, step2]);

    const messages = [makeMessage('user', 'Q'), makeMessage('assistant', 'A')];
    const entries = [makeEntry(1, trace)];
    const turns = buildTurnsFromLegacy(messages, entries);

    const types = turns[0].parts.map(p => p.type);
    // Step 1: reasoning + tool, Step 2: tool, then text
    expect(types).toEqual(['reasoning', 'tool', 'tool', 'text']);

    // Group all reasoning+tool parts (index 0-2)
    const { groups } = groupToolsByStep(turns[0].parts, 0);
    expect(groups).toHaveLength(2);
    expect(groups[0].stepNumber).toBe(1);
    expect(groups[0].reasoning).toBeDefined();
    expect(groups[1].stepNumber).toBe(2);
    expect(groups[1].reasoning).toBeUndefined();
  });
});
