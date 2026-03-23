/**
 * Tests for partsBuilder — streaming ingestion into ordered parts.
 *
 * Ticket: ICF-005
 */

import { describe, it, expect } from 'vitest';
import {
  createPartsBuilder,
  ingestTextChunk,
  ingestTraceEvent,
  ingestStatusEvent,
  clearTrailingStatus,
  finalizeParts,
  snapshotParts,
} from './partsBuilder';
import type { TraceEvent, ExecutionTrace } from '../types/trace';

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function makeTraceEvent(
  eventType: TraceEvent['event'],
  data: Record<string, any> = {},
): TraceEvent {
  return {
    type: 'trace',
    trace_id: 'trace-1',
    event: eventType,
    data,
    timestamp: new Date().toISOString(),
  };
}

function makeTraceRef(trace: ExecutionTrace | null = null) {
  return { current: trace };
}

// ---------------------------------------------------------------------------
// Text ingestion
// ---------------------------------------------------------------------------

describe('ingestTextChunk', () => {
  it('creates a new TextPart on first chunk', () => {
    const builder = createPartsBuilder('msg-1');
    ingestTextChunk(builder, 'Hello');

    expect(builder.parts).toHaveLength(1);
    expect(builder.parts[0]).toMatchObject({
      type: 'text',
      content: 'Hello',
      messageId: 'msg-1',
    });
  });

  it('appends consecutive text chunks to the same TextPart', () => {
    const builder = createPartsBuilder('msg-1');
    ingestTextChunk(builder, 'Hello ');
    ingestTextChunk(builder, 'world');

    expect(builder.parts).toHaveLength(1);
    expect(builder.parts[0]).toMatchObject({
      type: 'text',
      content: 'Hello world',
    });
  });

  it('creates a NEW TextPart after a non-text part (interleaving fix)', () => {
    const builder = createPartsBuilder('msg-1');
    ingestTextChunk(builder, 'First phase');

    // Simulate a tool arriving
    ingestTraceEvent(builder, makeTraceEvent('tool_start', {
      call_id: 'c1',
      tool_name: 'search',
      display_name: 'Search',
      category: 'search',
      input_summary: 'query',
      input_full: { q: 'test' },
    }));

    ingestTextChunk(builder, 'Second phase');

    expect(builder.parts).toHaveLength(3);
    expect(builder.parts[0]).toMatchObject({ type: 'text', content: 'First phase' });
    expect(builder.parts[1]).toMatchObject({ type: 'tool' });
    expect(builder.parts[2]).toMatchObject({ type: 'text', content: 'Second phase' });
  });

  it('creates a NEW TextPart after reasoning', () => {
    const builder = createPartsBuilder('msg-1');

    ingestTraceEvent(builder, makeTraceEvent('reasoning', { text: 'thinking...' }));
    ingestTextChunk(builder, 'Answer');

    expect(builder.parts).toHaveLength(2);
    expect(builder.parts[0]).toMatchObject({ type: 'reasoning' });
    expect(builder.parts[1]).toMatchObject({ type: 'text', content: 'Answer' });
  });

  it('ignores empty chunks', () => {
    const builder = createPartsBuilder('msg-1');
    ingestTextChunk(builder, '');

    expect(builder.parts).toHaveLength(0);
  });
});

// ---------------------------------------------------------------------------
// Trace event ingestion
// ---------------------------------------------------------------------------

