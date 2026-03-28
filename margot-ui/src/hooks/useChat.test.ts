/**
 * Tests for useChat hook - SHIM-003 Phase A: persistedParts attachment during streaming
 *
 * Verifies that assistant messages gain persistedParts when streaming completes,
 * enabling same-session earlier turns to use the direct rendering path.
 * 
 * @vitest-environment jsdom
 */

import { describe, it, expect, vi, beforeEach } from 'vitest';
import { renderHook, act, waitFor } from '@testing-library/react';
import { useChat } from './useChat';
import type { AssistantPart } from '../types/parts';

// Mock logger module with named export
vi.mock('../utils/logger', () => ({
  logger: {
    debug: vi.fn(),
    info: vi.fn(),
    warn: vi.fn(),
    error: vi.fn(),
  },
}));

// Mock dependencies
vi.mock('../services/conversationApi', () => ({
  fetchConversationMessages: vi.fn(),
  fetchOlderMessages: vi.fn(),
  sendFeedback: vi.fn(),
  createConversation: vi.fn(),
  deleteConversation: vi.fn(),
  updateConversation: vi.fn(),
  fetchConversations: vi.fn(),
  searchConversations: vi.fn(),
}));

// Mock SSE streaming
class MockReadableStream {
  private chunks: Uint8Array[];
  private currentIndex = 0;

  constructor(events: string[]) {
    this.chunks = events.map(e => new TextEncoder().encode(e));
  }

  getReader() {
    return {
      read: async () => {
        if (this.currentIndex >= this.chunks.length) {
          return { done: true, value: undefined };
        }
        return { done: false, value: this.chunks[this.currentIndex++] };
      },
      releaseLock: () => {},
    };
  }
}

// Helper to create SSE events
function createSSEEvent(data: unknown): string {
  return `data: ${JSON.stringify(data)}\n\n`;
}

function createDoneEvent(): string {
  return 'data: [DONE]\n\n';
}

