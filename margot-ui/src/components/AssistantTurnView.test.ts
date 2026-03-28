/**
 * Renderer tests for ICF-003: AssistantTurnView logic.
 *
 * Tests the step grouping, synthetic TraceStep construction,
 * and turn structure for normal, interleaved, and persisted-parts turns.
 *
 * Note: These test the pure logic functions, not React rendering
 * (vitest runs in node environment without DOM).
 *
 * Ticket: ICF-005 / SHIM-003
 */

import { describe, it, expect } from 'vitest';
import { groupToolsByStep } from './AssistantTurnView';
import { buildTurnsFromMessages, buildStreamingTurn } from '../utils/turnAdapter';
import type { AssistantPart, TextPart, ReasoningPart, ToolPart, StatusPart } from '../types/parts';
import type { ToolTrace } from '../types/trace';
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
    expect(endIdx).toBe(1);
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
// Persisted turn structure (via persistedParts)
// ---------------------------------------------------------------------------

describe('normal turn structure', () => {
  it('turn with persistedParts preserves reasoning + tool + text ordering', () => {
    const persistedParts: AssistantPart[] = [
      makeReasoningPart('Let me search and read'),
      makeToolPart(1, { callId: 'c1' }),
      makeToolPart(1, { callId: 'c2' }),
      makeTextPart('A'),
    ];

    const messages = [
      makeMessage('user', 'Q'),
      { ...makeMessage('assistant', 'A'), persistedParts },
    ];
    const turns = buildTurnsFromMessages(messages);

    expect(turns).toHaveLength(1);
    const types = turns[0].parts.map(p => p.type);
    expect(types).toEqual(['reasoning', 'tool', 'tool', 'text']);
  });

  it('turn without persistedParts produces single text', () => {
    const messages = [makeMessage('user', 'Hello'), makeMessage('assistant', 'Hi!')];
    const turns = buildTurnsFromMessages(messages);

    expect(turns).toHaveLength(1);
    expect(turns[0].parts).toHaveLength(1);
    expect(turns[0].parts[0].type).toBe('text');
  });

  it('grouping produces correct step structure from persisted parts', () => {
    const persistedParts: AssistantPart[] = [
      makeReasoningPart('Reasoning'),
      makeToolPart(1, { callId: 'c1' }),
      makeToolPart(1, { callId: 'c2' }),
      makeTextPart('A'),
    ];

    const messages = [
      makeMessage('user', 'Q'),
      { ...makeMessage('assistant', 'A'), persistedParts },
    ];
    const turns = buildTurnsFromMessages(messages);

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

    const { groups, endIdx } = groupToolsByStep(parts, 1);
    expect(groups).toHaveLength(1);
    expect(groups[0].reasoning!.text).toBe('Thinking...');
    expect(groups[0].tools).toHaveLength(2);
    expect(endIdx).toBe(4);
  });
});

// ---------------------------------------------------------------------------
// Multi-step turns
// ---------------------------------------------------------------------------

describe('multi-step turns', () => {
  it('multiple steps produce multiple groups from persisted parts', () => {
    const persistedParts: AssistantPart[] = [
      makeReasoningPart('Step 1 reasoning'),
      makeToolPart(1, { callId: 'c1' }),
      makeToolPart(2, { callId: 'c2' }),
      makeTextPart('A'),
    ];

    const messages = [
      makeMessage('user', 'Q'),
      { ...makeMessage('assistant', 'A'), persistedParts },
    ];
    const turns = buildTurnsFromMessages(messages);

    const types = turns[0].parts.map(p => p.type);
    expect(types).toEqual(['reasoning', 'tool', 'tool', 'text']);

    // Group reasoning+tool parts (index 0-2)
    const { groups } = groupToolsByStep(turns[0].parts, 0);
    expect(groups).toHaveLength(2);
    expect(groups[0].stepNumber).toBe(1);
    expect(groups[0].reasoning).toBeDefined();
    expect(groups[1].stepNumber).toBe(2);
    expect(groups[1].reasoning).toBeUndefined();
  });
});