describe('ingestTraceEvent', () => {
  it('step_start records step number but emits no part', () => {
    const builder = createPartsBuilder('msg-1');
    ingestTraceEvent(builder, makeTraceEvent('step_start', { step: 1 }));

    expect(builder.parts).toHaveLength(0);
    expect(builder.currentStepNumber).toBe(1);
  });

  it('step_complete emits no part', () => {
    const builder = createPartsBuilder('msg-1');
    ingestTraceEvent(builder, makeTraceEvent('step_complete', { step: 1, has_more: true }));

    expect(builder.parts).toHaveLength(0);
  });

  it('reasoning creates a ReasoningPart', () => {
    const builder = createPartsBuilder('msg-1');
    ingestTraceEvent(builder, makeTraceEvent('reasoning', { text: 'I should search...', is_partial: true }));

    expect(builder.parts).toHaveLength(1);
    expect(builder.parts[0]).toMatchObject({
      type: 'reasoning',
      text: 'I should search...',
      source: 'coordinator',
    });
  });

  it('consecutive reasoning appends to the same part', () => {
    const builder = createPartsBuilder('msg-1');
    ingestTraceEvent(builder, makeTraceEvent('reasoning', { text: 'part 1 ' }));
    ingestTraceEvent(builder, makeTraceEvent('reasoning', { text: 'part 2' }));

    expect(builder.parts).toHaveLength(1);
    expect(builder.parts[0]).toMatchObject({
      type: 'reasoning',
      text: 'part 1 part 2',
      source: 'coordinator',
    });
  });

  it('provider_reasoning creates a separate part from coordinator reasoning', () => {
    const builder = createPartsBuilder('msg-1');
    ingestTraceEvent(builder, makeTraceEvent('reasoning', { text: 'coordinator' }));
    ingestTraceEvent(builder, makeTraceEvent('provider_reasoning', { text: 'provider' }));

    expect(builder.parts).toHaveLength(2);
    expect(builder.parts[0]).toMatchObject({ type: 'reasoning', source: 'coordinator' });
    expect(builder.parts[1]).toMatchObject({ type: 'reasoning', source: 'provider' });
  });

  it('tool_start creates a ToolPart from raw event data', () => {
    const builder = createPartsBuilder('msg-1');
    ingestTraceEvent(builder, makeTraceEvent('step_start', { step: 1 }));
    ingestTraceEvent(builder, makeTraceEvent('tool_start', {
      call_id: 'call-1',
      tool_name: 'gmail_search',
      display_name: 'Gmail Search',
      category: 'email',
      input_summary: 'query: test',
      input_full: { query: 'test' },
    }));

    expect(builder.parts).toHaveLength(1);
    const part = builder.parts[0];
    expect(part).toMatchObject({
      type: 'tool',
      stepNumber: 1,
    });
    if (part.type === 'tool') {
      expect(part.tool.callId).toBe('call-1');
      expect(part.tool.toolName).toBe('gmail_search');
      expect(part.tool.displayName).toBe('Gmail Search');
      expect(part.tool.category).toBe('email');
      expect(part.tool.status).toBe('running');
    }
  });

  it('tool_complete updates existing ToolPart', () => {
    const builder = createPartsBuilder('msg-1');
    ingestTraceEvent(builder, makeTraceEvent('tool_start', {
      call_id: 'call-1',
      tool_name: 'search',
      display_name: 'Search',
      category: 'search',
      input_summary: 'q',
      input_full: {},
    }));
    ingestTraceEvent(builder, makeTraceEvent('tool_complete', {
      call_id: 'call-1',
      output_summary: 'Found 5 results',
      output_full: { results: [] },
      output_type: 'json',
      duration_ms: 150,
    }));

    expect(builder.parts).toHaveLength(1);
    if (builder.parts[0].type === 'tool') {
      expect(builder.parts[0].tool.status).toBe('success');
      expect(builder.parts[0].tool.outputSummary).toBe('Found 5 results');
      expect(builder.parts[0].tool.durationMs).toBe(150);
    }
  });

  it('tool_error updates existing ToolPart with error status', () => {
    const builder = createPartsBuilder('msg-1');
    ingestTraceEvent(builder, makeTraceEvent('tool_start', {
      call_id: 'call-2',
      tool_name: 'read_file',
      display_name: 'Read File',
      category: 'file',
      input_summary: 'path',
      input_full: {},
    }));
    ingestTraceEvent(builder, makeTraceEvent('tool_error', {
      call_id: 'call-2',
      error: 'File not found',
      error_type: 'NotFoundError',
      duration_ms: 10,
    }));

    expect(builder.parts).toHaveLength(1);
    if (builder.parts[0].type === 'tool') {
      expect(builder.parts[0].tool.status).toBe('error');
      expect(builder.parts[0].tool.error).toBe('File not found');
    }
  });

  it('tool_start enriches from traceRef when available', () => {
    const builder = createPartsBuilder('msg-1');
    const trace: ExecutionTrace = {
      traceId: 'trace-1',
      steps: [{
        step: 1,
        toolCalls: [{
          callId: 'call-1',
          toolName: 'search',
          displayName: 'Web Search',
          category: 'search',
          status: 'running',
          inputSummary: 'enriched summary',
          inputFull: { enriched: true },
          startedAt: new Date().toISOString(),
          parallelGroup: null,
        }],
        status: 'running',
        startedAt: new Date().toISOString(),
      }],
      subagents: [],
      status: 'running',
    };

    ingestTraceEvent(
      builder,
      makeTraceEvent('tool_start', {
        call_id: 'call-1',
        tool_name: 'search',
        display_name: 'Search',
        category: 'search',
        input_summary: 'basic',
        input_full: {},
      }),
      makeTraceRef(trace),
    );

    expect(builder.parts).toHaveLength(1);
    if (builder.parts[0].type === 'tool') {
      // Should have enriched displayName from traceRef
      expect(builder.parts[0].tool.displayName).toBe('Web Search');
      expect(builder.parts[0].tool.inputSummary).toBe('enriched summary');
    }
  });
});

