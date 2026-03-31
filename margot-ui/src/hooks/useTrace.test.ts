import { describe, expect, it } from 'vitest';
import { finalizeExecutionTrace } from './useTrace';
import type { ExecutionTrace } from '../types/trace';

function makeTrace(): ExecutionTrace {
  return {
    traceId: 'trace-1',
    status: 'running',
    steps: [
      {
        step: 1,
        reasoning: 'Checking evidence',
        toolCalls: [
          {
            callId: 'call-1',
            toolName: 'search_web',
            displayName: 'Web Search',
            category: 'search',
            status: 'running',
            inputSummary: 'query: oil',
            inputFull: { query: 'oil' },
            startedAt: '2026-03-22T22:59:00.000Z',
          },
        ],
        status: 'running',
        startedAt: '2026-03-22T22:59:00.000Z',
      },
    ],
    subagents: [],
  };
}

describe('finalizeExecutionTrace', () => {
  it('marks running tools successful on normal completion', () => {
    const finalized = finalizeExecutionTrace(makeTrace(), 'complete', '2026-03-22T23:00:00.000Z');

    expect(finalized.status).toBe('complete');
    expect(finalized.steps[0].status).toBe('complete');
    expect(finalized.steps[0].toolCalls[0].status).toBe('success');
    expect(finalized.steps[0].toolCalls[0].completedAt).toBe('2026-03-22T23:00:00.000Z');
  });

  it('marks running tools errored on failed completion', () => {
    const finalized = finalizeExecutionTrace(makeTrace(), 'error', '2026-03-22T23:00:00.000Z');

    expect(finalized.status).toBe('complete');
    expect(finalized.steps[0].toolCalls[0].status).toBe('error');
    expect(finalized.steps[0].toolCalls[0].error).toBe('Stream ended before tool completed');
  });
});
