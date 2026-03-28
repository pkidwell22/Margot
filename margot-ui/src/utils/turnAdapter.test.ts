/**
 * Tests for the turn adapter — converting Message[] into AssistantTurn[].
 *
 * Completed turns use persistedParts (from metadata.parts).
 * Live streaming turns use buildStreamingTurn with active parts.
 *
 * Ticket: SHIM-003
 */

import { describe, it, expect } from 'vitest';
import { buildTurnsFromMessages, buildStreamingTurn } from './turnAdapter';
import type { Message } from '../types';
import type { ToolTrace } from '../types/trace';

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

// ---------------------------------------------------------------------------
// buildTurnsFromMessages
// ---------------------------------------------------------------------------

describe('buildTurnsFromMessages', () => {
  it('returns empty array for no messages', () => {
    expect(buildTurnsFromMessages([])).toEqual([]);
  });

  it('returns empty array for user-only messages', () => {
    const messages = [makeMessage('user', 'Hello')];
    expect(buildTurnsFromMessages(messages)).toEqual([]);
  });

  it('creates single TextPart for assistant message without persistedParts', () => {
    const messages = [
      makeMessage('user', 'Hello'),
      makeMessage('assistant', 'Hi there!'),
    ];
    const turns = buildTurnsFromMessages(messages);

    expect(turns).toHaveLength(1);
    expect(turns[0].parts).toHaveLength(1);
    expect(turns[0].parts[0]).toMatchObject({
      type: 'text',
      content: 'Hi there!',
    });
    expect(turns[0].userMessageIndex).toBe(0);
    expect(turns[0].assistantMessageIndex).toBe(1);
  });

  it('uses persistedParts when present', () => {
    const persistedParts = [
      { type: 'reasoning' as const, id: 'p-0', messageId: 'msg-1', text: 'Thinking...', source: 'coordinator' as const },
      { type: 'tool' as const, id: 'p-1', messageId: 'msg-1', tool: makeToolTrace({ callId: 'c1' }), stepNumber: 1 },
      { type: 'text' as const, id: 'p-2', messageId: 'msg-1', content: 'Result text.' },
    ];

    const messages = [
      makeMessage('user', 'Query'),
      { ...makeMessage('assistant', 'Result text.'), persistedParts },
    ];
    const turns = buildTurnsFromMessages(messages);

    expect(turns).toHaveLength(1);
    expect(turns[0].parts).toBe(persistedParts);
    expect(turns[0].parts).toHaveLength(3);
  });

  it('falls back to text part when persistedParts is empty array', () => {
    const messages = [
      makeMessage('user', 'Query'),
      { ...makeMessage('assistant', 'Answer'), persistedParts: [] },
    ];
    const turns = buildTurnsFromMessages(messages);

    expect(turns).toHaveLength(1);
    expect(turns[0].parts).toHaveLength(1);
    expect(turns[0].parts[0].type).toBe('text');
  });

  it('handles multiple turns', () => {
    const messages = [
      makeMessage('user', 'First question'),
      makeMessage('assistant', 'First answer'),
      makeMessage('user', 'Second question'),
      makeMessage('assistant', 'Second answer'),
    ];
    const turns = buildTurnsFromMessages(messages);

    expect(turns).toHaveLength(2);
    expect(turns[0].userMessageIndex).toBe(0);
    expect(turns[0].assistantMessageIndex).toBe(1);
    expect(turns[1].userMessageIndex).toBe(2);
    expect(turns[1].assistantMessageIndex).toBe(3);
  });

  it('handles mixed: some messages with persistedParts, some without', () => {
    const persistedParts = [
      { type: 'reasoning' as const, id: 'p-0', messageId: 'msg-3', text: 'New reasoning', source: 'coordinator' as const },
      { type: 'text' as const, id: 'p-1', messageId: 'msg-3', content: 'New answer' },
    ];

    const messages = [
      makeMessage('user', 'Old question'),
      makeMessage('assistant', 'Old answer'),         // no persistedParts → text fallback
      makeMessage('user', 'New question'),
      { ...makeMessage('assistant', 'New answer'), persistedParts },  // has parts
    ];
    const turns = buildTurnsFromMessages(messages);

    expect(turns).toHaveLength(2);

    // First turn: text-only fallback
    expect(turns[0].parts).toHaveLength(1);
    expect(turns[0].parts[0].type).toBe('text');

    // Second turn: persisted parts path
    expect(turns[1].parts).toBe(persistedParts);
    expect(turns[1].parts).toHaveLength(2);
  });

  it('preserves turn metadata', () => {
    const persistedParts = [
      { type: 'text' as const, id: 'p-0', messageId: 'msg-1', content: 'Answer' },
    ];

    const messages = [
      makeMessage('user', 'Question'),
      { ...makeMessage('assistant', 'Answer'), persistedParts },
    ];
    const turns = buildTurnsFromMessages(messages);

    expect(turns[0].turnId).toBe('turn-1');
    expect(turns[0].userMessageIndex).toBe(0);
    expect(turns[0].assistantMessageIndex).toBe(1);
    expect(turns[0].message.content).toBe('Answer');
  });

  it('never includes StatusPart', () => {
    const messages = [
      makeMessage('user', 'Q'),
      makeMessage('assistant', 'A'),
    ];
    const turns = buildTurnsFromMessages(messages);

    for (const turn of turns) {
      for (const part of turn.parts) {
        expect(part.type).not.toBe('status');
      }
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