// ---------------------------------------------------------------------------
// Status ingestion
// ---------------------------------------------------------------------------

describe('ingestStatusEvent', () => {
  it('creates a StatusPart', () => {
    const builder = createPartsBuilder('msg-1');
    ingestStatusEvent(builder, 'tool_call', 'Using Search...');

    expect(builder.parts).toHaveLength(1);
    expect(builder.parts[0]).toMatchObject({
      type: 'status',
      status: 'tool_call',
      detail: 'Using Search...',
    });
  });

  it('replaces an existing trailing StatusPart', () => {
    const builder = createPartsBuilder('msg-1');
    ingestStatusEvent(builder, 'tool_call', 'Using Search...');
    ingestStatusEvent(builder, 'tool_call', 'Using Gmail...');

    expect(builder.parts).toHaveLength(1);
    expect(builder.parts[0]).toMatchObject({
      type: 'status',
      detail: 'Using Gmail...',
    });
  });

  it('drops trailing status once real trace work begins', () => {
    const builder = createPartsBuilder('msg-1');
    ingestStatusEvent(builder, 'tool_call', 'Using Web Search...');

    ingestTraceEvent(builder, makeTraceEvent('tool_start', {
      call_id: 'c1', tool_name: 'search_web', display_name: 'Web Search',
      category: 'search', input_summary: 'query: prices', input_full: { query: 'prices' },
    }));

    expect(builder.parts).toHaveLength(1);
    expect(builder.parts[0]).toMatchObject({ type: 'tool' });
  });
});

describe('clearTrailingStatus', () => {
  it('removes trailing StatusPart', () => {
    const builder = createPartsBuilder('msg-1');
    ingestStatusEvent(builder, 'tool_call', 'Using Search...');
    clearTrailingStatus(builder);

    expect(builder.parts).toHaveLength(0);
  });

  it('does nothing if last part is not status', () => {
    const builder = createPartsBuilder('msg-1');
    ingestTextChunk(builder, 'Hello');
    clearTrailingStatus(builder);

    expect(builder.parts).toHaveLength(1);
    expect(builder.parts[0]).toMatchObject({ type: 'text' });
  });
});

describe('finalizeParts', () => {
  it('marks running reasoning and tools complete when stream finishes normally', () => {
    const builder = createPartsBuilder('msg-1');
    ingestTraceEvent(builder, makeTraceEvent('step_start', { step: 1 }));
    ingestTraceEvent(builder, makeTraceEvent('reasoning', { text: 'Thinking...' }));
    ingestTraceEvent(builder, makeTraceEvent('tool_start', {
      call_id: 'c1', tool_name: 'search_web', display_name: 'Web Search',
      category: 'search', input_summary: 'query: oil prices', input_full: { query: 'oil prices' },
    }));

    finalizeParts(builder, null, 'complete', '2026-03-22T23:00:00.000Z');

    expect(builder.parts.map((part) => part.type)).toEqual(['reasoning', 'tool']);
    expect(builder.activeToolParts.size).toBe(0);
    if (builder.parts[0].type === 'reasoning') {
      expect(builder.parts[0].running).toBe(false);
    }
    if (builder.parts[1].type === 'tool') {
      expect(builder.parts[1].tool.status).toBe('success');
      expect(builder.parts[1].tool.completedAt).toBe('2026-03-22T23:00:00.000Z');
    }
  });

  it('marks running tools errored when stream fails', () => {
    const builder = createPartsBuilder('msg-1');
    ingestTraceEvent(builder, makeTraceEvent('step_start', { step: 1 }));
    ingestTraceEvent(builder, makeTraceEvent('tool_start', {
      call_id: 'c1', tool_name: 'search_web', display_name: 'Web Search',
      category: 'search', input_summary: 'query: oil prices', input_full: { query: 'oil prices' },
    }));

    finalizeParts(builder, null, 'error', '2026-03-22T23:00:00.000Z');

    if (builder.parts[0].type === 'tool') {
      expect(builder.parts[0].tool.status).toBe('error');
      expect(builder.parts[0].tool.error).toBe('Stream ended before tool completed');
    }
  });
});

