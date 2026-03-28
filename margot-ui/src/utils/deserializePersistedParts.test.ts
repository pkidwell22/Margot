/**
 * Tests for deserializePersistedParts — converting backend metadata.parts
 * JSON into typed AssistantPart[].
 *
 * Ticket: CONV-001 / TRACE-001
 */

import { describe, it, expect } from 'vitest';
import { deserializePersistedParts } from './deserializePersistedParts';

describe('deserializePersistedParts', () => {
  it('returns empty array for empty input', () => {
    expect(deserializePersistedParts([], 'msg-0')).toEqual([]);
  });

  it('deserializes a text part', () => {
    const raw = [{ type: 'text', content: 'Hello world' }];
    const parts = deserializePersistedParts(raw, 'msg-1');

    expect(parts).toHaveLength(1);
    expect(parts[0]).toMatchObject({
      type: 'text',
      messageId: 'msg-1',
      content: 'Hello world',
    });
    expect(parts[0].id).toBe('parts-msg-1-0');
  });

  it('deserializes coordinator reasoning', () => {
    const raw = [
      { type: 'reasoning', text: 'Let me search for that.', source: 'coordinator', step: 1 },
    ];
    const parts = deserializePersistedParts(raw, 'msg-2');

    expect(parts).toHaveLength(1);
    expect(parts[0]).toMatchObject({
      type: 'reasoning',
      text: 'Let me search for that.',
      source: 'coordinator',
      messageId: 'msg-2',
    });
    // Coordinator reasoning should not have providerReasoning state
    if (parts[0].type === 'reasoning') {
      expect(parts[0].providerReasoning).toBeUndefined();
    }
  });

  it('deserializes provider reasoning with ProviderReasoningState', () => {
    const raw = [
      { type: 'reasoning', text: 'Deep thinking about the problem.', source: 'provider', step: 1, hasOpaque: true },
    ];
    const parts = deserializePersistedParts(raw, 'msg-3');

    expect(parts).toHaveLength(1);
    if (parts[0].type === 'reasoning') {
      expect(parts[0].source).toBe('provider');
      expect(parts[0].text).toBe('Deep thinking about the problem.');
      expect(parts[0].providerReasoning).toBeDefined();
      expect(parts[0].providerReasoning?.hasOpaque).toBe(true);
      expect(parts[0].providerReasoning?.unlocked).toBe(true);
      expect(parts[0].providerReasoning?.isPartial).toBe(false);
    }
  });

  it('deserializes a tool part with full metadata', () => {
    const raw = [
      {
        type: 'tool',
        callId: 'tc_abc',
        toolName: 'search_web',
        displayName: 'Web Search',
        category: 'search',
        status: 'success',
        inputSummary: 'Searching: "test"',
        outputSummary: 'Found 5 results',
        outputType: 'json',
        durationMs: 1200,
        step: 1,
      },
    ];
    const parts = deserializePersistedParts(raw, 'msg-4');

    expect(parts).toHaveLength(1);
    if (parts[0].type === 'tool') {
      expect(parts[0].stepNumber).toBe(1);
      expect(parts[0].tool.callId).toBe('tc_abc');
      expect(parts[0].tool.toolName).toBe('search_web');
      expect(parts[0].tool.displayName).toBe('Web Search');
      expect(parts[0].tool.category).toBe('search');
      expect(parts[0].tool.status).toBe('success');
      expect(parts[0].tool.inputSummary).toBe('Searching: "test"');
      expect(parts[0].tool.outputSummary).toBe('Found 5 results');
      expect(parts[0].tool.outputType).toBe('json');
      expect(parts[0].tool.durationMs).toBe(1200);
      // inputFull defaults to empty object
      expect(parts[0].tool.inputFull).toEqual({});
    }
  });

  it('deserializes a tool error part', () => {
    const raw = [
      {
        type: 'tool',
        callId: 'tc_err',
        toolName: 'read_file',
        displayName: 'Read File',
        category: 'file',
        status: 'error',
        inputSummary: '/tmp/missing.txt',
        error: 'File not found',
        errorType: 'not_found',
        durationMs: 10,
        step: 1,
      },
    ];
    const parts = deserializePersistedParts(raw, 'msg-5');

    if (parts[0].type === 'tool') {
      expect(parts[0].tool.status).toBe('error');
      expect(parts[0].tool.error).toBe('File not found');
      expect(parts[0].tool.errorType).toBe('not_found');
    }
  });

  it('preserves interleaved ordering', () => {
    const raw = [
      { type: 'reasoning', text: 'Step 1 reasoning', source: 'coordinator', step: 1 },
      { type: 'tool', callId: 'tc1', toolName: 'search', displayName: 'Search', category: 'search', status: 'success', inputSummary: 'q', step: 1 },
      { type: 'text', content: 'Middle text.' },
      { type: 'reasoning', text: 'Step 2 reasoning', source: 'coordinator', step: 2 },
      { type: 'tool', callId: 'tc2', toolName: 'read', displayName: 'Read', category: 'file', status: 'success', inputSummary: 'f', step: 2 },
      { type: 'text', content: 'Final text.' },
    ];
    const parts = deserializePersistedParts(raw, 'msg-6');

    expect(parts).toHaveLength(6);
    const types = parts.map(p => p.type);
    expect(types).toEqual(['reasoning', 'tool', 'text', 'reasoning', 'tool', 'text']);
  });

  it('generates stable sequential IDs', () => {
    const raw = [
      { type: 'text', content: 'A' },
      { type: 'reasoning', text: 'B', source: 'coordinator', step: 1 },
      { type: 'text', content: 'C' },
    ];
    const parts = deserializePersistedParts(raw, 'msg-7');

    expect(parts[0].id).toBe('parts-msg-7-0');
    expect(parts[1].id).toBe('parts-msg-7-1');
    expect(parts[2].id).toBe('parts-msg-7-2');
  });

  it('skips unknown part types gracefully', () => {
    const raw = [
      { type: 'text', content: 'Before' },
      { type: 'future_type', data: 'something' },
      { type: 'text', content: 'After' },
    ];
    const parts = deserializePersistedParts(raw, 'msg-8');

    expect(parts).toHaveLength(2);
    expect(parts[0].type).toBe('text');
    expect(parts[1].type).toBe('text');
  });

  it('skips null/undefined entries', () => {
    const raw = [null, undefined, { type: 'text', content: 'Valid' }];
    const parts = deserializePersistedParts(raw as any[], 'msg-9');

    expect(parts).toHaveLength(1);
    expect(parts[0].type).toBe('text');
  });

  it('handles text-only persisted parts (no tools/reasoning)', () => {
    const raw = [{ type: 'text', content: 'Simple response with no tools.' }];
    const parts = deserializePersistedParts(raw, 'msg-10');

    expect(parts).toHaveLength(1);
    expect(parts[0]).toMatchObject({
      type: 'text',
      content: 'Simple response with no tools.',
    });
  });

  it('handles missing optional tool fields', () => {
    const raw = [
      {
        type: 'tool',
        callId: 'tc_min',
        toolName: 'custom_tool',
        status: 'success',
        step: 1,
      },
    ];
    const parts = deserializePersistedParts(raw, 'msg-11');

    if (parts[0].type === 'tool') {
      expect(parts[0].tool.displayName).toBe('custom_tool'); // falls back to toolName
      expect(parts[0].tool.category).toBe('tool'); // default
      expect(parts[0].tool.inputSummary).toBe('');
      expect(parts[0].tool.outputSummary).toBeUndefined();
      expect(parts[0].tool.durationMs).toBeUndefined();
    }
  });

  it('preserves whitespace in text content exactly', () => {
    const raw = [{ type: 'text', content: '\n\nHere is the answer.\n' }];
    const parts = deserializePersistedParts(raw, 'msg-12');

    if (parts[0].type === 'text') {
      expect(parts[0].content).toBe('\n\nHere is the answer.\n');
    }
  });
});
