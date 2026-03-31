/**
 * Converts backend-persisted metadata.parts JSON into typed AssistantPart[].
 *
 * This is the canonical deserializer for persisted assistant turn parts.
 * It maps the flat persisted format to the web's typed part interfaces
 * (TextPart, ReasoningPart, ToolPart) with proper id and messageId fields.
 *
 * Ticket: CONV-001
 */

import type {
  AssistantPart,
  TextPart,
  ReasoningPart,
  ToolPart,
} from '../types/parts';
import type { ToolTrace } from '../types/trace';

/* eslint-disable @typescript-eslint/no-explicit-any */

/**
 * Deserialize a backend metadata.parts array into typed AssistantPart[].
 *
 * @param rawParts  The JSON array from message.metadata.parts
 * @param messageId Stable message identifier (e.g. "msg-3") for React keys
 * @returns Typed AssistantPart[] preserving the persisted ordering
 */
export function deserializePersistedParts(
  rawParts: any[],
  messageId: string,
): AssistantPart[] {
  const parts: AssistantPart[] = [];

  for (let i = 0; i < rawParts.length; i++) {
    const raw = rawParts[i];
    if (!raw || typeof raw !== 'object') continue;

    const id = `parts-${messageId}-${i}`;

    switch (raw.type) {
      case 'text':
        parts.push({
          type: 'text',
          id,
          messageId,
          content: raw.content ?? '',
        } satisfies TextPart);
        break;

      case 'reasoning':
        parts.push(deserializeReasoningPart(raw, id, messageId));
        break;

      case 'tool':
        parts.push(deserializeToolPart(raw, id, messageId));
        break;

      // Unknown part types are silently skipped (forward-compatible).
    }
  }

  return parts;
}

// ---------------------------------------------------------------------------
// Internal helpers
// ---------------------------------------------------------------------------

function deserializeReasoningPart(
  raw: any,
  id: string,
  messageId: string,
): ReasoningPart {
  const source: 'coordinator' | 'provider' =
    raw.source === 'provider' ? 'provider' : 'coordinator';

  const part: ReasoningPart = {
    type: 'reasoning',
    id,
    messageId,
    text: raw.text ?? '',
    source,
  };

  // Construct minimal ProviderReasoningState for provider reasoning
  // so downstream rendering components have the shape they expect.
  if (source === 'provider') {
    part.providerReasoning = {
      text: raw.text ?? '',
      displayText: raw.text ?? '',
      details: [],
      isPartial: false,
      hasOpaque: raw.hasOpaque === true,
      unlocked: true,
    };
  }

  return part;
}

function deserializeToolPart(
  raw: any,
  id: string,
  messageId: string,
): ToolPart {
  const tool: ToolTrace = {
    callId: raw.callId ?? '',
    toolName: raw.toolName ?? '',
    displayName: raw.displayName ?? raw.toolName ?? '',
    category: raw.category ?? 'tool',
    status: raw.status ?? 'success',
    inputSummary: raw.inputSummary ?? '',
    inputFull: {},
    startedAt: '',
    ...(raw.outputSummary != null ? { outputSummary: raw.outputSummary } : {}),
    ...(raw.outputType != null ? { outputType: raw.outputType } : {}),
    ...(raw.durationMs != null ? { durationMs: raw.durationMs } : {}),
    ...(raw.error != null ? { error: raw.error } : {}),
    ...(raw.errorType != null ? { errorType: raw.errorType } : {}),
  };

  return {
    type: 'tool',
    id,
    messageId,
    tool,
    stepNumber: raw.step ?? 0,
  };
}