// ---------------------------------------------------------------------------
// Snapshot
// ---------------------------------------------------------------------------

describe('snapshotParts', () => {
  it('returns a shallow copy', () => {
    const builder = createPartsBuilder('msg-1');
    ingestTextChunk(builder, 'Hello');

    const snapshot = snapshotParts(builder);
    expect(snapshot).toHaveLength(1);
    expect(snapshot[0]).toMatchObject({ type: 'text', content: 'Hello' });

    // Mutating the original should not affect the snapshot
    ingestTextChunk(builder, ' world');
    expect(snapshot[0]).toMatchObject({ type: 'text', content: 'Hello' });
  });
});

// ---------------------------------------------------------------------------
// Full event sequences (interleaving scenarios)
// ---------------------------------------------------------------------------

describe('event sequences', () => {
  it('trace -> content produces [Reasoning?, Tool*, Text]', () => {
    const builder = createPartsBuilder('msg-1');

    ingestTraceEvent(builder, makeTraceEvent('step_start', { step: 1 }));
    ingestTraceEvent(builder, makeTraceEvent('reasoning', { text: 'Let me search' }));
    ingestTraceEvent(builder, makeTraceEvent('tool_start', {
      call_id: 'c1', tool_name: 'search', display_name: 'Search',
      category: 'search', input_summary: 'q', input_full: {},
    }));
    ingestTraceEvent(builder, makeTraceEvent('tool_complete', {
      call_id: 'c1', output_summary: 'done', duration_ms: 100,
    }));
    ingestTextChunk(builder, 'Here are the results.');

    const parts = snapshotParts(builder);
    expect(parts.map(p => p.type)).toEqual(['reasoning', 'tool', 'text']);
  });

  it('content -> trace -> content produces [Text, Tool*, Text]', () => {
    const builder = createPartsBuilder('msg-1');

    ingestTextChunk(builder, 'Let me check...');
    ingestTraceEvent(builder, makeTraceEvent('step_start', { step: 1 }));
    ingestTraceEvent(builder, makeTraceEvent('tool_start', {
      call_id: 'c1', tool_name: 'search', display_name: 'Search',
      category: 'search', input_summary: 'q', input_full: {},
    }));
    ingestTraceEvent(builder, makeTraceEvent('tool_complete', {
      call_id: 'c1', output_summary: 'found', duration_ms: 50,
    }));
    ingestTextChunk(builder, 'Based on the results...');

    const parts = snapshotParts(builder);
    expect(parts.map(p => p.type)).toEqual(['text', 'tool', 'text']);
    if (parts[0].type === 'text') expect(parts[0].content).toBe('Let me check...');
    if (parts[2].type === 'text') expect(parts[2].content).toBe('Based on the results...');
  });

  it('content -> trace -> content -> trace -> content (full interleave)', () => {
    const builder = createPartsBuilder('msg-1');

    ingestTextChunk(builder, 'Phase 1');
    ingestTraceEvent(builder, makeTraceEvent('step_start', { step: 1 }));
    ingestTraceEvent(builder, makeTraceEvent('tool_start', {
      call_id: 'c1', tool_name: 'search', display_name: 'Search',
      category: 'search', input_summary: '', input_full: {},
    }));
    ingestTraceEvent(builder, makeTraceEvent('tool_complete', { call_id: 'c1', duration_ms: 50 }));
    ingestTextChunk(builder, 'Phase 2');
    ingestTraceEvent(builder, makeTraceEvent('step_start', { step: 2 }));
    ingestTraceEvent(builder, makeTraceEvent('tool_start', {
      call_id: 'c2', tool_name: 'read_file', display_name: 'Read',
      category: 'file', input_summary: '', input_full: {},
    }));
    ingestTraceEvent(builder, makeTraceEvent('tool_complete', { call_id: 'c2', duration_ms: 30 }));
    ingestTextChunk(builder, 'Phase 3');

    const parts = snapshotParts(builder);
    expect(parts.map(p => p.type)).toEqual(['text', 'tool', 'text', 'tool', 'text']);

    // Verify step numbers
    if (parts[1].type === 'tool') expect(parts[1].stepNumber).toBe(1);
    if (parts[3].type === 'tool') expect(parts[3].stepNumber).toBe(2);
  });

  it('trace -> content -> trace -> content', () => {
    const builder = createPartsBuilder('msg-1');

    ingestTraceEvent(builder, makeTraceEvent('step_start', { step: 1 }));
    ingestTraceEvent(builder, makeTraceEvent('tool_start', {
      call_id: 'c1', tool_name: 'a', display_name: 'A',
      category: 'tool', input_summary: '', input_full: {},
    }));
    ingestTraceEvent(builder, makeTraceEvent('tool_complete', { call_id: 'c1', duration_ms: 10 }));
    ingestTextChunk(builder, 'Middle');
    ingestTraceEvent(builder, makeTraceEvent('step_start', { step: 2 }));
    ingestTraceEvent(builder, makeTraceEvent('tool_start', {
      call_id: 'c2', tool_name: 'b', display_name: 'B',
      category: 'tool', input_summary: '', input_full: {},
    }));
    ingestTraceEvent(builder, makeTraceEvent('tool_complete', { call_id: 'c2', duration_ms: 20 }));
    ingestTextChunk(builder, 'End');

    const parts = snapshotParts(builder);
    expect(parts.map(p => p.type)).toEqual(['tool', 'text', 'tool', 'text']);
  });
});

