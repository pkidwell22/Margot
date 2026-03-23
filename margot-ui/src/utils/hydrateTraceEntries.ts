/**
 * hydrateTraceEntries.ts
 *
 * Pure utility for reconstructing ConversationTraceEntry[] from backend
 * message metadata. Extracted from useChat.ts so it can be tested without
 * importing the hook module and its store side effects.
 *
 * Ticket: ICF-004
 */

import type { ConversationTraceEntry, ExecutionTrace } from '../types/trace';

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

export type StoredConversationMessage = {
  role: string;
  content: string;
  timestamp: string;
  metadata?: any;
};

// ---------------------------------------------------------------------------
// Type guard
// ---------------------------------------------------------------------------

function isExecutionTrace(value: unknown): value is ExecutionTrace {
  if (!value || typeof value !== 'object') return false;
  const trace = value as Partial<ExecutionTrace>;
  return typeof trace.traceId === 'string' && Array.isArray(trace.steps) && Array.isArray(trace.subagents);
}

// ---------------------------------------------------------------------------
// Hydration
// ---------------------------------------------------------------------------

/**
 * Reconstruct ConversationTraceEntry[] from backend message metadata.
 *
 * Walks stored messages, tracks visible message indices, and extracts
 * ExecutionTrace objects from assistant message metadata. Also repairs
 * legacy reasoning formatting for traces persisted before the backend
 * extracted text from reasoning detail objects.
 */
export function hydrateConversationTraceEntries(messages: StoredConversationMessage[]): ConversationTraceEntry[] {
  const traceEntries: ConversationTraceEntry[] = [];
  let anchorMessageIndex: number | null = null;
  let visibleMessageIndex = -1;

  for (const message of messages) {
    const isSynthesisMessage = message.metadata?.type === 'synthesis';

    if (message.role === 'user' && !isSynthesisMessage) {
      visibleMessageIndex += 1;
      anchorMessageIndex = visibleMessageIndex;
      continue;
    }

    if (message.role === 'assistant' && !isSynthesisMessage) {
      visibleMessageIndex += 1;

      const trace = message.metadata?.trace;
      if (anchorMessageIndex != null && isExecutionTrace(trace)) {
        traceEntries.push({
          traceId: trace.traceId,
          anchorMessageIndex,
          trace,
        });
      }
    }
  }

  // Repair: for traces persisted before the backend extracted text from
  // reasoning.text/reasoning.summary detail objects, replay the extraction
  // so restored traces show readable reasoning instead of "redacted" notices.
  for (const entry of traceEntries) {
    for (const step of entry.trace.steps) {
      const pr = step.providerReasoning;
      if (pr && !pr.text && pr.details?.length) {
        let extracted = '';
        for (const d of pr.details) {
          if (d.type === 'reasoning.text' && d.text) {
            extracted = extracted ? `${extracted} ${d.text}` : d.text;
          } else if (d.type === 'reasoning.summary' && d.summary) {
            extracted = extracted ? `${extracted}\n${d.summary}` : d.summary;
          }
        }
        if (extracted) {
          pr.text = extracted;
        }
      }

      if (pr?.text) {
        pr.text = repairLegacyReasoningFormatting(pr.text);
        const displayText = getMeaningfulProviderReasoning(pr.text, pr.unlocked === true);
        if (displayText) {
          pr.displayText = displayText;
          pr.unlocked = true;
        }
      }
    }
  }

  return traceEntries;
}

// ---------------------------------------------------------------------------
// Legacy reasoning repair helpers
// ---------------------------------------------------------------------------

function repairLegacyReasoningFormatting(text: string): string {
  const raw = text || '';
  if (!raw.includes('\n')) return raw;

  const lines = raw.split('\n');
  const nonEmptyLines = lines.filter(line => line.trim().length > 0);
  if (nonEmptyLines.length < 8) return raw;

  const shortLineCount = nonEmptyLines.filter(line => {
    const trimmed = line.trim();
    const wordCount = trimmed.split(/\s+/).filter(Boolean).length;
    return wordCount <= 3 && trimmed.length <= 24;
  }).length;

  const shortLineRatio = shortLineCount / nonEmptyLines.length;
  if (shortLineRatio < 0.7) return raw;

  return nonEmptyLines
    .map(line => line.trim())
    .filter(Boolean)
    .join(' ')
    .replace(/\s+([.,!?;:])/g, '$1')
    .replace(/([("'])\s+/g, '$1')
    .replace(/\s+([)"])/g, '$1')
    .replace(/[\u2018\u2019]/g, "'")
    .replace(/[\u2013\u2014\u2212\u2011]/g, '-')
    .replace(/[\u00a0\u2000-\u200b\u202f\u2060\ufeff]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

function getMeaningfulProviderReasoning(text: string | undefined, unlocked = false): string | null {
  const normalized = repairLegacyReasoningFormatting(text || '').trim();
  if (!normalized) return null;

  const stripped = normalized.replace(/^['"`]+|['"`]+$/g, '').trim();
  const wordCount = stripped.split(/\s+/).filter(Boolean).length;

  if (unlocked) {
    if (wordCount < 2 && stripped.length < 10) return null;
    return stripped;
  }

  if (stripped.endsWith('?') && wordCount <= 12) return null;
  if (wordCount < 7 && stripped.length < 40) return null;
  if (!/[.!?]/.test(stripped) && wordCount < 10) return null;

  return stripped;
}
