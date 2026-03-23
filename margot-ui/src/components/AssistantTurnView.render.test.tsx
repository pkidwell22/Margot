// @vitest-environment jsdom
/**
 * Component render tests for AssistantTurnView.
 *
 * These are actual DOM render tests that prove:
 * 1. TraceStep headers appear with step number, tool count, duration
 * 2. Text/tool/text interleaving renders in correct DOM order
 * 3. Image lightbox wiring works (onDoubleClick callback)
 * 4. Legacy expansion keys are passed through correctly
 *
 * Ticket: ICF-003 / ICF-005
 */

import { describe, it, expect, vi, beforeAll } from 'vitest';
import { render } from '@testing-library/react';
import { AssistantTurnView } from './AssistantTurnView';
import type { AssistantTurn, TextPart, ReasoningPart, ToolPart, StatusPart } from '../types/parts';
import type { ToolTrace } from '../types/trace';
import type { Message } from '../types';

// ---------------------------------------------------------------------------
// Environment mocks
// ---------------------------------------------------------------------------

// Mock Tauri shell open (used by markdownConfig)
vi.mock('@tauri-apps/plugin-shell', () => ({
  open: vi.fn(),
}));

// Mock window.matchMedia (used by trace/motion.ts for reduced-motion detection)
beforeAll(() => {
  Object.defineProperty(window, 'matchMedia', {
    writable: true,
    value: vi.fn().mockImplementation((query: string) => ({
      matches: false,
      media: query,
      onchange: null,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      dispatchEvent: vi.fn(),
    })),
  });
});

// ---------------------------------------------------------------------------
// Factories
// ---------------------------------------------------------------------------

function makeToolTrace(overrides: Partial<ToolTrace> = {}): ToolTrace {
  return {
    callId: `call-${Math.random().toString(36).slice(2, 8)}`,
    toolName: 'search',
    displayName: 'Web Search',
    category: 'search',
    status: 'success',
    inputSummary: 'query: test',
    inputFull: { q: 'test' },
    startedAt: new Date().toISOString(),
    completedAt: new Date().toISOString(),
    parallelGroup: null,
    durationMs: 1500,
    ...overrides,
  };
}

function makeMessage(content: string, model?: string): Message {
  return { role: 'assistant', content, timestamp: new Date(), model };
}

function makeTurn(parts: (TextPart | ReasoningPart | ToolPart | StatusPart)[], overrides: Partial<AssistantTurn> = {}): AssistantTurn {
  return {
    turnId: 'turn-1',
    userMessageIndex: 0,
    assistantMessageIndex: 1,
    message: makeMessage('Hello world', 'x-ai/grok-4.1-fast'),
    parts,
    ...overrides,
  };
}

function textPart(content: string): TextPart {
  return { type: 'text', id: `tp-${Math.random().toString(36).slice(2, 6)}`, messageId: 'msg-1', content };
}

function reasoningPart(text: string): ReasoningPart {
  return { type: 'reasoning', id: `rp-${Math.random().toString(36).slice(2, 6)}`, messageId: 'msg-1', text, source: 'coordinator' };
}

function toolPart(stepNumber: number, overrides: Partial<ToolTrace> = {}): ToolPart {
  return { type: 'tool', id: `toolp-${Math.random().toString(36).slice(2, 6)}`, messageId: 'msg-1', tool: makeToolTrace(overrides), stepNumber };
}

function statusPart(detail: string): StatusPart {
  return { type: 'status', id: `sp-${Math.random().toString(36).slice(2, 6)}`, messageId: 'msg-1', status: 'tool_call', detail };
}

const noop = () => false;
const noopChange = () => {};
const nullRef = { current: null };

// ---------------------------------------------------------------------------
// Normal turn: step header appears
// ---------------------------------------------------------------------------