describe('useChat - persistedParts attachment (SHIM-003 Phase A)', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    // Mock global fetch
    Object.defineProperty(globalThis, 'fetch', {
      value: vi.fn(),
      writable: true,
    });
  });

  it('completed same-session assistant turn gains persistedParts', async () => {
    const mockFetch = vi.fn();
    Object.defineProperty(globalThis, 'fetch', {
      value: mockFetch,
      writable: true,
    });
    
    mockFetch.mockResolvedValueOnce({
      ok: true,
      headers: new Map([['X-Conversation-ID', 'test-conv-123']]),
      body: new MockReadableStream([
        createSSEEvent({ type: 'content', content: 'Hello ' }),
        createSSEEvent({ type: 'content', content: 'world!' }),
        createDoneEvent(),
      ]),
    });

    const { result } = renderHook(() => useChat());

    // Send a message to trigger streaming
    await act(async () => {
      await result.current.sendMessage('Hi there');
    });

    // Wait for streaming to complete
    await waitFor(() => expect(result.current.isStreaming).toBe(false));

    // Get messages and verify persistedParts
    const messages = result.current.messages;
    const assistantMessage = messages.find(m => m.role === 'assistant');

    expect(assistantMessage).toBeDefined();
    expect(assistantMessage?.persistedParts).toBeDefined();
    expect(assistantMessage?.persistedParts?.length).toBeGreaterThan(0);
    
    // Should have a text part with the complete content
    const textPart = assistantMessage?.persistedParts?.find(p => p.type === 'text');
    expect(textPart).toBeDefined();
    expect((textPart as Extract<AssistantPart, { type: 'text' }>)?.content).toBe('Hello world!');
  });

  it('turns with reasoning + tool + text parts have correct persistedParts', async () => {
    const mockFetch = vi.fn();
    Object.defineProperty(globalThis, 'fetch', {
      value: mockFetch,
      writable: true,
    });
    
    mockFetch.mockResolvedValueOnce({
      ok: true,
      headers: new Map([['X-Conversation-ID', 'test-conv-123']]),
      body: new MockReadableStream([
        createSSEEvent({ 
          type: 'trace', 
          event: 'step_start', 
          data: { step: 1 },
          timestamp: new Date().toISOString(),
        }),
        createSSEEvent({ 
          type: 'trace', 
          event: 'reasoning', 
          data: { text: 'I need to search for this' },
          timestamp: new Date().toISOString(),
        }),
        createSSEEvent({ 
          type: 'trace', 
          event: 'tool_start', 
          data: { 
            call_id: 'call-1', 
            tool_name: 'search_web',
            display_name: 'Web Search',
            category: 'search',
            input_summary: 'test query',
          },
          timestamp: new Date().toISOString(),
        }),
        createSSEEvent({ 
          type: 'trace', 
          event: 'tool_complete', 
          data: { 
            call_id: 'call-1', 
            output_summary: 'Found results',
            output_type: 'json',
          },
          timestamp: new Date().toISOString(),
        }),
        createSSEEvent({ 
          type: 'trace', 
          event: 'step_complete', 
          data: { step: 1 },
          timestamp: new Date().toISOString(),
        }),
        createSSEEvent({ type: 'content', content: 'Here are the results!' }),
        createDoneEvent(),
      ]),
    });

    const { result } = renderHook(() => useChat());

    await act(async () => {
      await result.current.sendMessage('Search for something');
    });

    await waitFor(() => expect(result.current.isStreaming).toBe(false));

    const assistantMessage = result.current.messages.find(m => m.role === 'assistant');
    expect(assistantMessage?.persistedParts).toBeDefined();
    expect(assistantMessage?.persistedParts?.length).toBeGreaterThanOrEqual(3);

    // Verify interleaving: reasoning -> tool -> text
    const partTypes = assistantMessage?.persistedParts?.map(p => p.type);
    expect(partTypes).toContain('reasoning');
    expect(partTypes).toContain('tool');
    expect(partTypes).toContain('text');
    
    // Verify status parts are filtered out
    expect(partTypes).not.toContain('status');

    // Verify text content
    const textPart = assistantMessage?.persistedParts?.find(p => p.type === 'text') as Extract<AssistantPart, { type: 'text' }>;
    expect(textPart?.content).toBe('Here are the results!');
  });

  it('text-only turns have single TextPart in persistedParts', async () => {
    const mockFetch = vi.fn();
    Object.defineProperty(globalThis, 'fetch', {
      value: mockFetch,
      writable: true,
    });
    
    mockFetch.mockResolvedValueOnce({
      ok: true,
      headers: new Map([['X-Conversation-ID', 'test-conv-123']]),
      body: new MockReadableStream([
        createSSEEvent({ type: 'content', content: 'Just a simple response.' }),
        createDoneEvent(),
      ]),
    });

    const { result } = renderHook(() => useChat());

    await act(async () => {
      await result.current.sendMessage('Simple question');
    });

    await waitFor(() => expect(result.current.isStreaming).toBe(false));

    const assistantMessage = result.current.messages.find(m => m.role === 'assistant');
    expect(assistantMessage?.persistedParts).toBeDefined();
    expect(assistantMessage?.persistedParts?.length).toBe(1);
    expect(assistantMessage?.persistedParts?.[0].type).toBe('text');
    expect((assistantMessage?.persistedParts?.[0] as Extract<AssistantPart, { type: 'text' }>)?.content).toBe('Just a simple response.');
  });

  it('no persistedParts attached when stream errors with no content', async () => {
    const mockFetch = vi.fn();
    Object.defineProperty(globalThis, 'fetch', {
      value: mockFetch,
      writable: true,
    });
    
    mockFetch.mockResolvedValueOnce({
      ok: true,
      headers: new Map([['X-Conversation-ID', 'test-conv-123']]),
      body: new MockReadableStream([
        createSSEEvent({ type: 'error', error: 'Something went wrong' }),
      ]),
    });

    const { result } = renderHook(() => useChat());

    await act(async () => {
      await result.current.sendMessage('Trigger error');
    });

    await waitFor(() => expect(result.current.isStreaming).toBe(false));

    const assistantMessage = result.current.messages.find(m => m.role === 'assistant');
    // Error case: persistedParts should not be attached if no meaningful parts were built
    expect(assistantMessage?.persistedParts).toBeUndefined();
  });

  it('turn renders from persistedParts after activeParts cleared', async () => {
    const mockFetch = vi.fn();
    Object.defineProperty(globalThis, 'fetch', {
      value: mockFetch,
      writable: true,
    });
    
    // First stream
    mockFetch.mockResolvedValueOnce({
      ok: true,
      headers: new Map([['X-Conversation-ID', 'test-conv-123']]),
      body: new MockReadableStream([
        createSSEEvent({ type: 'content', content: 'First response' }),
        createDoneEvent(),
      ]),
    });

    const { result } = renderHook(() => useChat());

    await act(async () => {
      await result.current.sendMessage('Message 1');
    });

    await waitFor(() => expect(result.current.isStreaming).toBe(false));

    const firstAssistantMsg = result.current.messages.find(m => m.role === 'assistant');
    expect(firstAssistantMsg?.persistedParts).toBeDefined();

    // Start a second stream - this clears activeParts for the new stream
    mockFetch.mockResolvedValueOnce({
      ok: true,
      headers: new Map([['X-Conversation-ID', 'test-conv-123']]),
      body: new MockReadableStream([
        createSSEEvent({ type: 'content', content: 'Second response' }),
        createDoneEvent(),
      ]),
    });

    await act(async () => {
      await result.current.sendMessage('Message 2');
    });

    await waitFor(() => expect(result.current.isStreaming).toBe(false));

    // Verify both assistant messages have persistedParts
    const assistantMessages = result.current.messages.filter(m => m.role === 'assistant');
    expect(assistantMessages.length).toBe(2);
    
    // First message should still have persistedParts from first stream
    expect(assistantMessages[0].persistedParts).toBeDefined();
    expect(assistantMessages[0].persistedParts?.[0].type).toBe('text');
    expect((assistantMessages[0].persistedParts?.[0] as Extract<AssistantPart, { type: 'text' }>)?.content).toBe('First response');
    
    // Second message should also have persistedParts
    expect(assistantMessages[1].persistedParts).toBeDefined();
  });

  it('does not attach empty persistedParts array', async () => {
    const mockFetch = vi.fn();
    Object.defineProperty(globalThis, 'fetch', {
      value: mockFetch,
      writable: true,
    });
    
    // Edge case: stream completes with no parts built (unlikely but defensive)
    mockFetch.mockResolvedValueOnce({
      ok: true,
      headers: new Map([['X-Conversation-ID', 'test-conv-123']]),
      body: new MockReadableStream([
        // Just a done event with no content or trace events
        createDoneEvent(),
      ]),
    });

    const { result } = renderHook(() => useChat());

    await act(async () => {
      await result.current.sendMessage('Empty test');
    });

    await waitFor(() => expect(result.current.isStreaming).toBe(false));

    const assistantMessage = result.current.messages.find(m => m.role === 'assistant');
    // Should not attach empty array
    expect(assistantMessage?.persistedParts).toBeUndefined();
  });
});
