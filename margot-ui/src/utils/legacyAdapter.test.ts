/**
 * Tests for legacyAdapter — converting old Message[] + ConversationTraceEntry[]
 * into the parts-first AssistantTurn[] model.
 *
 * Ticket: ICF-005
 */

import { describe, it, expect } from 'vitest';
import { buildTurnsFromLegacy, buildStreamingTurn } from './legacyAdapter';
import type { Message } from '../types';
import type { ConversationTraceEntry, ExecutionTrace, TraceStep, ToolTrace } from '../types/trace';

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function makeMessage(role: 'user' | 'assistant', content: string): Message {
  return { role, content, timestamp: new Date() };
}

function makeToolTrace(overrides: Partial<ToolTrace> = {}): ToolTrace {
  return {
    callId: 'call-1',
    toolName: 'search',
    displayName: 'Search',
    category: 'search',
    status: 'success',
    inputSummary: 'query',
    inputFull: { q: 'test' },
    outputSummary: 'Found results',
    outputFull: { results: [] },
    outputType: 'json',
    durationMs: 100,
    startedAt: new Date().toISOString(),
    completedAt: new Date().toISOString(),
    parallelGroup: null,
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

function makeTrace(steps: TraceStep[]): ExecutionTrace {
  return {
    traceId: 'trace-1',
    steps,
    subagents: [],
    status: 'complete',
  };
}

function makeEntry(anchorIndex: number, trace: ExecutionTrace): ConversationTraceEntry {
  return {
    traceId: trace.traceId,
    anchorMessageIndex: anchorIndex,
    trace,
  };
}

// ---------------------------------------------------------------------------
// buildTurnsFromLegacy
// ---------------------------------------------------------------------------

describe('buildTurnsFromLegacy', () => {
  it('returns empty array for no messages', () => {
    expect(buildTurnsFromLegacy([], [])).toEqual([]);
  });

  it('returns empty array for user-only messages', () => {
    const messages = [makeMessage('user', 'Hello')];
    expect(buildTurnsFromLegacy(messages, [])).toEqual([]);
  });

  it('creates single TextPart for assistant message with no trace', () => {
    const messages = [
      makeMessage('user', 'Hello'),
      makeMessage('assistant', 'Hi there!'),
    ];
    const turns = buildTurnsFromLegacy(messages, []);

    expect(turns).toHaveLength(1);
    expect(turns[0].parts).toHaveLength(1);
    expect(turns[0].parts[0]).toMatchObject({
      type: 'text',
      content: 'Hi there!',
    });
    expect(turns[0].userMessageIndex).toBe(0);
    expect(turns[0].assistantMessageIndex).toBe(1);
  });

  it('decomposes trace into ReasoningPart + ToolPart entries before TextPart', () => {
    const tool = makeToolTrace({ callId: 'c1' });
    const step = makeStep(1, [tool], 'I should search for this');
    const trace = makeTrace([step]);

    const messages = [
      makeMessage('user', 'Find info'),
      makeMessage('assistant', 'Here are the results.'),
    ];
    const entries = [makeEntry(1, trace)];
    const turns = buildTurnsFromLegacy(messages, entries);

    expect(turns).toHaveLength(1);
    const partTypes = turns[0].parts.map(p => p.type);
    expect(partTypes).toEqual(['reasoning', 'tool', 'text']);

    // Verify reasoning content
    if (turns[0].parts[0].type === 'reasoning') {
      expect(turns[0].parts[0].text).toBe('I should search for this');
      expect(turns[0].parts[0].source).toBe('coordinator');
    }

    // Verify tool content
    if (turns[0].parts[1].type === 'tool') {
      expect(turns[0].parts[1].tool.callId).toBe('c1');
      expect(turns[0].parts[1].stepNumber).toBe(1);
    }

    // Verify text content
    if (turns[0].parts[2].type === 'text') {
      expect(turns[0].parts[2].content).toBe('Here are the results.');
    }
  });

  it('handles traces anchored to user message index', () => {
    const tool = makeToolTrace();
    const step = makeStep(1, [tool]);
    const trace = makeTrace([step]);

    const messages = [
      makeMessage('user', 'Query'),
      makeMessage('assistant', 'Answer'),
    ];
    // Anchor to user message (index 0) instead of assistant (index 1)
    const entries = [makeEntry(0, trace)];
    const turns = buildTurnsFromLegacy(messages, entries);

    expect(turns).toHaveLength(1);
    const partTypes = turns[0].parts.map(p => p.type);
    expect(partTypes).toEqual(['tool', 'text']);
  });

  it('handles multiple steps with multiple tools', () => {
    const tool1 = makeToolTrace({ callId: 'c1', toolName: 'search' });
    const tool2 = makeToolTrace({ callId: 'c2', toolName: 'read_file' });
    const tool3 = makeToolTrace({ callId: 'c3', toolName: 'write_file' });

    const step1 = makeStep(1, [tool1, tool2], 'Step 1 reasoning');
    const step2 = makeStep(2, [tool3]);
    const trace = makeTrace([step1, step2]);

    const messages = [
      makeMessage('user', 'Do complex work'),
      makeMessage('assistant', 'Done.'),
    ];
    const entries = [makeEntry(1, trace)];
    const turns = buildTurnsFromLegacy(messages, entries);

    expect(turns).toHaveLength(1);
    const partTypes = turns[0].parts.map(p => p.type);
    // step1: reasoning + 2 tools, step2: 1 tool, then text
    expect(partTypes).toEqual(['reasoning', 'tool', 'tool', 'tool', 'text']);

    // Verify step numbers
    if (turns[0].parts[1].type === 'tool') expect(turns[0].parts[1].stepNumber).toBe(1);
    if (turns[0].parts[2].type === 'tool') expect(turns[0].parts[2].stepNumber).toBe(1);
    if (turns[0].parts[3].type === 'tool') expect(turns[0].parts[3].stepNumber).toBe(2);
  });

  it('handles multiple turns', () => {
    const messages = [
      makeMessage('user', 'First question'),
      makeMessage('assistant', 'First answer'),
      makeMessage('user', 'Second question'),
      makeMessage('assistant', 'Second answer'),
    ];
    const turns = buildTurnsFromLegacy(messages, []);

    expect(turns).toHaveLength(2);
    expect(turns[0].userMessageIndex).toBe(0);
    expect(turns[0].assistantMessageIndex).toBe(1);
    expect(turns[1].userMessageIndex).toBe(2);
    expect(turns[1].assistantMessageIndex).toBe(3);
  });

  it('skips optimistic placeholder steps', () => {
    const tool = makeToolTrace();
    const realStep = makeStep(1, [tool]);
    const optimisticStep: TraceStep = {
      ...makeStep(2, []),
      optimistic: true,
    };
    const trace = makeTrace([realStep, optimisticStep]);

    const messages = [
      makeMessage('user', 'Query'),
      makeMessage('assistant', 'Answer'),
    ];
    const entries = [makeEntry(1, trace)];
    const turns = buildTurnsFromLegacy(messages, entries);

    // Should only have the real step's tool + text, not the optimistic step
    const partTypes = turns[0].parts.map(p => p.type);
    expect(partTypes).toEqual(['tool', 'text']);
  });

  it('never includes StatusPart', () => {
    const messages = [
      makeMessage('user', 'Q'),
      makeMessage('assistant', 'A'),
    ];
    const turns = buildTurnsFromLegacy(messages, []);

    for (const turn of turns) {
      for (const part of turn.parts) {
        expect(part.type).not.toBe('status');
      }
    }
  });

  it('includes provider reasoning with providerReasoning state', () => {
    const step: TraceStep = {
      step: 1,
      toolCalls: [],
      status: 'complete',
      startedAt: new Date().toISOString(),
      providerReasoning: {
        text: 'Deep thinking...',
        displayText: 'Thinking about the problem',
        details: [],
        isPartial: false,
        unlocked: true,
      },
    };
    const trace = makeTrace([step]);
    const messages = [
      makeMessage('user', 'Q'),
      makeMessage('assistant', 'A'),
    ];
    const entries = [makeEntry(1, trace)];
    const turns = buildTurnsFromLegacy(messages, entries);

    const partTypes = turns[0].parts.map(p => p.type);
    expect(partTypes).toEqual(['reasoning', 'text']);

    if (turns[0].parts[0].type === 'reasoning') {
      expect(turns[0].parts[0].source).toBe('provider');
      expect(turns[0].parts[0].text).toBe('Thinking about the problem');
      expect(turns[0].parts[0].providerReasoning).toBeDefined();
    }
  });
});

// ---------------------------------------------------------------------------
// buildStreamingTurn
// ---------------------------------------------------------------------------

describe('buildStreamingTurn', () => {
  it('returns empty for no messages', () => {
    expect(buildStreamingTurn([], [])).toEqual([]);
  });

  it('returns empty if last message is not assistant', () => {
    const messages = [makeMessage('user', 'Hello')];
    expect(buildStreamingTurn(messages, [])).toEqual([]);
  });

  it('wraps activeParts into an AssistantTurn', () => {
    const messages = [
      makeMessage('user', 'Q'),
      makeMessage('assistant', 'Streaming...'),
    ];
    const parts = [
      { type: 'text' as const, id: 'p-0', messageId: 'msg', content: 'Streaming...' },
    ];
    const turns = buildStreamingTurn(messages, parts);

    expect(turns).toHaveLength(1);
    expect(turns[0].userMessageIndex).toBe(0);
    expect(turns[0].assistantMessageIndex).toBe(1);
    expect(turns[0].parts).toBe(parts);
  });
});