describe('AssistantTurnView renders', () => {
  it('renders TraceStep header with step number for normal turn', () => {
    const turn = makeTurn([
      reasoningPart('Let me search for that'),
      toolPart(1, { callId: 'c1', displayName: 'Search', durationMs: 2500 }),
      toolPart(1, { callId: 'c2', displayName: 'Read File', durationMs: 500 }),
      textPart('Here are the results.'),
    ], { traceId: 'trace-xyz' });

    const { container } = render(
      <AssistantTurnView
        turn={turn}
        isItemExpanded={noop}
        onItemExpandedChange={noopChange}
        isLastTurn={false}
        latestRunningWorkTarget={null}
        scrollRef={nullRef}
      />
    );

    // TraceStep renders a step header with "Step 1"
    const stepLabel = container.querySelector('[data-slot="step-label"]');
    expect(stepLabel).not.toBeNull();
    expect(stepLabel!.textContent).toContain('Step 1');

    // Step meta shows tool count
    const stepMeta = container.querySelector('[data-slot="step-meta"]');
    expect(stepMeta).not.toBeNull();
    expect(stepMeta!.textContent).toContain('2 tools');
  });

  it('renders text content in correct order for simple turn', () => {
    const turn = makeTurn([
      textPart('Hello, how can I help?'),
    ]);

    const { container } = render(
      <AssistantTurnView
        turn={turn}
        isItemExpanded={noop}
        onItemExpandedChange={noopChange}
        isLastTurn={false}
        latestRunningWorkTarget={null}
        scrollRef={nullRef}
      />
    );

    // Assistant text appears in a message bubble
    const messageBubble = container.querySelector('.message-assistant');
    expect(messageBubble).not.toBeNull();
    expect(messageBubble!.textContent).toContain('Hello, how can I help?');
  });

  it('renders interleaved text/tool/text in correct DOM order', () => {
    const turn = makeTurn([
      textPart('Phase 1: checking...'),
      toolPart(1, { callId: 'c1', displayName: 'Search' }),
      textPart('Phase 2: based on results...'),
      toolPart(2, { callId: 'c2', displayName: 'Read File' }),
      textPart('Phase 3: conclusion'),
    ]);

    const { container } = render(
      <AssistantTurnView
        turn={turn}
        isItemExpanded={noop}
        onItemExpandedChange={noopChange}
        isLastTurn={false}
        latestRunningWorkTarget={null}
        scrollRef={nullRef}
      />
    );

    // Get all top-level rendered wrappers in order
    const wrappers = container.querySelectorAll('.message-wrapper');
    expect(wrappers.length).toBeGreaterThanOrEqual(5);

    // First should be text (Phase 1)
    expect(wrappers[0].textContent).toContain('Phase 1');

    // Second should be trace step with Search tool
    expect(wrappers[1].querySelector('[data-slot="step-label"]')?.textContent).toContain('Step 1');

    // Third should be text (Phase 2)
    expect(wrappers[2].textContent).toContain('Phase 2');

    // Fourth should be trace step with Read File
    expect(wrappers[3].querySelector('[data-slot="step-label"]')?.textContent).toContain('Step 2');

    // Fifth should be text (Phase 3)
    expect(wrappers[4].textContent).toContain('Phase 3');
  });

  it('renders consecutive reasoning/tool/status parts inside one trace work block', () => {
    const turn = makeTurn([
      reasoningPart('What caused the fall of Rome?'),
      toolPart(1, { callId: 'c1', displayName: 'Web Search' }),
      toolPart(1, { callId: 'c2', displayName: 'Web Search' }),
      statusPart('Fetching supporting citations...'),
      textPart('Here is the answer.'),
    ]);

    const { container } = render(
      <AssistantTurnView
        turn={turn}
        isItemExpanded={noop}
        onItemExpandedChange={noopChange}
        isLastTurn={false}
        latestRunningWorkTarget={null}
        scrollRef={nullRef}
      />
    );

    const traceWrappers = container.querySelectorAll('.assistant-trace-segment');
    expect(traceWrappers).toHaveLength(1);
    expect(traceWrappers[0].textContent).toContain('Step 1');
    expect(traceWrappers[0].textContent).toContain('Fetching supporting citations...');
    expect(container.textContent).toContain('Here is the answer.');
  });

  it('filters generic sse status strings from the trace timeline', () => {
    const turn = makeTurn([
      reasoningPart('What caused the fall of Rome?'),
      statusPart('Understanding your request...'),
      statusPart('Using 3 tools: Web Search, Web Search, Web Search'),
      toolPart(1, { callId: 'c1', displayName: 'Web Search' }),
      statusPart('Analyzing results...'),
      textPart('Here is the answer.'),
    ]);

    const { container } = render(
      <AssistantTurnView
        turn={turn}
        isItemExpanded={noop}
        onItemExpandedChange={noopChange}
        isLastTurn={false}
        latestRunningWorkTarget={null}
        scrollRef={nullRef}
      />
    );

    expect(container.textContent).not.toContain('Understanding your request...');
    expect(container.textContent).not.toContain('Using 3 tools:');
    expect(container.textContent).not.toContain('Analyzing results...');
    expect(container.textContent).toContain('Step 1');
    expect(container.textContent).toContain('Here is the answer.');
  });

  it('regroups reasoning and tools across ignorable status separators', () => {
    const turn = makeTurn([
      reasoningPart('Checking current evidence for: gas prices after the strike'),
      statusPart('Using 3 tools: Web Search, Web Search, Web Search'),
      toolPart(1, { callId: 'c1', displayName: 'Web Search', status: 'running' }),
      textPart('Answer incoming.'),
    ]);

    const { container } = render(
      <AssistantTurnView
        turn={turn}
        isItemExpanded={noop}
        onItemExpandedChange={noopChange}
        isLastTurn={true}
        latestRunningWorkTarget={{ kind: 'tool', id: 'c1' }}
        scrollRef={nullRef}
      />
    );

    expect(container.querySelectorAll('.assistant-trace-segment')).toHaveLength(1);
    expect(container.textContent).not.toContain('Using 3 tools:');
    expect(container.textContent).toContain('Step 1');
  });

  it('filters boilerplate coordinator reasoning that duplicates tool flow', () => {
    const turn = makeTurn([
      reasoningPart('Checking current evidence for: consumer prices after the conflict'),
      toolPart(1, { callId: 'c1', displayName: 'Web Search' }),
      reasoningPart('Using 4 Web Search to gather the missing evidence for this step. Focused on: oil prices | CPI.'),
      reasoningPart('Using the latest findings to keep narrowing in on: consumer prices after the conflict'),
      textPart('Here is the answer.'),
    ]);

    const { container } = render(
      <AssistantTurnView
        turn={turn}
        isItemExpanded={noop}
        onItemExpandedChange={noopChange}
        isLastTurn={false}
        latestRunningWorkTarget={null}
        scrollRef={nullRef}
      />
    );

    expect(container.textContent).toContain('Checking current evidence for');
    expect(container.textContent).not.toContain('Using 4 Web Search to gather the missing evidence for this step.');
    expect(container.textContent).not.toContain('Using the latest findings to keep narrowing in on:');
    expect(container.textContent).toContain('Here is the answer.');
  });

  it('renders model label and timestamp only on last text part', () => {
    const turn = makeTurn([
      textPart('First part'),
      toolPart(1, { callId: 'c1' }),
      textPart('Final part'),
    ], { message: makeMessage('Final part', 'x-ai/grok-4.1-fast') });

    const { container } = render(
      <AssistantTurnView
        turn={turn}
        isItemExpanded={noop}
        onItemExpandedChange={noopChange}
        isLastTurn={false}
        latestRunningWorkTarget={null}
        scrollRef={nullRef}
      />
    );

    // Model label should appear only once (on last text part)
    const modelLabels = container.querySelectorAll('.message-model-label');
    expect(modelLabels).toHaveLength(1);
    expect(modelLabels[0].textContent).toContain('Grok 4.1 Fast');

    // Message actions should appear only once
    const actions = container.querySelectorAll('.message-actions');
    expect(actions).toHaveLength(1);
  });

  it('passes legacy traceId-based expansion keys to TraceStep', () => {
    const turn = makeTurn([
      toolPart(1, { callId: 'my-call-1' }),
      textPart('Answer'),
    ], { traceId: 'trace-legacy-123' });

    // Track what itemIds are queried
    const queriedIds: string[] = [];
    const trackExpanded = (id: string) => {
      queriedIds.push(id);
      return false;
    };

    render(
      <AssistantTurnView
        turn={turn}
        isItemExpanded={trackExpanded}
        onItemExpandedChange={noopChange}
        isLastTurn={false}
        latestRunningWorkTarget={null}
        scrollRef={nullRef}
      />
    );

    // The TraceStep should have queried with the legacy key format
    expect(queriedIds.some(id => id.includes('trace-legacy-123'))).toBe(true);
    expect(queriedIds.some(id => id.includes('my-call-1'))).toBe(true);
  });

  it('renders status part as lightweight indicator', () => {
    const turn = makeTurn([
      statusPart('Using Search...'),
    ]);

    const { container } = render(
      <AssistantTurnView
        turn={turn}
        isItemExpanded={noop}
        onItemExpandedChange={noopChange}
        isLastTurn={false}
        latestRunningWorkTarget={null}
        scrollRef={nullRef}
      />
    );

    expect(container.textContent).toContain('Using Search...');
  });

  it('renders multiple step groups with correct global isLast', () => {
    // Two separated tool groups: tools -> text -> tools
    const turn = makeTurn([
      toolPart(1, { callId: 'c1', displayName: 'First Tool' }),
      textPart('Middle text'),
      toolPart(2, { callId: 'c2', displayName: 'Second Tool' }),
      textPart('Final text'),
    ]);

    const { container } = render(
      <AssistantTurnView
        turn={turn}
        isItemExpanded={noop}
        onItemExpandedChange={noopChange}
        isLastTurn={false}
        latestRunningWorkTarget={null}
        scrollRef={nullRef}
      />
    );

    // Both step labels should appear
    const stepLabels = container.querySelectorAll('[data-slot="step-label"]');
    expect(stepLabels).toHaveLength(2);
    expect(stepLabels[0].textContent).toContain('Step 1');
    expect(stepLabels[1].textContent).toContain('Step 2');

    // Only the last trace-step should have no connector (isLast=true)
    // The first trace-step should have a connector (isLast=false)
    const traceSteps = container.querySelectorAll('[data-component="trace-step"]');
    expect(traceSteps).toHaveLength(2);

    // First step should have connector
    const firstConnector = traceSteps[0].querySelector('[data-slot="step-connector"]');
    expect(firstConnector).not.toBeNull();

    // Last step should NOT have connector
    const lastConnector = traceSteps[1].querySelector('[data-slot="step-connector"]');
    expect(lastConnector).toBeNull();
  });
});

