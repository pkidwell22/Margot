/**
 * turnAdapter.ts
 *
 * Converts Message[] into AssistantTurn[] for the parts-based renderer.
 *
 * Persisted turns use `persistedParts` (backend-persisted metadata.parts,
 * deserialized via deserializePersistedParts.ts). Messages without
 * persistedParts produce a single text part from their content.
 *
 * Live streaming turns use buildStreamingTurn() with the active parts
 * timeline from the partsBuilder.
 *
 * Ticket: SHIM-003 (final cleanup)
 */

import type { Message } from '../types';
import type {
  AssistantPart,
  AssistantTurn,
  TextPart,
} from '../types/parts';

// ---------------------------------------------------------------------------
// Main adapter
// ---------------------------------------------------------------------------

/**
 * Convert Message[] into AssistantTurn[] for completed turns.
 * Each assistant message becomes one AssistantTurn.
 *
 * Messages with persistedParts use them directly (preserves true interleaving).
 * Messages without persistedParts get a single text part from their content.
 *
 * Never includes StatusPart — status is transient/live-only.
 */
export function buildTurnsFromMessages(
  messages: Message[],
): AssistantTurn[] {
  const turns: AssistantTurn[] = [];
  let partCounter = 0;

  for (let i = 0; i < messages.length; i++) {
    const msg = messages[i];
    if (msg.role !== 'assistant') continue;

    const messageId = `msg-${i}`;

    // Find the preceding user message index
    let userIdx = i - 1;
    while (userIdx >= 0 && messages[userIdx]?.role !== 'user') {
      userIdx--;
    }

    // Use backend-persisted parts when available.
    // These preserve true interleaving from the streaming session.
    if (msg.persistedParts && msg.persistedParts.length > 0) {
      turns.push({
        turnId: `turn-${i}`,
        userMessageIndex: Math.max(0, userIdx),
        assistantMessageIndex: i,
        message: msg,
        parts: msg.persistedParts,
      });
      continue;
    }

    // Fallback: no persistedParts — create a text-only turn from content.
    // This handles edge cases where metadata.parts was not persisted.
    const parts: AssistantPart[] = [];
    if (msg.content || parts.length === 0) {
      parts.push({
        type: 'text',
        id: `part-${partCounter++}`,
        messageId,
        content: msg.content,
      } satisfies TextPart);
    }

    turns.push({
      turnId: `turn-${i}`,
      userMessageIndex: Math.max(0, userIdx),
      assistantMessageIndex: i,
      message: msg,
      parts,
    });
  }

  return turns;
}

// ---------------------------------------------------------------------------
// Streaming turn builder
// ---------------------------------------------------------------------------

/**
 * Build an AssistantTurn from live streaming parts.
 * Used for the current in-progress assistant turn during SSE streaming.
 */
export function buildStreamingTurn(
  messages: Message[],
  activeParts: AssistantPart[],
): AssistantTurn[] {
  if (messages.length === 0) return [];

  const lastMsg = messages[messages.length - 1];
  if (lastMsg.role !== 'assistant') return [];

  const assistantIdx = messages.length - 1;

  // Find the preceding user message
  let userIdx = assistantIdx - 1;
  while (userIdx >= 0 && messages[userIdx]?.role !== 'user') {
    userIdx--;
  }

  return [{
    turnId: `turn-${assistantIdx}`,
    userMessageIndex: Math.max(0, userIdx),
    assistantMessageIndex: assistantIdx,
    message: lastMsg,
    parts: activeParts,
  }];
}
