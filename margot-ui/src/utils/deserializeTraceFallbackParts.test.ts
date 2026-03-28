import { describe, expect, it } from 'vitest';

import { deserializeTraceFallbackParts } from './deserializeTraceFallbackParts';

describe('deserializeTraceFallbackParts', () => {
  it('converts persisted trace steps into reasoning, tool, and text parts', () => {
    const parts = deserializeTraceFallbackParts(
      {
        steps: [
          {
            step: 1,
            reasoning: 'Need to search first.',
            toolCalls: [
              {
                callId: 'tc-1',
                toolName: 'search_web',
                displayName: 'Web Search',
                category: 'search',
                status: 'success',
                inputSummary: 'cats',
                outputSummary: 'Found results',
                durationMs: 120,
                startedAt: '2026-01-01T00:00:00Z',
              },
            ],
          },
        ],
      },
      'msg-1',
      'Here is the answer.',
    );

    expect(parts.map(part => part.type)).toEqual(['reasoning', 'tool', 'text']);
    expect(parts[0]).toMatchObject({
      type: 'reasoning',
      text: 'Need to search first.',
      source: 'coordinator',
    });
    expect(parts[1]).toMatchObject({
      type: 'tool',
      stepNumber: 1,
    });
    expect(parts[2]).toMatchObject({
      type: 'text',
      content: 'Here is the answer.',
    });
  });

  it('prefers provider reasoning when present', () => {
    const parts = deserializeTraceFallbackParts(
      {
        steps: [
          {
            step: 2,
            reasoning: 'Synthetic reasoning',
            providerReasoning: {
              text: 'Provider reasoning',
              details: [],
              isPartial: false,
              hasOpaque: true,
            },
            toolCalls: [],
          },
        ],
      },
      'msg-2',
      'Done.',
    );

    expect(parts[0]).toMatchObject({
      type: 'reasoning',
      text: 'Provider reasoning',
      source: 'provider',
    });
    if (parts[0].type === 'reasoning') {
      expect(parts[0].providerReasoning?.hasOpaque).toBe(true);
    }
  });

  it('collapses token-per-line reasoning into readable prose', () => {
    const parts = deserializeTraceFallbackParts(
      {
        steps: [
          {
            step: 1,
            providerReasoning: {
              text: 'First\nthe\nuser\nwants\nto\nupdate\na\ndocument\nwith\nnew\noil\nprices',
              details: [],
              isPartial: false,
            },
            toolCalls: [],
          },
        ],
      },
      'msg-4',
      'Done.',
    );

    expect(parts[0]).toMatchObject({
      type: 'reasoning',
      text: 'First the user wants to update a document with new oil prices',
    });
  });

  it('returns text-only part when no trace steps exist', () => {
    const parts = deserializeTraceFallbackParts({}, 'msg-3', 'Plain response');

    expect(parts).toEqual([
      {
        type: 'text',
        id: 'trace-msg-3-0',
        messageId: 'msg-3',
        content: 'Plain response',
      },
    ]);
  });
});