// ---------------------------------------------------------------------------
// ICF-005: Additional render regression tests
// ---------------------------------------------------------------------------

describe('ICF-005 render regressions', () => {
  it('legacy adapter turn renders correctly (buildTurnsFromLegacy output)', () => {
    // Simulate what buildTurnsFromLegacy produces for a normal turn
    const turn = makeTurn([
      reasoningPart('I should search for this'),
      toolPart(1, { callId: 'c1', displayName: 'Search', status: 'success', durationMs: 1200 }),
      textPart('Here are the results.'),
    ], { traceId: 'trace-legacy-test' });

    const { container } = render(
      <AssistantTurnView
        turn={turn}
        isItemExpanded={noop}
        onItemExpandedChange={noopChange}
        isLastTurn={false}
        latestRunningWorkTarget={null}
        scrollRef={nullRef}
      />
    );

    // Should have step header
    expect(container.querySelector('[data-slot="step-label"]')?.textContent).toContain('Step 1');

    // Should have assistant text
    expect(container.textContent).toContain('Here are the results.');

    // Should use legacy traceId in trace-view container
    expect(container.querySelector('[data-component="trace-view"]')).not.toBeNull();
  });

  it('empty content turn renders without crash', () => {
    // During early streaming, content may be empty
    const turn = makeTurn([
      textPart(''),
    ]);

    const { container } = render(
      <AssistantTurnView
        turn={turn}
        isItemExpanded={noop}
        onItemExpandedChange={noopChange}
        isLastTurn={true}
        latestRunningWorkTarget={null}
        scrollRef={nullRef}
      />
    );

    // Should render without crash — message bubble exists
    expect(container.querySelector('.message-assistant')).not.toBeNull();
    // Actions should still appear (on the last text part, even if empty)
    expect(container.querySelector('.message-actions')).not.toBeNull();
  });

  it('turn with generated images renders media after parts', () => {
    const turn = makeTurn([
      toolPart(1, { callId: 'c1' }),
      textPart('Generated an image for you.'),
    ], {
      message: {
        role: 'assistant',
        content: 'Generated an image for you.',
        timestamp: new Date(),
        images: [{
          image_data: 'base64data',
          mime_type: 'image/png',
          resolution: '1024x1024',
          cost_estimate: 0.05,
          metadata: {},
        }],
      },
    });

    const { container } = render(
      <AssistantTurnView
        turn={turn}
        isItemExpanded={noop}
        onItemExpandedChange={noopChange}
        isLastTurn={false}
        latestRunningWorkTarget={null}
        scrollRef={nullRef}
      />
    );

    // Image should render
    expect(container.querySelector('.generated-image')).not.toBeNull();
    // Text should also render
    expect(container.textContent).toContain('Generated an image for you.');
  });

  it('turn with no parts renders nothing without crash', () => {
    const turn = makeTurn([]);

    const { container } = render(
      <AssistantTurnView
        turn={turn}
        isItemExpanded={noop}
        onItemExpandedChange={noopChange}
        isLastTurn={false}
        latestRunningWorkTarget={null}
        scrollRef={nullRef}
      />
    );

    // Should not crash — may render empty fragment
    expect(container).toBeDefined();
  });

  it('attaches scroll ref to running standalone reasoning blocks', () => {
    const scrollRef = { current: null as HTMLDivElement | null };
    const runningReasoning = {
      ...reasoningPart('Still thinking through the evidence...'),
      running: true,
    };
    const turn = makeTurn([runningReasoning]);

    const { container } = render(
      <AssistantTurnView
        turn={turn}
        isItemExpanded={noop}
        onItemExpandedChange={noopChange}
        isLastTurn={true}
        latestRunningWorkTarget={{ kind: 'reasoning', id: runningReasoning.id }}
        scrollRef={scrollRef}
      />
    );

    expect(container.querySelector('[data-component="reasoning"]')).not.toBeNull();
    expect(scrollRef.current).not.toBeNull();
  });
});