// ---------------------------------------------------------------------------
// Pathological turn fixtures (ICF-005)
// ---------------------------------------------------------------------------

describe('pathological turns', () => {
  it('marks reasoning as running until a new phase begins', () => {
    const builder = createPartsBuilder('msg-1');

    ingestTraceEvent(builder, makeTraceEvent('step_start', { step: 1 }));
    ingestTraceEvent(builder, makeTraceEvent('reasoning', { text: 'Thinking...' }));

    expect(builder.parts).toHaveLength(1);
    if (builder.parts[0].type === 'reasoning') {
      expect(builder.parts[0].running).toBe(true);
    }

    ingestTextChunk(builder, 'Answer time');
    if (builder.parts[0].type === 'reasoning') {
      expect(builder.parts[0].running).toBe(false);
    }
  });

  it('repeated STEP 1: two step_start(1) events produce two separate tool parts', () => {
    const builder = createPartsBuilder('msg-1');

    // First step 1
    ingestTraceEvent(builder, makeTraceEvent('step_start', { step: 1 }));
    ingestTraceEvent(builder, makeTraceEvent('tool_start', {
      call_id: 'c1', tool_name: 'search', display_name: 'Search',
      category: 'search', input_summary: '', input_full: {},
    }));
    ingestTraceEvent(builder, makeTraceEvent('tool_complete', { call_id: 'c1', duration_ms: 50 }));

    // Second step 1 (repeated — backend sent it again)
    ingestTraceEvent(builder, makeTraceEvent('step_start', { step: 1 }));
    ingestTraceEvent(builder, makeTraceEvent('tool_start', {
      call_id: 'c2', tool_name: 'read_file', display_name: 'Read',
      category: 'file', input_summary: '', input_full: {},
    }));
    ingestTraceEvent(builder, makeTraceEvent('tool_complete', { call_id: 'c2', duration_ms: 30 }));

    const parts = snapshotParts(builder);
    expect(parts).toHaveLength(2);
    expect(parts[0]).toMatchObject({ type: 'tool' });
    expect(parts[1]).toMatchObject({ type: 'tool' });

    // Both have stepNumber 1 since that's what the backend sent
    if (parts[0].type === 'tool') expect(parts[0].stepNumber).toBe(1);
    if (parts[1].type === 'tool') expect(parts[1].stepNumber).toBe(1);
  });

  it('interrupted mid-tool: tool_start without complete produces running ToolPart', () => {
    const builder = createPartsBuilder('msg-1');

    ingestTraceEvent(builder, makeTraceEvent('step_start', { step: 1 }));
    ingestTraceEvent(builder, makeTraceEvent('tool_start', {
      call_id: 'c1', tool_name: 'search', display_name: 'Search',
      category: 'search', input_summary: 'query', input_full: { q: 'test' },
    }));
    // No tool_complete — stream was interrupted

    const parts = snapshotParts(builder);
    expect(parts).toHaveLength(1);
    expect(parts[0]).toMatchObject({ type: 'tool' });
    if (parts[0].type === 'tool') {
      expect(parts[0].tool.status).toBe('running');
      expect(parts[0].tool.callId).toBe('c1');
    }
  });

  it('tools → text → tools → text (alternating without initial text)', () => {
    const builder = createPartsBuilder('msg-1');

    ingestTraceEvent(builder, makeTraceEvent('step_start', { step: 1 }));
    ingestTraceEvent(builder, makeTraceEvent('tool_start', {
      call_id: 'c1', tool_name: 'a', display_name: 'A',
      category: 'tool', input_summary: '', input_full: {},
    }));
    ingestTraceEvent(builder, makeTraceEvent('tool_complete', { call_id: 'c1', duration_ms: 10 }));
    ingestTextChunk(builder, 'Intermediate');
    ingestTraceEvent(builder, makeTraceEvent('step_start', { step: 2 }));
    ingestTraceEvent(builder, makeTraceEvent('tool_start', {
      call_id: 'c2', tool_name: 'b', display_name: 'B',
      category: 'tool', input_summary: '', input_full: {},
    }));
    ingestTraceEvent(builder, makeTraceEvent('tool_complete', { call_id: 'c2', duration_ms: 20 }));
    ingestTextChunk(builder, 'Final');

    const parts = snapshotParts(builder);
    expect(parts.map(p => p.type)).toEqual(['tool', 'text', 'tool', 'text']);
    if (parts[1].type === 'text') expect(parts[1].content).toBe('Intermediate');
    if (parts[3].type === 'text') expect(parts[3].content).toBe('Final');
  });

  it('reasoning → text (no tools) produces separate parts', () => {
    const builder = createPartsBuilder('msg-1');

    ingestTraceEvent(builder, makeTraceEvent('step_start', { step: 1 }));
    ingestTraceEvent(builder, makeTraceEvent('reasoning', { text: 'Thinking about this...' }));
    // No tools — coordinator decided to respond directly
    ingestTextChunk(builder, 'Here is my answer.');

    const parts = snapshotParts(builder);
    expect(parts.map(p => p.type)).toEqual(['reasoning', 'text']);
  });

  it('parallel tools in same step all become separate parts', () => {
    const builder = createPartsBuilder('msg-1');

    ingestTraceEvent(builder, makeTraceEvent('step_start', { step: 1 }));
    ingestTraceEvent(builder, makeTraceEvent('tool_start', {
      call_id: 'c1', tool_name: 'search', display_name: 'Search 1',
      category: 'search', input_summary: '', input_full: {}, parallel_group: 'pg1',
    }));
    ingestTraceEvent(builder, makeTraceEvent('tool_start', {
      call_id: 'c2', tool_name: 'search', display_name: 'Search 2',
      category: 'search', input_summary: '', input_full: {}, parallel_group: 'pg1',
    }));
    ingestTraceEvent(builder, makeTraceEvent('tool_complete', { call_id: 'c1', duration_ms: 100 }));
    ingestTraceEvent(builder, makeTraceEvent('tool_complete', { call_id: 'c2', duration_ms: 120 }));
    ingestTextChunk(builder, 'Results from both searches.');

    const parts = snapshotParts(builder);
    expect(parts.map(p => p.type)).toEqual(['tool', 'tool', 'text']);
    // Both should be step 1
    if (parts[0].type === 'tool') expect(parts[0].stepNumber).toBe(1);
    if (parts[1].type === 'tool') expect(parts[1].stepNumber).toBe(1);
  });
});
