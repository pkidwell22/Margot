/**
 * legacyAdapter.ts
 *
 * TEMPORARY COMPATIBILITY SCAFFOLDING
 *
 * Converts existing Message[] + ConversationTraceEntry[] into AssistantTurn[]
 * for the parts-based renderer. Analogous to opencode's fromV1().
 *
 * This adapter is intentionally temporary. The long-term model is parts-first
 * storage where the backend or persistence layer stores AssistantPart[] directly.
 * Until that persistence migration happens, this adapter reconstructs parts
 * from legacy data at render time.
 *
 * IMPORTANT: Reloaded conversations will lose true interleaving until parts-based
 * persistence is implemented. The adapter always places all trace parts before
 * the final text part, which matches the current rendering behavior but does NOT
 * preserve the original interleaved order.
 *
 * Ticket: ICF-004
 */

import type { Message } from '../types';
import type { ConversationTraceEntry } from '../types/trace';
import type {
  AssistantPart,
  AssistantTurn,
  TextPart,
  ReasoningPart,
  ToolPart,
} from '../types/parts';

// ---------------------------------------------------------------------------
// Main adapter
// ---------------------------------------------------------------------------

/**
 * Convert legacy Message[] + ConversationTraceEntry[] into AssistantTurn[].
 * Each assistant message becomes one AssistantTurn with decomposed parts.
 *
 * Never includes StatusPart — status is transient/live-only.
 */
export function buildTurnsFromLegacy(
  messages: Message[],
  traceEntries: ConversationTraceEntry[],
): AssistantTurn[] {
  const turns: AssistantTurn[] = [];
  let partCounter = 0;

  for (let i = 0; i < messages.length; i++) {
    const msg = messages[i];
    if (msg.role !== 'assistant') continue;

    const parts: AssistantPart[] = [];
    const messageId = `msg-${i}`;

    // Find traces anchored to this assistant message index OR
    // the preceding user message index (both patterns exist in the codebase).
    const anchored = traceEntries.filter(
      entry => entry.anchorMessageIndex === i || entry.anchorMessageIndex === i - 1,
    );

    // Decompose each ExecutionTrace into flat parts
    for (const entry of anchored) {
      for (const step of entry.trace.steps) {
        // Skip optimistic placeholder steps
        if (step.optimistic) continue;

        // Coordinator reasoning
        if (step.reasoning) {
          parts.push({
            type: 'reasoning',
            id: `legacy-part-${partCounter++}`,
            messageId,
            text: step.reasoning,
            source: 'coordinator',
          } satisfies ReasoningPart);
        }

        // Provider reasoning
        if (step.providerReasoning?.text || step.providerReasoning?.displayText) {
          parts.push({
            type: 'reasoning',
            id: `legacy-part-${partCounter++}`,
            messageId,
            text: step.providerReasoning.displayText || step.providerReasoning.text || '',
            source: 'provider',
            providerReasoning: step.providerReasoning,
          } satisfies ReasoningPart);
        }

        // Tool calls (flat — one ToolPart per tool)
        for (const toolCall of step.toolCalls) {
          parts.push({
            type: 'tool',
            id: `legacy-part-${partCounter++}`,
            messageId,
            tool: toolCall,
            stepNumber: step.step,
          } satisfies ToolPart);
        }
      }
    }

    // Final text part (always present, even if content is empty during streaming)
    if (msg.content || parts.length === 0) {
      parts.push({
        type: 'text',
        id: `legacy-part-${partCounter++}`,
        messageId,
        content: msg.content,
      } satisfies TextPart);
    }

    // Find the preceding user message index
    let userIdx = i - 1;
    while (userIdx >= 0 && messages[userIdx]?.role !== 'user') {
      userIdx--;
    }

    turns.push({
      turnId: `turn-${i}`,
      userMessageIndex: Math.max(0, userIdx),
      assistantMessageIndex: i,
      message: msg,
      parts,
      // Preserve traceId for expansion state key compatibility (ICF-003)
      traceId: anchored.length > 0 ? anchored[0].traceId : undefined,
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
