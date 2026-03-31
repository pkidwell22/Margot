import type { AssistantPart, ReasoningPart, TextPart, ToolPart } from '../types/parts';
import type { ProviderReasoningState, ToolTrace } from '../types/trace';

type RawProviderReasoning = {
  text?: string;
  displayText?: string;
  details?: Array<Record<string, unknown>>;
  isPartial?: boolean;
  hasOpaque?: boolean;
  unlocked?: boolean;
};

type RawToolTrace = {
  callId?: string;
  toolName?: string;
  displayName?: string;
  category?: ToolTrace['category'];
  status?: ToolTrace['status'];
  inputSummary?: string;
  inputFull?: Record<string, unknown>;
  outputSummary?: string;
  outputFull?: unknown;
  outputType?: ToolTrace['outputType'];
  error?: string;
  errorType?: string;
  durationMs?: number;
  tokenUsage?: { input: number; output: number };
  startedAt?: string;
  completedAt?: string;
  parallelGroup?: string | null;
};

type RawTraceStep = {
  step?: number;
  reasoning?: string;
  providerReasoning?: RawProviderReasoning;
  toolCalls?: RawToolTrace[];
};

type RawExecutionTrace = {
  steps?: RawTraceStep[];
};

function asProviderReasoning(raw: RawProviderReasoning): ProviderReasoningState {
  const text = normalizeTraceReasoningText(typeof raw.text === 'string' ? raw.text : '');
  const displayText = normalizeTraceReasoningText(
    typeof raw.displayText === 'string' ? raw.displayText : text,
  );
  return {
    text,
    displayText,
    details: Array.isArray(raw.details) ? raw.details : [],
    isPartial: raw.isPartial === true,
    hasOpaque: raw.hasOpaque === true,
    unlocked: raw.unlocked !== false,
  };
}

function normalizeTraceReasoningText(text: string): string {
  const raw = text || '';
  if (!raw.includes('\n')) return raw.trim();

  const nonEmptyLines = raw.split('\n').map(line => line.trim()).filter(Boolean);
  if (nonEmptyLines.length < 8) return raw.trim();

  const shortLineCount = nonEmptyLines.filter(line => {
    const wordCount = line.split(/\s+/).filter(Boolean).length;
    return wordCount <= 3 && line.length <= 24;
  }).length;

  if (shortLineCount / nonEmptyLines.length < 0.7) {
    return raw.trim();
  }

  return nonEmptyLines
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

function asToolTrace(raw: RawToolTrace, fallbackTimestamp: string): ToolTrace {
  return {
    callId: typeof raw.callId === 'string' ? raw.callId : '',
    toolName: typeof raw.toolName === 'string' ? raw.toolName : '',
    displayName:
      typeof raw.displayName === 'string'
        ? raw.displayName
        : typeof raw.toolName === 'string'
          ? raw.toolName
          : '',
    category: raw.category ?? 'tool',
    status: raw.status ?? 'success',
    inputSummary: typeof raw.inputSummary === 'string' ? raw.inputSummary : '',
    inputFull: raw.inputFull ?? {},
    outputSummary:
      typeof raw.outputSummary === 'string' ? raw.outputSummary : undefined,
    outputFull: raw.outputFull,
    outputType: raw.outputType,
    error: typeof raw.error === 'string' ? raw.error : undefined,
    errorType: typeof raw.errorType === 'string' ? raw.errorType : undefined,
    durationMs: typeof raw.durationMs === 'number' ? raw.durationMs : undefined,
    tokenUsage: raw.tokenUsage,
    startedAt:
      typeof raw.startedAt === 'string' && raw.startedAt.length > 0
        ? raw.startedAt
        : fallbackTimestamp,
    completedAt:
      typeof raw.completedAt === 'string' ? raw.completedAt : undefined,
    parallelGroup: raw.parallelGroup ?? null,
  };
}

export function deserializeTraceFallbackParts(
  rawTrace: unknown,
  messageId: string,
  content: string,
): AssistantPart[] {
  const trace = (rawTrace ?? {}) as RawExecutionTrace;
  const steps = Array.isArray(trace.steps) ? trace.steps : [];
  const parts: AssistantPart[] = [];
  const fallbackTimestamp = new Date(0).toISOString();

  for (let stepIndex = 0; stepIndex < steps.length; stepIndex++) {
    const step = steps[stepIndex];
    const stepNumber = typeof step.step === 'number' ? step.step : stepIndex + 1;

    if (step.providerReasoning) {
      const providerReasoning = asProviderReasoning(step.providerReasoning);
      const text = providerReasoning.displayText || providerReasoning.text || '';
      if (text || providerReasoning.hasOpaque) {
        parts.push({
          type: 'reasoning',
          id: `trace-${messageId}-${parts.length}`,
          messageId,
          text,
          source: 'provider',
          providerReasoning,
        } satisfies ReasoningPart);
      }
    } else if (typeof step.reasoning === 'string' && step.reasoning.trim()) {
      parts.push({
        type: 'reasoning',
        id: `trace-${messageId}-${parts.length}`,
        messageId,
        text: normalizeTraceReasoningText(step.reasoning),
        source: 'coordinator',
      } satisfies ReasoningPart);
    }

    const toolCalls = Array.isArray(step.toolCalls) ? step.toolCalls : [];
    for (const toolCall of toolCalls) {
      parts.push({
        type: 'tool',
        id: `trace-${messageId}-${parts.length}`,
        messageId,
        tool: asToolTrace(toolCall, fallbackTimestamp),
        stepNumber,
      } satisfies ToolPart);
    }
  }

  if (content) {
    parts.push({
      type: 'text',
      id: `trace-${messageId}-${parts.length}`,
      messageId,
      content,
    } satisfies TextPart);
  }

  return parts;
}
