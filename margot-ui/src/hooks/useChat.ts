import { useState, useCallback, useRef, useEffect } from 'react';
import { Message, Conversation } from '../types';
import { getToolMessage } from '../utils/toolMessages';
import { getUserId } from '../utils/userManager';
import { fetchConversationMessages } from '../services/conversationsApi';
import { useConversationStore } from '../store/conversationStore';
import { logger } from '../utils/logger';
import {
  getEndpointUrl,
  buildRequestBody,
  openStreamConnection,
  getDeepResearchContinueUrl,
  getDeepResearchStreamUrl,
  UnsupportedModelError,
} from '../utils/chatStreamTransport';
import { splitSSEBuffer, parseSSELine, classifyEvent } from '../utils/chatEventParser';
import { useTrace } from './useTrace';
import {
  appendAssistantContent,
  updateReasoningBlocks,
  updateWithImages,
  updateWithVideo,
  updateWithSearchImages,
  updateWithError,
  updateWithSearchState,
  updateAssistantModel,
  resolveConversationType,
} from '../utils/chatStateHelpers';
import type { ConversationTraceEntry, ExecutionTrace } from '../types/trace';

type StoredConversationMessage = {
  role: string;
  content: string;
  timestamp: string;
  metadata?: any;
};

function isExecutionTrace(value: unknown): value is ExecutionTrace {
  if (!value || typeof value !== 'object') return false;

  const trace = value as Partial<ExecutionTrace>;
  return typeof trace.traceId === 'string' && Array.isArray(trace.steps) && Array.isArray(trace.subagents);
}

function hydrateConversationTraceEntries(messages: StoredConversationMessage[]): ConversationTraceEntry[] {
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

function mapStoredMessages(messages: StoredConversationMessage[]): Message[] {
  return messages
    .filter(msg => {
      if (msg.role !== 'user' && msg.role !== 'assistant') return false;
      if (msg.metadata?.type === 'synthesis') return false;
      return true;
    })
    .map(msg => {
      const message: Message = {
        role: msg.role as 'user' | 'assistant',
        content: msg.content,
        timestamp: new Date(msg.timestamp),
        model: typeof msg.metadata?.model === 'string' ? msg.metadata.model : undefined,
      };

      if (msg.metadata?.streamInterrupted) {
        message.interrupted = true;
        if (typeof msg.metadata?.streamInterruptionReason === 'string') {
          message.interruptionReason = msg.metadata.streamInterruptionReason;
        }
      }

      if (msg.metadata?.images) {
        message.images = msg.metadata.images;
      }

      if (msg.metadata?.video) {
        message.video = msg.metadata.video;
      }

      if (msg.metadata?.searchImages) {
        message.searchImages = msg.metadata.searchImages;
      }

      return message;
    });
}

export interface UseChatOptions {
  onConversationUpdate?: (conversationId: string) => void;
  selectedModel?: string | null;
  onModelReset?: () => void;
}

export interface StatusInfo {
  status: string;
  detail: string;
}

export type StreamState = 'idle' | 'connecting' | 'streaming' | 'completing' | 'failed';

function getOptimisticStatusInfo(options: {
  useDeepResearch: boolean;
  useDeepResearchV2: boolean;
  useNanoBanana: boolean;
  useVeo: boolean;
  useSora2: boolean;
}): StatusInfo {
  if (options.useDeepResearchV2) {
    return { status: 'starting', detail: 'Starting deep research...' };
  }

  if (options.useDeepResearch) {
    return { status: 'starting', detail: 'Starting research...' };
  }

  if (options.useNanoBanana) {
    return { status: 'starting', detail: 'Starting image generation...' };
  }

  if (options.useVeo) {
    return { status: 'starting', detail: 'Starting video generation...' };
  }

  if (options.useSora2) {
    return { status: 'starting', detail: 'Starting video generation...' };
  }

  return { status: 'tool_call', detail: '' };
}

// V2 Light Research types
export type ResearchPhase = 'planning' | 'researching' | 'synthesizing' | 'complete' | 'failed';

export interface SubtopicProgress {
  id: string;
  title: string;
  status: 'pending' | 'running' | 'complete' | 'error';
  sources: number;
  facts: number;
}

export interface LightResearchProgress {
  isActive: boolean;
  phase: ResearchPhase;
  progressPercent: number;
  sourcesFound: number;
  factsExtracted: number;
  subtopics: SubtopicProgress[];
  currentSubtopic?: string;
  message?: string;
  error?: string;
}

// Deep Research V2 agent progress tracking (4 independent researchers)
export type DeepResearchV2Phase = 'idle' | 'qualifying' | 'angle_generation' | 'round_1' | 'summary_extraction' | 'round_2' | 'synthesis' | 'complete' | 'error';

export interface DeepResearchV2Agent {
  agentId: string;
  model: string;
  angleTitle: string;
  status: 'pending' | 'running' | 'complete' | 'error';
  searchesCompleted: number;
  sourcesFound: number;
  factsExtracted: number;
  reportWordCount: number;
  reportContent: string;  // Streaming report content
  error?: string;
}

export interface DeepResearchV2Progress {
  isActive: boolean;
  researchId: string | null;
  phase: DeepResearchV2Phase;
  progress: number;
  message: string;
  originalQuery: string;
  triggerMessageIndex: number | null;  // Index of the message that triggered the research
  clarificationQuestions: string[];
  angles: Array<{ angleId: number; title: string; description: string; assignedAgent: string }>;
  agents: Record<string, DeepResearchV2Agent>;
  totalSources: number;
  totalFindings: number;
  elapsedSeconds: number;
  synthesisText: string | null;
  consensusPoints: string[];
  disagreements: string[];
  keyInsights: string[];
  error: string | null;
}

// Initial state for V2 Light Research
const initialLightResearchProgress: LightResearchProgress = {
  isActive: false,
  phase: 'planning',
  progressPercent: 0,
  sourcesFound: 0,
  factsExtracted: 0,
  subtopics: [],
};

// Initial state for Deep Research V2
const initialDeepResearchV2Progress: DeepResearchV2Progress = {
  isActive: false,
  researchId: null,
  phase: 'idle',
  progress: 0,
  message: '',
  originalQuery: '',
  triggerMessageIndex: null,
  clarificationQuestions: [],
  angles: [],
  agents: {},
  totalSources: 0,
  totalFindings: 0,
  elapsedSeconds: 0,
  synthesisText: null,
  consensusPoints: [],
  disagreements: [],
  keyInsights: [],
  error: null,
};

// localStorage helpers for light research progress persistence
const LIGHT_RESEARCH_STORAGE_KEY = 'lightResearchProgress';

const saveLightResearchProgress = (convId: string, progress: LightResearchProgress) => {
  try {
    const stored = JSON.parse(localStorage.getItem(LIGHT_RESEARCH_STORAGE_KEY) || '{}');
    stored[convId] = progress;
    localStorage.setItem(LIGHT_RESEARCH_STORAGE_KEY, JSON.stringify(stored));
  } catch (e) {
    logger.warn('[LIGHT_RESEARCH] Failed to save progress to localStorage:', e);
  }
};

const loadLightResearchProgress = (convId: string): LightResearchProgress | null => {
  try {
    const stored = JSON.parse(localStorage.getItem(LIGHT_RESEARCH_STORAGE_KEY) || '{}');
    return stored[convId] || null;
  } catch (e) {
    logger.warn('[LIGHT_RESEARCH] Failed to load progress from localStorage:', e);
    return null;
  }
};

// localStorage helpers for Deep Research V2 progress persistence
const DEEP_RESEARCH_V2_STORAGE_KEY = 'deepResearchV2Progress';
const TRACE_STORAGE_KEY = 'conversationTrace';

const saveDeepResearchV2Progress = (convId: string, progress: DeepResearchV2Progress) => {
  try {
    const stored = JSON.parse(localStorage.getItem(DEEP_RESEARCH_V2_STORAGE_KEY) || '{}');
    stored[convId] = progress;
    localStorage.setItem(DEEP_RESEARCH_V2_STORAGE_KEY, JSON.stringify(stored));
  } catch (e) {
    logger.warn('[DEEP_RESEARCH_V2] Failed to save progress to localStorage:', e);
  }
};

const loadDeepResearchV2Progress = (convId: string): DeepResearchV2Progress | null => {
  try {
    const stored = JSON.parse(localStorage.getItem(DEEP_RESEARCH_V2_STORAGE_KEY) || '{}');
    return stored[convId] || null;
  } catch (e) {
    logger.warn('[DEEP_RESEARCH_V2] Failed to load progress from localStorage:', e);
    return null;
  }
};

const saveConversationTraces = (convId: string, traces: ConversationTraceEntry[]) => {
  try {
    const stored = JSON.parse(localStorage.getItem(TRACE_STORAGE_KEY) || '{}');
    stored[convId] = traces;
    localStorage.setItem(TRACE_STORAGE_KEY, JSON.stringify(stored));
  } catch (e) {
    logger.warn('[TRACE] Failed to save trace to localStorage:', e);
  }
};

const loadConversationTraces = (convId: string): ConversationTraceEntry[] => {
  try {
    const stored = JSON.parse(localStorage.getItem(TRACE_STORAGE_KEY) || '{}');
    const traces = stored[convId];
    return Array.isArray(traces) ? traces : [];
  } catch (e) {
    logger.warn('[TRACE] Failed to load trace from localStorage:', e);
    return [];
  }
};

export const useChat = (options?: UseChatOptions) => {
  const [messages, setMessages] = useState<Message[]>([]);
  const [streamState, setStreamState] = useState<StreamState>('idle');
  const [toolStatus, setToolStatus] = useState<string | null>(null);
  const [statusInfo, setStatusInfo] = useState<StatusInfo | null>(null);
  const [conversationId, setConversationId] = useState<string | null>(null);  // Start null, client generates on first message

  // Access conversation store for instant sidebar updates
  const addConversation = useConversationStore((state) => state.addConversation);
  const updateConversationLocal = useConversationStore((state) => state.updateConversationLocal);
  const setStreamingConversationId = useConversationStore((state) => state.setStreamingConversationId);

  // Interactive reasoning trace state
  const { trace, traceSummary, handleTraceEvent, resetTrace, finalizeTrace, restoreTrace, hasTrace, isTracing } = useTrace();
  const [traceEntries, setTraceEntries] = useState<ConversationTraceEntry[]>([]);
  const [hasMoreMessages, setHasMoreMessages] = useState(false);
  const [olderMessagesCursor, setOlderMessagesCursor] = useState<string | null>(null);
  const [isLoadingOlderMessages, setIsLoadingOlderMessages] = useState(false);
  const activeTraceAnchorRef = useRef<number | null>(null);

  // Light Research V2 progress state - tracks dynamic subtopics
  const [lightResearchProgress, setLightResearchProgress] = useState<LightResearchProgress>(initialLightResearchProgress);

  // Deep Research V2 progress state - tracks 4 independent researchers with cross-pollination
  const [deepResearchV2Progress, setDeepResearchV2Progress] = useState<DeepResearchV2Progress>(initialDeepResearchV2Progress);
  const deepResearchV2StartTimeRef = useRef<number | null>(null);
  const isStreaming = streamState !== 'idle' && streamState !== 'failed';

  const messagesRef = useRef<Message[]>([]);
  // Use lazy initialization to prevent getUserId() from running on every render
  const userIdRef = useRef<string | null>(null);
  if (userIdRef.current === null) {
    userIdRef.current = getUserId();
  }
  const { onConversationUpdate, selectedModel, onModelReset } = options || {};

  // Persist light research progress to localStorage when it changes
  useEffect(() => {
    if (conversationId && lightResearchProgress.isActive) {
      saveLightResearchProgress(conversationId, lightResearchProgress);
    }
  }, [conversationId, lightResearchProgress]);

  // Persist Deep Research V2 progress to localStorage when it changes
  useEffect(() => {
    if (conversationId && deepResearchV2Progress.isActive) {
      saveDeepResearchV2Progress(conversationId, deepResearchV2Progress);
    }
  }, [conversationId, deepResearchV2Progress]);

  // Persist all conversation trace entries so they survive reloads.
  useEffect(() => {
    if (conversationId) {
      saveConversationTraces(conversationId, traceEntries);
    }
  }, [conversationId, traceEntries]);

  useEffect(() => {
    if (!trace || activeTraceAnchorRef.current == null) return;

    const nextEntry: ConversationTraceEntry = {
      traceId: trace.traceId,
      anchorMessageIndex: activeTraceAnchorRef.current,
      trace,
    };

    setTraceEntries((prev) => {
      const existingIndex = prev.findIndex((entry) => entry.traceId === trace.traceId);
      if (existingIndex === -1) {
        return [...prev, nextEntry].sort((a, b) => a.anchorMessageIndex - b.anchorMessageIndex);
      }

      const updated = [...prev];
      updated[existingIndex] = nextEntry;
      return updated;
    });
  }, [trace]);

  const reanchorActiveTraceToAssistant = useCallback((nextMessages: Message[]) => {
    const assistantIndex = nextMessages.length - 1;
    if (assistantIndex < 0 || nextMessages[assistantIndex]?.role !== 'assistant') return;
    if (activeTraceAnchorRef.current === assistantIndex) return;

    const activeTrace = trace;
    const traceHasToolActivity = Boolean(
      activeTrace?.steps?.some((step) => (step.toolCalls?.length || 0) > 0)
    );
    if (traceHasToolActivity) {
      return;
    }

    activeTraceAnchorRef.current = assistantIndex;

    const currentTraceId = activeTrace?.traceId;
    if (!currentTraceId) return;

    setTraceEntries((prev) => {
      let changed = false;
      const updated = prev.map((entry) => {
        if (entry.traceId !== currentTraceId || entry.anchorMessageIndex === assistantIndex) {
          return entry;
        }
        changed = true;
        return { ...entry, anchorMessageIndex: assistantIndex };
      });
      return changed
        ? [...updated].sort((a, b) => a.anchorMessageIndex - b.anchorMessageIndex)
        : prev;
    });
  }, [trace]);

  // Deep Research V2 elapsed time timer
  useEffect(() => {
    // Only run timer when research is active and not in terminal states
    const isActivePhase = deepResearchV2Progress.isActive &&
      !['idle', 'complete', 'error'].includes(deepResearchV2Progress.phase);

    if (!isActivePhase) {
      return;
    }

    // Update elapsed time every second
    const intervalId = setInterval(() => {
      if (deepResearchV2StartTimeRef.current) {
        const elapsed = (Date.now() - deepResearchV2StartTimeRef.current) / 1000;
        setDeepResearchV2Progress(prev => ({
          ...prev,
          elapsedSeconds: elapsed,
        }));
      }
    }, 1000);

    return () => clearInterval(intervalId);
  }, [deepResearchV2Progress.isActive, deepResearchV2Progress.phase]);

  // Keep ref in sync with state
  const updateMessages = (newMessages: Message[]) => {
    messagesRef.current = newMessages;
    setMessages(newMessages);
  };

  const sendMessage = useCallback(async (
    content: string,
    enableReasoning: boolean = false,
    useNanoBanana: boolean = false,
    attachedImageData?: string[],  // Base64-encoded images for editing (Nano Banana) or video generation (Veo)
    useDeepResearch: boolean = false,  // Route to Light Research orchestrator (Part 2)
    useVeo: boolean = false,  // Route to Veo 3.1 video generation
    useDeepResearchV2: boolean = false,  // Route to Deep Research V2 orchestrator (Part 3)
    useSora2: boolean = false,  // Route to Sora 2 video generation
    attachmentRefs?: Array<{ id: string; filename: string; mimeType: string }>,  // File references for server-side resolution
    manualSkillNames?: string[],
    reasoningLevel?: string,  // "default"|"none"|"low"|"medium"|"high"|"xhigh"
    internetProvider?: string,  // "firecrawl"|"brave"
  ) => {
    logger.debug('[STREAM] ========== sendMessage called ==========');
    logger.debug('[STREAM] Content:', content);
    logger.debug('[STREAM] isStreaming:', isStreaming);
    logger.debug('[STREAM] useNanoBanana:', useNanoBanana);
    logger.debug('[STREAM] useDeepResearch (Light):', useDeepResearch);
    logger.debug('[STREAM] useDeepResearchV2:', useDeepResearchV2);
    logger.debug('[STREAM] useVeo:', useVeo);
    logger.debug('[STREAM] useSora2:', useSora2);
    logger.debug('[STREAM] attachedImageData:', attachedImageData?.length || 0, 'images');
    logger.debug('[STREAM] attachmentRefs:', attachmentRefs?.length || 0, 'refs');

    if (!content.trim() || isStreaming) {
      logger.debug('[STREAM] Message rejected:', { reason: !content.trim() ? 'empty' : 'already streaming' });
      return;
    }

    const trimmedContent = content.trim();
    const t_send_start = performance.now();
    logger.debug('[TIMING] sendMessage start', { t: t_send_start });
    logger.debug('[STREAM] Starting stream for message:', trimmedContent.substring(0, 50) + '...');

    // Add user message
    const userMessage: Message = {
      role: 'user',
      content: trimmedContent,
      timestamp: new Date()
    };
    const messagesToSend = [...messagesRef.current, userMessage];
    updateMessages(messagesToSend);
    activeTraceAnchorRef.current = messagesToSend.length - 1;

    // Determine endpoint based on mode
    const endpoint = getEndpointUrl();
    logger.debug('[STREAM] Using endpoint:', endpoint);

    setStreamState('connecting');
    resetTrace();
    setStatusInfo(
      getOptimisticStatusInfo({
        useDeepResearch,
        useDeepResearchV2,
        useNanoBanana,
        useVeo,
        useSora2,
      })
    );
    let assistantMessage = '';
    const reasoningBlocks: string[] = [];  // Track reasoning blocks for coding mode
    let chunkCount = 0;
    let lineCount = 0;
    let activeConversationId = conversationId;  // Track conversation ID for this request
    const streamAbortController = new AbortController();
    let idleTimeoutHandle: number | null = null;
    const clearIdleTimeout = () => {
      if (idleTimeoutHandle != null) {
        window.clearTimeout(idleTimeoutHandle);
        idleTimeoutHandle = null;
      }
    };

    const resetIdleTimeout = () => {
      // No-op: idle timeout disabled. Backend heartbeats (15s) keep the
      // SSE connection alive. If the backend dies, the reader will get
      // an error or done=true naturally. Fixed timeouts kill legitimate
      // slow tool calls (PageSpeed, GA4 reports, etc.).
    };

    // Generate client-side UUID for new conversations (instant sidebar appearance)
    if (!activeConversationId) {
      activeConversationId = crypto.randomUUID();
      setConversationId(activeConversationId);
      logger.debug('[STREAM] Generated client conversation ID:', activeConversationId);

      // Immediately add to sidebar with temp title (first 40 chars of prompt)
      const tempTitle = trimmedContent.slice(0, 40) + (trimmedContent.length > 40 ? '...' : '');
      const now = new Date().toISOString();
      const tempConversationType = resolveConversationType({
        useNanoBanana, useVeo, useDeepResearchV2, useDeepResearch,
      });
      const tempConversation: Conversation = {
        id: activeConversationId,
        title: tempTitle,
        preview_text: trimmedContent.slice(0, 100),
        is_pinned: false,
        pin_order: null,
        last_message_at: now,
        message_count: 1,
        created_at: now,
        conversation_type: tempConversationType,
      };
      addConversation(tempConversation);
      logger.debug('[STREAM] Added temp conversation to sidebar:', tempConversation.id);
    }

    setStreamingConversationId(activeConversationId);
    updateConversationLocal(activeConversationId, {
      preview_text: trimmedContent.slice(0, 100),
      last_message_at: new Date().toISOString(),
      status: null,
    });

    // Initialize light research V2 progress if enabled
    if (useDeepResearch) {
      logger.debug('[STREAM] Initializing light research V2 progress tracking');
      setLightResearchProgress({
        ...initialLightResearchProgress,
        isActive: true,
      });
    }

    // Initialize Deep Research V2 progress if enabled
    if (useDeepResearchV2) {
      logger.debug('[STREAM] Initializing Deep Research V2 progress tracking');
      deepResearchV2StartTimeRef.current = Date.now();
      // Track the index of the user message that triggered the research
      const triggerIndex = messagesToSend.length - 1;
      logger.debug('[STREAM] Deep Research V2 trigger message index:', triggerIndex);
      setDeepResearchV2Progress({
        ...initialDeepResearchV2Progress,
        isActive: true,
        originalQuery: trimmedContent,
        triggerMessageIndex: triggerIndex,
        phase: 'qualifying',
        message: 'Analyzing your research query...',
      });
    }

    try {
      logger.debug('[STREAM] Fetching from:', endpoint);
      logger.debug('[STREAM] Using fetch function: Browser (native fetch)');
      logger.debug('[STREAM] User ID:', userIdRef.current);
      logger.debug('[STREAM] Conversation ID:', activeConversationId);

      // Build request body based on mode
      const requestBody = buildRequestBody({
        messages: messagesToSend.map(m => ({ role: m.role, content: m.content })),
        userId: userIdRef.current!,
        conversationId: activeConversationId!,
        enableReasoning,
        useNanoBanana,
        useDeepResearch,
        useDeepResearchV2,
        useVeo,
        useSora2,
        attachedImageData,
        attachmentRefs,
        manualSkillNames,
        model: selectedModel || undefined,
        reasoningLevel,
        internetProvider,
      });
      logger.debug('[STREAM] Model:', selectedModel || '(default)');
      logger.debug('[STREAM] Reasoning enabled:', enableReasoning);
      logger.debug('[STREAM] Nano Banana enabled:', useNanoBanana);
      logger.debug('[STREAM] Deep Research enabled:', useDeepResearch);
      logger.debug('[STREAM] Veo enabled:', useVeo);
      logger.debug('[STREAM] Attached images:', attachedImageData?.length || 0);

      logger.debug('[TIMING] before openStreamConnection', { elapsed_ms: performance.now() - t_send_start });
      resetIdleTimeout();
      const response = await openStreamConnection(endpoint, requestBody, streamAbortController.signal);

      logger.debug('[TIMING] headers received', { elapsed_ms: performance.now() - t_send_start });
      logger.debug('[STREAM] Response status:', response.status, response.statusText);
      logger.debug('[STREAM] Response headers:', response.headers);
      logger.debug('[STREAM] Response body type:', typeof response.body);
      logger.debug('[STREAM] Response body:', response.body);

      // Read conversation ID from response header
      const serverConversationId = response.headers.get('X-Conversation-ID');
      logger.debug('[STREAM] DEBUG: X-Conversation-ID header =', serverConversationId);
      if (serverConversationId) {
        logger.debug('[STREAM] Server returned conversation ID:', serverConversationId);
        activeConversationId = serverConversationId;  // Update local variable
        setConversationId(serverConversationId);
        setStreamingConversationId(serverConversationId);
      } else {
        logger.debug('[STREAM] WARNING: No X-Conversation-ID header in response!');
      }

      // response.ok check handled by openStreamConnection()
      const reader = response.body?.getReader();
      if (!reader) {
        logger.error('[STREAM] Response body is not readable');
        logger.error('[STREAM] Attempting to read as text instead...');
        const text = await response.text();
        logger.error('[STREAM] Got text response:', text.substring(0, 200));
        throw new Error('Response body is not readable - streaming not supported');
      }

      logger.debug('[STREAM] Reader obtained, starting to read stream...');
      const decoder = new TextDecoder();

      // Add empty assistant message for streaming
      updateMessages([...messagesRef.current, {
        role: 'assistant',
        content: '',
        timestamp: new Date()
      }]);

      let streamDone = false;
      let buffer = ''; // Buffer for incomplete lines across chunks
      let t_first_sse_logged = false;
      let t_first_content_logged = false;
      let lastContentSeq = 0;

      try {
        while (true) {
          logger.debug(`[STREAM] Reading chunk #${++chunkCount}...`);
          const { done, value } = await reader.read();
          clearIdleTimeout();

          if (done) {
            logger.debug('[STREAM] [OK] Stream complete (done=true)');
            streamDone = true;
            break;
          }

          resetIdleTimeout();

          logger.debug(`[STREAM] Chunk #${chunkCount} received, length:`, value?.length || 0);
          const chunk = decoder.decode(value, { stream: true });
          logger.debug(`[STREAM] Decoded chunk (first 200 chars):`, chunk.substring(0, 200));

          // Append to buffer and split by double newline (SSE event separator)
          buffer += chunk;
          const { lines, remainder } = splitSSEBuffer(buffer);
          buffer = remainder;
          logger.debug(`[STREAM] Processing ${lines.length} lines`);

          for (const line of lines) {
            lineCount++;
            const lineResult = parseSSELine(line);
            if (lineResult.kind === 'skip') continue;
            if (lineResult.kind === 'done') {
              logger.debug('[STREAM] [OK] Received [DONE] signal');
              streamDone = true;
              break;
            }
            if (lineResult.kind === 'error') {
              logger.error(`[STREAM] [ERROR] Parse error on line #${lineCount}:`, lineResult.error);
              logger.error(`[STREAM] Raw data that failed to parse:`, lineResult.raw);
              continue;
            }

            {
              // eslint-disable-next-line @typescript-eslint/no-explicit-any
              const parsed = lineResult.data as any;
              const eventType = classifyEvent(parsed);
              if (!t_first_sse_logged) {
                logger.debug('[TIMING] first SSE event parsed', { elapsed_ms: performance.now() - t_send_start });
                t_first_sse_logged = true;
                setStreamState('streaming');
              }
              logger.debug(`[STREAM] Line #${lineCount} - parsed JSON:`, JSON.stringify(parsed).substring(0, 200));

                if (eventType === 'heartbeat') {
                  logger.debug('[STREAM] [HEARTBEAT] Received keepalive event');
                  continue;
                }

                // Handle trace events (interactive reasoning traces)
                if (parsed.type === 'trace') {
                  handleTraceEvent(parsed as any);
                  continue;
                }

                // Handle new status event format (type: "status")
                if (parsed.type === 'status') {
                  logger.debug(`[STREAM] [STATUS] ${parsed.status}: ${parsed.detail}`);
                  setStatusInfo({
                    status: parsed.status,
                    detail: parsed.detail || ''
                  });
                  // Also set legacy toolStatus for backward compatibility
                  setToolStatus(parsed.detail || parsed.status);

                  if (parsed.conversation_id) {
                    logger.debug('[STREAM] Got conversation ID from status:', parsed.conversation_id);
                    activeConversationId = parsed.conversation_id;
                    setConversationId(parsed.conversation_id);
                  }
                  continue;
                }

                // Handle title update event (auto-generated title from backend)
                if (parsed.type === 'title_update') {
                  logger.debug('[STREAM] [TITLE_UPDATE] New title:', parsed.title);
                  if (parsed.conversation_id && parsed.title) {
                    updateConversationLocal(parsed.conversation_id, { title: parsed.title });
                  }
                  continue;
                }

                // Handle V2 Light Research progress events
                if (parsed.type === 'research_progress') {
                  const data = parsed.data || {};
                  logger.debug(`[STREAM] [LIGHT_RESEARCH_V2] ${data.state}: ${data.message}`);

                  // Parse subtopics if present (handles both string array and object array)
                  const subtopics: SubtopicProgress[] = (data.subtopics || []).map((st: any, idx: number) => {
                    if (typeof st === 'string') {
                      return {
                        id: `subtopic_${idx}`,
                        title: st,
                        status: 'pending' as const,
                        sources: 0,
                        facts: 0,
                      };
                    }
                    return {
                      id: st.id || `subtopic_${idx}`,
                      title: st.title || 'Subtopic',
                      status: st.status || 'pending',
                      sources: st.sources || st.new_sources || 0,
                      facts: st.facts || st.new_facts || 0,
                    };
                  });

                  setLightResearchProgress(prev => ({
                    isActive: true,
                    phase: (data.state || prev.phase) as ResearchPhase,
                    progressPercent: data.progress_percent ?? prev.progressPercent,
                    sourcesFound: data.sources_found ?? prev.sourcesFound,
                    factsExtracted: data.facts_extracted ?? prev.factsExtracted,
                    subtopics: subtopics.length > 0 ? subtopics : prev.subtopics,
                    currentSubtopic: data.current_subtopic || data.subtopic,
                    message: data.message,
                    error: data.error,
                  }));
                  continue;
                }

                // ====== DEEP RESEARCH V2 EVENT HANDLERS ======

                // Handle Deep Research V2 qualifying (initial status)
                if (parsed.type === 'deep_v2_qualifying') {
                  logger.debug(`[STREAM] [DEEP_V2] Qualifying phase started for research ${parsed.research_id}`);
                  setDeepResearchV2Progress(prev => ({
                    ...prev,
                    isActive: true,
                    researchId: parsed.research_id || prev.researchId,
                    originalQuery: parsed.query || prev.originalQuery,
                    phase: 'qualifying' as DeepResearchV2Phase,
                    message: 'Analyzing your research query...',
                    progress: 5,
                  }));
                  continue;
                }

                // Handle Deep Research V2 clarification needed
                if (parsed.type === 'deep_v2_clarification') {
                  logger.debug(`[STREAM] [DEEP_V2] Clarification needed: ${parsed.questions?.length || 0} questions`);
                  setDeepResearchV2Progress(prev => ({
                    ...prev,
                    isActive: true,
                    researchId: parsed.research_id || prev.researchId,
                    phase: 'qualifying' as DeepResearchV2Phase,
                    clarificationQuestions: parsed.questions || [],
                    message: parsed.message || 'Please answer the following questions to help focus the research:',
                    progress: 5,
                  }));
                  setStreamState('idle');
                  continue;
                }

                // Handle Deep Research V2 angles generated
                if (parsed.type === 'deep_v2_angles_generated') {
                  logger.debug(`[STREAM] [DEEP_V2] Angles generated:`, parsed.angles);
                  setDeepResearchV2Progress(prev => ({
                    ...prev,
                    researchId: parsed.research_id || prev.researchId,
                    phase: 'angle_generation' as DeepResearchV2Phase,
                    angles: (parsed.angles || []).map((a: any) => ({
                      angleId: a.angle_id,
                      title: a.title,
                      description: a.description,
                      assignedAgent: a.assigned_agent || '',
                    })),
                    message: parsed.reasoning || 'Research angles generated',
                    progress: 10,
                  }));
                  continue;
                }

                // Handle Deep Research V2 Round 1 started
                if (parsed.type === 'deep_v2_round1_started') {
                  logger.debug(`[STREAM] [DEEP_V2] Round 1 started: ${parsed.agent_count} agents`);
                  setDeepResearchV2Progress(prev => ({
                    ...prev,
                    phase: 'round_1' as DeepResearchV2Phase,
                    message: `Starting Round 1: ${parsed.agent_count} researchers`,
                    progress: 15,
                  }));
                  continue;
                }

                // Handle Deep Research V2 agent started
                if (parsed.type === 'deep_v2_agent_started') {
                  const agentId = `agent_${parsed.agent_id}`;
                  logger.debug(`[STREAM] [DEEP_V2] Agent ${parsed.agent_id} started: ${parsed.angle_title}`);
                  setDeepResearchV2Progress(prev => {
                    // Preserve any existing counts from events that may have arrived first
                    const existingAgent = prev.agents[agentId];
                    return {
                      ...prev,
                      agents: {
                        ...prev.agents,
                        [agentId]: {
                          agentId,
                          model: parsed.model || '',
                          angleTitle: parsed.angle_title || '',
                          status: 'running',
                          // Preserve existing counts or default to 0
                          searchesCompleted: existingAgent?.searchesCompleted || 0,
                          sourcesFound: existingAgent?.sourcesFound || 0,
                          factsExtracted: existingAgent?.factsExtracted || 0,
                          reportWordCount: existingAgent?.reportWordCount || 0,
                          reportContent: existingAgent?.reportContent || '',
                        },
                      },
                      message: `Agent ${parsed.agent_id} researching: ${parsed.angle_title}`,
                    };
                  });
                  continue;
                }

                // Handle Deep Research V2 agent search
                if (parsed.type === 'deep_v2_agent_search') {
                  const agentId = `agent_${parsed.agent_id}`;
                  logger.debug(`[STREAM] [DEEP_V2] Agent ${parsed.agent_id} search #${parsed.search_count} (${parsed.source_count} sources): ${parsed.query?.substring(0, 50)}...`);
                  setDeepResearchV2Progress(prev => {
                    const existingAgent = prev.agents[agentId];
                    // Use source_count from event if available, otherwise keep existing
                    const newSourceCount = parsed.source_count ?? existingAgent?.sourcesFound ?? 0;
                    return {
                      ...prev,
                      agents: {
                        ...prev.agents,
                        [agentId]: {
                          // Default structure to prevent undefined spread issues
                          agentId,
                          model: existingAgent?.model || '',
                          angleTitle: existingAgent?.angleTitle || '',
                          status: existingAgent?.status || 'running',
                          searchesCompleted: parsed.search_count || (existingAgent?.searchesCompleted || 0) + 1,
                          sourcesFound: newSourceCount,
                          factsExtracted: existingAgent?.factsExtracted || 0,
                          reportWordCount: existingAgent?.reportWordCount || 0,
                          reportContent: existingAgent?.reportContent || '',
                        },
                      },
                      // Update global source count based on all agents
                      totalSources: Object.values(prev.agents).reduce(
                        (sum, agent) => sum + (agent?.sourcesFound || 0),
                        0
                      ) + newSourceCount - (existingAgent?.sourcesFound || 0),
                    };
                  });
                  continue;
                }

                // Handle Deep Research V2 agent source found
                if (parsed.type === 'deep_v2_agent_source') {
                  const agentId = `agent_${parsed.agent_id}`;
                  setDeepResearchV2Progress(prev => {
                    const existingAgent = prev.agents[agentId];
                    return {
                      ...prev,
                      agents: {
                        ...prev.agents,
                        [agentId]: {
                          agentId,
                          model: existingAgent?.model || '',
                          angleTitle: existingAgent?.angleTitle || '',
                          status: existingAgent?.status || 'running',
                          searchesCompleted: existingAgent?.searchesCompleted || 0,
                          sourcesFound: (existingAgent?.sourcesFound || 0) + 1,
                          factsExtracted: existingAgent?.factsExtracted || 0,
                          reportWordCount: existingAgent?.reportWordCount || 0,
                          reportContent: existingAgent?.reportContent || '',
                        },
                      },
                      totalSources: prev.totalSources + 1,
                    };
                  });
                  continue;
                }

                // Handle Deep Research V2 agent finding
                if (parsed.type === 'deep_v2_agent_finding') {
                  const agentId = `agent_${parsed.agent_id}`;
                  setDeepResearchV2Progress(prev => {
                    const existingAgent = prev.agents[agentId];
                    return {
                      ...prev,
                      agents: {
                        ...prev.agents,
                        [agentId]: {
                          agentId,
                          model: existingAgent?.model || '',
                          angleTitle: existingAgent?.angleTitle || '',
                          status: existingAgent?.status || 'running',
                          searchesCompleted: existingAgent?.searchesCompleted || 0,
                          sourcesFound: existingAgent?.sourcesFound || 0,
                          factsExtracted: (existingAgent?.factsExtracted || 0) + 1,
                          reportWordCount: existingAgent?.reportWordCount || 0,
                          reportContent: existingAgent?.reportContent || '',
                        },
                      },
                      totalFindings: prev.totalFindings + 1,
                    };
                  });
                  continue;
                }

                // Handle Deep Research V2 agent report chunk (streaming)
                if (parsed.type === 'deep_v2_agent_report_chunk') {
                  const agentId = `agent_${parsed.agent_id}`;
                  logger.debug(`[STREAM] [DEEP_V2] Report chunk for ${agentId}: ${(parsed.chunk || '').length} chars`);
                  setDeepResearchV2Progress(prev => {
                    const existingAgent = prev.agents[agentId];
                    const newContent = (existingAgent?.reportContent || '') + (parsed.chunk || '');
                    logger.debug(`[STREAM] [DEEP_V2] ${agentId} reportContent now ${newContent.length} chars`);
                    return {
                      ...prev,
                      agents: {
                        ...prev.agents,
                        [agentId]: {
                          agentId,
                          model: existingAgent?.model || '',
                          angleTitle: existingAgent?.angleTitle || '',
                          status: existingAgent?.status || 'running',
                          searchesCompleted: existingAgent?.searchesCompleted || 0,
                          sourcesFound: existingAgent?.sourcesFound || 0,
                          factsExtracted: existingAgent?.factsExtracted || 0,
                          reportWordCount: existingAgent?.reportWordCount || 0,
                          reportContent: newContent,
                        },
                      },
                      message: `Agent ${parsed.agent_id} writing report...`,
                    };
                  });
                  continue;
                }

                // Handle Deep Research V2 agent complete
                if (parsed.type === 'deep_v2_agent_complete') {
                  const agentId = `agent_${parsed.agent_id}`;
                  logger.debug(`[STREAM] [DEEP_V2] Agent ${parsed.agent_id} complete: ${parsed.searches} searches, ${parsed.sources} sources, ${parsed.word_count} words`);
                  setDeepResearchV2Progress(prev => {
                    const existingAgent = prev.agents[agentId];
                    return {
                      ...prev,
                      agents: {
                        ...prev.agents,
                        [agentId]: {
                          agentId,
                          model: existingAgent?.model || '',
                          angleTitle: existingAgent?.angleTitle || '',
                          status: 'complete',
                          searchesCompleted: parsed.searches || existingAgent?.searchesCompleted || 0,
                          sourcesFound: parsed.sources || existingAgent?.sourcesFound || 0,
                          factsExtracted: parsed.findings || existingAgent?.factsExtracted || 0,
                          reportWordCount: parsed.word_count || 0,
                          reportContent: existingAgent?.reportContent || '',
                        },
                      },
                      message: `Agent ${parsed.agent_id} complete`,
                    };
                  });
                  continue;
                }

                // Handle Deep Research V2 Round 1 complete
                if (parsed.type === 'deep_v2_round1_complete') {
                  logger.debug(`[STREAM] [DEEP_V2] Round 1 complete`);
                  setDeepResearchV2Progress(prev => ({
                    ...prev,
                    phase: 'summary_extraction' as DeepResearchV2Phase,
                    progress: 50,
                    message: 'Round 1 complete. Extracting summaries...',
                  }));
                  continue;
                }

                // Handle Deep Research V2 Round 2 started
                if (parsed.type === 'deep_v2_round2_started') {
                  logger.debug(`[STREAM] [DEEP_V2] Round 2 started (cross-pollination)`);
                  setDeepResearchV2Progress(prev => ({
                    ...prev,
                    phase: 'round_2' as DeepResearchV2Phase,
                    progress: 60,
                    message: 'Starting Round 2: Cross-pollination',
                  }));
                  continue;
                }

                // Handle Deep Research V2 Round 2 complete
                if (parsed.type === 'deep_v2_round2_complete') {
                  logger.debug(`[STREAM] [DEEP_V2] Round 2 complete: ${parsed.total_connections} connections`);
                  setDeepResearchV2Progress(prev => ({
                    ...prev,
                    progress: 80,
                    message: `Round 2 complete. ${parsed.total_connections || 0} connections found.`,
                  }));
                  continue;
                }

                // Handle Deep Research V2 synthesizing
                if (parsed.type === 'deep_v2_synthesizing') {
                  logger.debug(`[STREAM] [DEEP_V2] Generating synthesis`);
                  setDeepResearchV2Progress(prev => ({
                    ...prev,
                    phase: 'synthesis' as DeepResearchV2Phase,
                    progress: 85,
                    message: 'Generating final synthesis...',
                    synthesisText: '',  // Reset for new synthesis
                  }));
                  continue;
                }

                // Handle Deep Research V2 synthesis chunk (streaming)
                if (parsed.type === 'deep_v2_synthesis_chunk') {
                  // Accumulate synthesis text in progress state (shown in dashboard only)
                  setDeepResearchV2Progress(prev => ({
                    ...prev,
                    synthesisText: (prev.synthesisText || '') + (parsed.chunk || ''),
                    progress: Math.min(85 + Math.floor((parsed.total_length || 0) / 100), 98),
                    message: `Synthesizing... ${parsed.total_length || 0} characters`,
                  }));
                  // Note: Synthesis is only shown in the dashboard, not duplicated in chat
                  continue;
                }

                // Handle Deep Research V2 complete
                if (parsed.type === 'deep_v2_complete') {
                  logger.debug(`[STREAM] [DEEP_V2] Research complete`);
                  logger.debug(`[STREAM] [DEEP_V2] Agent reports:`, parsed.agent_reports);
                  const elapsed = deepResearchV2StartTimeRef.current
                    ? (Date.now() - deepResearchV2StartTimeRef.current) / 1000
                    : parsed.total_time_seconds || 0;

                  // Update agents with their final reports from the complete event
                  const updatedAgents: Record<string, DeepResearchV2Agent> = {};
                  if (parsed.agent_reports) {
                    for (const [agentKey, agentData] of Object.entries(parsed.agent_reports as Record<string, any>)) {
                      updatedAgents[agentKey] = {
                        agentId: agentKey,
                        model: agentData.model || '',
                        angleTitle: agentData.angle_title || '',
                        status: agentData.status === 'complete' ? 'complete' : (agentData.status === 'error' ? 'error' : 'pending'),
                        searchesCompleted: agentData.searches_completed || 0,
                        sourcesFound: agentData.sources_found || 0,
                        factsExtracted: 0,
                        reportWordCount: agentData.word_count || 0,
                        reportContent: agentData.report || '',  // This is the key - populate reportContent from the final report
                      };
                    }
                  }

                  setDeepResearchV2Progress(prev => ({
                    ...prev,
                    phase: 'complete' as DeepResearchV2Phase,
                    progress: 100,
                    message: 'Research complete!',
                    elapsedSeconds: elapsed,
                    totalSources: parsed.total_sources || prev.totalSources,
                    totalFindings: parsed.total_findings || prev.totalFindings,
                    synthesisText: parsed.synthesis || null,
                    consensusPoints: parsed.consensus_points || [],
                    disagreements: parsed.disagreements || [],
                    keyInsights: parsed.key_insights || [],
                    // Merge existing agent data with final reports
                    agents: Object.keys(updatedAgents).length > 0
                      ? Object.keys(prev.agents).reduce((acc, key) => ({
                          ...acc,
                          [key]: {
                            ...prev.agents[key],
                            ...updatedAgents[key],
                            // Prefer streaming reportContent if it exists and is longer
                            reportContent: (prev.agents[key]?.reportContent?.length || 0) > (updatedAgents[key]?.reportContent?.length || 0)
                              ? prev.agents[key].reportContent
                              : (updatedAgents[key]?.reportContent || prev.agents[key]?.reportContent || ''),
                          },
                        }), {} as Record<string, DeepResearchV2Agent>)
                      : prev.agents,
                  }));

                  // Synthesis is shown in the dashboard only (not duplicated below)
                  // The chat input remains available for follow-up questions
                  continue;
                }

                // Handle Deep Research V2 error
                if (parsed.type === 'deep_v2_error') {
                  const errorMsg = String(parsed.error || 'Unknown error');
                  logger.error(`[STREAM] [DEEP_V2] Error:`, errorMsg);
                  setDeepResearchV2Progress(prev => ({
                    ...prev,
                    phase: 'error' as DeepResearchV2Phase,
                    error: errorMsg,
                    message: `Error: ${errorMsg}`,
                  }));
                  continue;
                }

                // Handle Deep Research V2 essay start (1500-word essay after dashboard)
                if (parsed.type === 'deep_v2_essay_start') {
                  logger.debug(`[STREAM] [DEEP_V2] Essay generation starting`);
                  setDeepResearchV2Progress(prev => ({
                    ...prev,
                    message: 'Generating comprehensive essay...',
                  }));
                  // Clear the assistant message content for fresh essay streaming
                  assistantMessage = '';
                  continue;
                }

                // Handle Deep Research V2 essay complete
                if (parsed.type === 'deep_v2_essay_complete') {
                  logger.debug(`[STREAM] [DEEP_V2] Essay complete: ${parsed.word_count} words`);
                  setDeepResearchV2Progress(prev => ({
                    ...prev,
                    message: `Essay complete (${parsed.word_count} words)`,
                  }));
                  continue;
                }

                // Handle Deep Research V2 essay error
                if (parsed.type === 'deep_v2_essay_error') {
                  const essayErr = String(parsed.error || 'Unknown error');
                  logger.error(`[STREAM] [DEEP_V2] Essay error:`, essayErr);
                  // Don't set phase to error - the research itself completed successfully
                  setDeepResearchV2Progress(prev => ({
                    ...prev,
                    message: `Essay generation failed: ${essayErr}`,
                  }));
                  continue;
                }

                // Handle streamed reasoning blocks
                if (parsed.type === 'reasoning') {
                  logger.debug(`[STREAM] [REASONING] Received reasoning block:`, (parsed.text as string)?.substring(0, 100));
                  reasoningBlocks.push((parsed.text as string) || '');
                  updateMessages(updateReasoningBlocks(messagesRef.current, reasoningBlocks));
                  continue;
                }

                // Handle streamed tool_call events
                if (parsed.type === 'tool_call') {
                  logger.debug(`[STREAM] [TOOL_CALL] ${parsed.name}:`, String(parsed.arguments || '').substring(0, 100));
                  setToolStatus(`Using ${parsed.name}...`);
                  setStatusInfo({
                    status: 'tool_call',
                    detail: `Using ${parsed.name}...`
                  });
                  continue;
                }

                // Handle streamed tool_result events
                if (parsed.type === 'tool_result') {
                  logger.debug(`[STREAM] [TOOL_RESULT] Tool completed:`, parsed.id);
                  setToolStatus(null);
                  setStatusInfo(null);
                  continue;
                }

                // Handle image generation response (Nano Banana)
                if (parsed.type === 'images') {
                  logger.debug(`[STREAM] [IMAGES] Received ${(parsed.images as unknown[])?.length || 0} image(s)`);
                  setToolStatus(null);
                  setStatusInfo(null);
                  updateMessages(updateWithImages(messagesRef.current, parsed.images as unknown[]));
                  continue;
                }

                // Handle video generation response (Veo 3.1 and Sora 2)
                if (parsed.type === 'video') {
                  // Sora sends video data directly in parsed, Veo wraps in parsed.video
                  const videoData = parsed.video || {
                    video_path: parsed.video_path,
                    video_filename: parsed.video_filename,
                    duration: parsed.duration,
                    resolution: parsed.resolution,
                    cost_estimate: parsed.cost_estimate,
                    model: parsed.model,
                    mode: parsed.mode
                  };
                  logger.debug(`[STREAM] [VIDEO] Received video: ${(videoData as any).duration}s at ${(videoData as any).resolution}`);
                  setToolStatus(null);
                  setStatusInfo(null);
                  updateMessages(updateWithVideo(messagesRef.current, videoData));
                  continue;
                }

                // Handle search images from Firecrawl web search
                if (parsed.type === 'searchImages') {
                  logger.debug(`[STREAM] [SEARCH_IMAGES] Received ${(parsed.searchImages as unknown[])?.length || 0} image(s)`);
                  updateMessages(updateWithSearchImages(messagesRef.current, parsed.searchImages as unknown[]));
                  continue;
                }

                // Handle content event (including from image generation completion message)
                if (parsed.type === 'content') {
                  if (typeof parsed.seq === 'number') {
                    if (parsed.seq <= lastContentSeq) {
                      logger.debug(`[STREAM] [CONTENT] Skipping duplicate seq ${parsed.seq}`);
                      continue;
                    }
                    lastContentSeq = parsed.seq;
                  }
                  if (!t_first_content_logged) {
                    logger.debug('[TIMING] first content chunk received', { elapsed_ms: performance.now() - t_send_start });
                    t_first_content_logged = true;
                  }
                  logger.debug(`[STREAM] [CONTENT] Received content:`, (parsed.content as string)?.substring(0, 100));
                  setToolStatus(null);
                  setStatusInfo(null);
                  const firstVisibleAssistantChunk = assistantMessage.length === 0;
                  const result = appendAssistantContent(
                    messagesRef.current,
                    assistantMessage,
                    (parsed.content as string) || '',
                    reasoningBlocks.length > 0 ? { reasoningBlocks: [...reasoningBlocks] } : undefined,
                  );
                  assistantMessage = result.accumulatedText;
                  updateMessages(result.messages);
                  if (firstVisibleAssistantChunk) {
                    reanchorActiveTraceToAssistant(result.messages);
                  }
                  continue;
                }

                // Handle done event
                if (parsed.type === 'done') {
                  logger.debug('[STREAM] [DONE] Stream complete signal received');
                  if (typeof parsed.model === 'string' && parsed.model) {
                    updateMessages(updateAssistantModel(messagesRef.current, parsed.model));
                  }
                  if (parsed.reason === 'failed') {
                    setStreamState('failed');
                  } else {
                    setStreamState('completing');
                  }
                  streamDone = true;
                  break;
                }

                // Handle error event
                if (parsed.type === 'error') {
                  logger.error('[STREAM] [ERROR] Server error:', parsed.error);
                  setStreamState('failed');
                  setToolStatus(null);
                  setStatusInfo(null);
                  updateMessages(updateWithError(messagesRef.current, String(parsed.error)));
                  streamDone = true;
                  break;
                }

                // Handle tool execution status (legacy format)
                if (parsed.status === 'executing_tool') {
                  const toolName = String(parsed.tool || '');
                  const query = String(parsed.query || '');
                  const statusMessage = getToolMessage(toolName, query);
                  logger.debug(`[STREAM] [TOOL] Tool execution status: ${statusMessage}`);
                  setToolStatus(statusMessage);
                  setStatusInfo({
                    status: 'tool_call',
                    detail: statusMessage
                  });
                  continue;
                }

                // Handle status updates (searching, accessing files, etc.)
                if (parsed.status) {
                  logger.debug(`[STREAM] Status update:`, parsed.status, parsed.query ? `query: ${parsed.query}` : '');
                  updateMessages(updateWithSearchState(
                    messagesRef.current,
                    parsed.status === 'searching',
                    (parsed.query as string) || '',
                  ));
                  continue;
                }
                
                // Handle tool calls (transparent - don't show to user, just keep loading)
                const choices = parsed.choices as Array<{ delta?: { tool_calls?: Array<{ function?: { name?: string } }>; content?: string } }> | undefined;
                const toolCalls = choices?.[0]?.delta?.tool_calls;
                if (toolCalls) {
                  logger.debug('[STREAM] [TOOL] Tool call detected:', toolCalls);
                  const functionName = toolCalls[0]?.function?.name || '';
                  const isSearchWeb = functionName === 'search_web';
                  updateMessages(updateWithSearchState(messagesRef.current, isSearchWeb, ''));
                  continue;
                }
                
                // Handle content (the actual response - legacy format)
                const content = (parsed.content as string) || choices?.[0]?.delta?.content;
                if (content) {
                  if (!t_first_content_logged) {
                    logger.debug('[TIMING] first content chunk received', { elapsed_ms: performance.now() - t_send_start });
                    t_first_content_logged = true;
                  }
                  logger.debug(`[STREAM] Content received (${content.length} chars):`, content.substring(0, 100));
                  setToolStatus(null);
                  setStatusInfo(null);
                  const firstVisibleAssistantChunk = assistantMessage.length === 0;
                  const result = appendAssistantContent(messagesRef.current, assistantMessage, content);
                  assistantMessage = result.accumulatedText;
                  updateMessages(result.messages);
                  if (firstVisibleAssistantChunk) {
                    reanchorActiveTraceToAssistant(result.messages);
                  }
                } else {
                  logger.debug(`[STREAM] Line #${lineCount} - No content in parsed data`);
                }
            }
          }
          
          // Break outer loop if [DONE] was received
          if (streamDone) {
            logger.debug('[STREAM] Breaking outer loop due to streamDone flag');
            break;
          }
        }
        logger.debug(`[STREAM] [OK] Stream reading loop completed. Total chunks: ${chunkCount}, Total lines: ${lineCount}`);
      } finally {
        // CRITICAL: Always release reader lock and clear loading state
        logger.debug('[STREAM] Releasing reader lock...');
        reader.releaseLock();
        logger.debug('[STREAM] Reader lock released');
      }
    } catch (error) {
      // Handle unsupported coordinator model — reset to default (Phase 3)
      if (error instanceof UnsupportedModelError) {
        logger.warn('[STREAM] Unsupported model, resetting to default:', error.model);
        onModelReset?.();
      }

      logger.error('[STREAM] [ERROR] Chat error:', error);
      logger.error('[STREAM] Error type:', typeof error);
      logger.error('[STREAM] Error constructor:', error?.constructor?.name);
      logger.error('[STREAM] Error instanceof Error:', error instanceof Error);
      logger.error('[STREAM] Error stack:', error instanceof Error ? error.stack : 'No stack trace');
      logger.error('[STREAM] Error keys:', error ? Object.keys(error) : 'null/undefined');
      logger.error('[STREAM] Error JSON:', JSON.stringify(error, null, 2));

      // Determine error message with more detail
      let errorMessage = 'Unknown error';
        if (error instanceof UnsupportedModelError) {
          errorMessage = 'The selected model is no longer available. Resetting to default.';
        } else if (error instanceof Error) {
          errorMessage = error.message;
        if (error.name === 'AbortError' || errorMessage === 'Stream idle timeout') {
          errorMessage = 'The response stalled before it finished. Please retry.';
        }
      } else if (error && typeof error === 'object') {
        errorMessage = JSON.stringify(error);
      } else if (error) {
        errorMessage = String(error);
      }

      // Finalize any running trace entries so they stop animating
      finalizeTrace();
      // Clear status on error
      setStreamState('failed');
      setToolStatus(null);
      setStatusInfo(null);
      // Add error message
      updateMessages(updateWithError(messagesRef.current, errorMessage));
    } finally {
      clearIdleTimeout();
      // Finalize any trace entries still marked running (missed step_complete events)
      finalizeTrace();
      logger.debug('[STREAM] Resetting stream state to idle');
      setStreamState('idle');
      setStreamingConversationId(null);
      // Clear status when stream completes
      setToolStatus(null);
      setStatusInfo(null);
      // Keep deep research dashboard visible after completion (don't reset isActive)
      logger.debug('[STREAM] [OK] Stream handling complete');

      // DEBUG: Log values before callback
      logger.debug('[STREAM] DEBUG: activeConversationId =', activeConversationId);
      logger.debug('[STREAM] DEBUG: onConversationUpdate =', !!onConversationUpdate);

      // Notify conversation update to refresh sidebar
      if (onConversationUpdate && activeConversationId) {
        logger.debug('[STREAM] Notifying conversation update:', activeConversationId);
        onConversationUpdate(activeConversationId);
      } else {
        logger.debug('[STREAM] Callback NOT called - missing:', {
          hasCallback: !!onConversationUpdate,
          hasConvId: !!activeConversationId
        });
      }
    }
  }, [isStreaming, conversationId, onConversationUpdate, setStreamingConversationId]);

  const clearMessages = useCallback(() => {
    updateMessages([]);
    setStreamState('idle');
    setToolStatus(null);
    setStatusInfo(null);
    resetTrace();
    setTraceEntries([]);
    setHasMoreMessages(false);
    setOlderMessagesCursor(null);
    activeTraceAnchorRef.current = null;
  }, [resetTrace]);

  const newConversation = useCallback(() => {
    updateMessages([]);
    setStreamState('idle');
    setToolStatus(null);
    setStatusInfo(null);
    setConversationId(null);  // Clear conversation ID, backend will create new one
    resetTrace();
    setTraceEntries([]);
    setHasMoreMessages(false);
    setOlderMessagesCursor(null);
    activeTraceAnchorRef.current = null;
    // Reset light research V2 progress for new conversation
    setLightResearchProgress(initialLightResearchProgress);
    // Reset Deep Research V2 progress for new conversation
    setDeepResearchV2Progress(initialDeepResearchV2Progress);
    logger.debug('[MEMORY] Starting new conversation (backend will create ID)');
  }, [resetTrace]);

  const loadConversation = useCallback(async (convId: string) => {
    try {
      logger.debug('[MEMORY] Loading conversation:', convId);
      const data = await fetchConversationMessages(convId, { limit: 50 });
      const backendTraceEntries = hydrateConversationTraceEntries(data.messages as StoredConversationMessage[]);
      const loadedMessages = mapStoredMessages(data.messages as StoredConversationMessage[]);

      logger.debug('[MEMORY] Loaded', loadedMessages.length, 'messages');
      updateMessages(loadedMessages);
      setHasMoreMessages(data.has_more);
      setOlderMessagesCursor(data.next_cursor);
      setConversationId(convId);
      setToolStatus(null);
      setStatusInfo(null);

      const savedTraces = loadConversationTraces(convId);
      const restoredTraceEntries = backendTraceEntries.length > 0 ? backendTraceEntries : savedTraces;
      setTraceEntries(restoredTraceEntries);
      restoreTrace(restoredTraceEntries[restoredTraceEntries.length - 1]?.trace || null);
      activeTraceAnchorRef.current = null;

      // Restore light research V2 progress from localStorage
      const savedProgress = loadLightResearchProgress(convId);
      if (savedProgress) {
        logger.debug('[MEMORY] Restoring light research V2 progress for conversation:', convId);
        setLightResearchProgress(savedProgress);
      } else {
        // Reset to initial state if no saved progress
        setLightResearchProgress(initialLightResearchProgress);
      }

      // Restore Deep Research V2 progress from localStorage
      const savedDeepV2Progress = loadDeepResearchV2Progress(convId);
      if (savedDeepV2Progress) {
        logger.debug('[MEMORY] Restoring Deep Research V2 progress for conversation:', convId);
        // Also check if we have a synthesis message in DB that's not in localStorage
        const synthesisMsg = data.messages.find(msg => msg.metadata?.type === 'synthesis');
        if (synthesisMsg && !savedDeepV2Progress.synthesisText) {
          logger.debug('[MEMORY] Restoring synthesis from DB message');
          setDeepResearchV2Progress({
            ...savedDeepV2Progress,
            synthesisText: synthesisMsg.content,
          });
        } else {
          setDeepResearchV2Progress(savedDeepV2Progress);
        }
      } else {
        // Check if this is a deep research conversation without localStorage progress
        const synthesisMsg = data.messages.find(msg => msg.metadata?.type === 'synthesis');
        if (synthesisMsg) {
          logger.debug('[MEMORY] Found synthesis message, creating minimal deep research state');
          setDeepResearchV2Progress({
            ...initialDeepResearchV2Progress,
            isActive: true,
            phase: 'complete',
            progress: 100,
            synthesisText: synthesisMsg.content,
          });
        } else {
          // Reset to initial state if no saved progress
          setDeepResearchV2Progress(initialDeepResearchV2Progress);
        }
      }
    } catch (error) {
      logger.error('[MEMORY] Failed to load conversation:', error);
      // Don't throw - just log error and keep current state
    }
  }, [restoreTrace]);

  const loadOlderMessages = useCallback(async () => {
    if (!conversationId || !olderMessagesCursor || isLoadingOlderMessages) {
      return;
    }

    try {
      setIsLoadingOlderMessages(true);
      const data = await fetchConversationMessages(conversationId, {
        limit: 50,
        before: olderMessagesCursor,
      });

      const olderMessages = mapStoredMessages(data.messages as StoredConversationMessage[]);
      if (olderMessages.length > 0) {
        updateMessages([...olderMessages, ...messagesRef.current]);
      }

      setHasMoreMessages(data.has_more);
      setOlderMessagesCursor(data.next_cursor);
    } catch (error) {
      logger.error('[MEMORY] Failed to load older messages:', error);
    } finally {
      setIsLoadingOlderMessages(false);
    }
  }, [conversationId, isLoadingOlderMessages, olderMessagesCursor]);

  // Continue Deep Research V2 after user answers clarification questions
  const continueDeepResearchV2 = useCallback(async (userResponse: string) => {
    const researchId = deepResearchV2Progress.researchId;
    if (!researchId) {
      logger.error('[DEEP_V2] No research ID for continue');
      return;
    }

    logger.debug('[DEEP_V2] Continuing research with user response:', userResponse);
    setStreamState('connecting');
    if (conversationId) {
      setStreamingConversationId(conversationId);
      updateConversationLocal(conversationId, { status: null });
    }
    setDeepResearchV2Progress(prev => ({
      ...prev,
      message: 'Processing your response...',
    }));

    try {
      const response = await fetch(getDeepResearchContinueUrl(), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          research_id: researchId,
          user_response: userResponse,
        }),
      });

      if (!response.ok) {
        throw new Error(`Failed to continue research: ${response.statusText}`);
      }

      const result = await response.json();
      logger.debug('[DEEP_V2] Continue response:', result);

      if (result.status === 'qualifying') {
        // Still needs more clarification
        setDeepResearchV2Progress(prev => ({
          ...prev,
          clarificationQuestions: result.questions || [],
          message: result.message || 'Please answer additional questions:',
        }));
        setStreamState('idle');
        setStreamingConversationId(null);
      } else if (result.status === 'started') {
        // Research started, update with angles
        logger.debug('[DEEP_V2] Research started, setting up state and SSE');
        setDeepResearchV2Progress(prev => ({
          ...prev,
          isActive: true,  // Explicitly keep active
          angles: (result.angles || []).map((a: Record<string, unknown>) => ({
            angleId: a.angle_id as number,
            title: a.title as string,
            description: a.description as string,
            assignedAgent: a.assigned_agent as string || '',
          })),
          phase: 'angle_generation' as DeepResearchV2Phase,
          clarificationQuestions: [],
          message: result.message || 'Research angles generated',
          progress: 10,
        }));

        // Connect to SSE stream for real-time progress updates
        logger.debug('[DEEP_V2] Connecting to SSE stream for research:', researchId);
        const eventSource = new EventSource(getDeepResearchStreamUrl(researchId!));

        eventSource.onmessage = (event) => {
          try {
            const parsed = JSON.parse(event.data);
            logger.debug('[DEEP_V2] SSE event:', parsed.type);

            // Handle different event types
            if (parsed.type === 'deep_v2_agent_started') {
              setDeepResearchV2Progress(prev => ({
                ...prev,
                isActive: true,  // Keep visible
                phase: 'round_1',
                agents: {
                  ...prev.agents,
                  [`agent_${parsed.agent_id}`]: {
                    agentId: `agent_${parsed.agent_id}`,
                    model: parsed.model || '',
                    angleTitle: parsed.angle_title || '',
                    status: 'running',
                    searchesCompleted: 0,
                    sourcesFound: 0,
                    factsExtracted: 0,
                    reportWordCount: 0,
                    reportContent: '',
                  },
                },
              }));
            } else if (parsed.type === 'deep_v2_agent_search') {
              setDeepResearchV2Progress(prev => {
                const agentKey = `agent_${parsed.agent_id}`;
                const existingAgent = prev.agents[agentKey];
                return {
                  ...prev,
                  agents: {
                    ...prev.agents,
                    [agentKey]: {
                      ...existingAgent,
                      agentId: agentKey,
                      model: existingAgent?.model || '',
                      angleTitle: existingAgent?.angleTitle || '',
                      status: existingAgent?.status || 'running',
                      searchesCompleted: parsed.search_count || (existingAgent?.searchesCompleted || 0) + 1,
                      sourcesFound: parsed.source_count || existingAgent?.sourcesFound || 0,
                      factsExtracted: existingAgent?.factsExtracted || 0,
                      reportWordCount: existingAgent?.reportWordCount || 0,
                      reportContent: existingAgent?.reportContent || '',
                    },
                  },
                };
              });
            } else if (parsed.type === 'deep_v2_agent_complete') {
              setDeepResearchV2Progress(prev => {
                const agentKey = `agent_${parsed.agent_id}`;
                const existingAgent = prev.agents[agentKey];
                return {
                  ...prev,
                  agents: {
                    ...prev.agents,
                    [agentKey]: {
                      ...existingAgent,
                      agentId: agentKey,
                      model: existingAgent?.model || '',
                      angleTitle: existingAgent?.angleTitle || '',
                      status: 'complete',
                      searchesCompleted: parsed.searches || existingAgent?.searchesCompleted || 0,
                      sourcesFound: parsed.sources || existingAgent?.sourcesFound || 0,
                      factsExtracted: existingAgent?.factsExtracted || 0,
                      reportWordCount: parsed.word_count || existingAgent?.reportWordCount || 0,
                      reportContent: existingAgent?.reportContent || '',
                    },
                  },
                };
              });
            } else if (parsed.type === 'deep_v2_agent_report_chunk') {
              setDeepResearchV2Progress(prev => {
                const agentKey = `agent_${parsed.agent_id}`;
                const existingAgent = prev.agents[agentKey];
                return {
                  ...prev,
                  agents: {
                    ...prev.agents,
                    [agentKey]: {
                      ...existingAgent,
                      agentId: agentKey,
                      model: existingAgent?.model || '',
                      angleTitle: existingAgent?.angleTitle || '',
                      status: existingAgent?.status || 'running',
                      searchesCompleted: existingAgent?.searchesCompleted || 0,
                      sourcesFound: existingAgent?.sourcesFound || 0,
                      factsExtracted: existingAgent?.factsExtracted || 0,
                      reportWordCount: parsed.total_length || existingAgent?.reportWordCount || 0,
                      reportContent: (existingAgent?.reportContent || '') + parsed.chunk,
                    },
                  },
                };
              });
            } else if (parsed.type === 'deep_v2_round1_complete') {
              setDeepResearchV2Progress(prev => ({
                ...prev,
                phase: 'summary_extraction',
                progress: 50,
              }));
            } else if (parsed.type === 'deep_v2_round2_started') {
              setDeepResearchV2Progress(prev => ({
                ...prev,
                phase: 'round_2',
                progress: 60,
              }));
            } else if (parsed.type === 'deep_v2_round2_complete') {
              setDeepResearchV2Progress(prev => ({
                ...prev,
                progress: 80,
              }));
            } else if (parsed.type === 'deep_v2_synthesizing') {
              setDeepResearchV2Progress(prev => ({
                ...prev,
                phase: 'synthesis',
                progress: 85,
              }));
            } else if (parsed.type === 'deep_v2_synthesis_chunk') {
              // Stream synthesis text as it comes in
              setDeepResearchV2Progress(prev => ({
                ...prev,
                synthesisText: (prev.synthesisText || '') + (parsed.chunk || ''),
              }));
            } else if (parsed.type === 'deep_v2_complete') {
              setDeepResearchV2Progress(prev => ({
                ...prev,
                // Keep isActive: true so results remain visible!
                phase: 'complete',
                progress: 100,
                synthesisText: parsed.synthesis || prev.synthesisText || '',
                totalSources: parsed.total_sources || prev.totalSources,
                totalFindings: parsed.total_findings || prev.totalFindings,
                // Update agents with final reports
                agents: Object.keys(parsed.agent_reports || {}).reduce((acc, key) => {
                  const report = parsed.agent_reports[key];
                  acc[key] = {
                    agentId: key,
                    model: report.model || '',
                    angleTitle: report.angle_title || '',
                    status: 'complete',
                    searchesCompleted: report.searches_completed || prev.agents[key]?.searchesCompleted || 0,
                    sourcesFound: report.sources_found || prev.agents[key]?.sourcesFound || 0,
                    factsExtracted: prev.agents[key]?.factsExtracted || 0,
                    reportWordCount: report.word_count || 0,
                    reportContent: report.report || prev.agents[key]?.reportContent || '',
                  };
                  return acc;
                }, { ...prev.agents } as Record<string, DeepResearchV2Agent>),
              }));
              eventSource.close();
              setStreamState('idle');
              setStreamingConversationId(null);
            } else if (parsed.type === 'deep_v2_error') {
              setDeepResearchV2Progress(prev => ({
                ...prev,
                phase: 'error',
                error: String(parsed.error || 'Unknown error'),
              }));
              eventSource.close();
              setStreamState('failed');
              setStreamingConversationId(null);
            }
          } catch (e) {
            logger.error('[DEEP_V2] Error parsing SSE event:', e);
          }
        };

        eventSource.onerror = (error) => {
          logger.error('[DEEP_V2] SSE error:', error);
          // Don't hide the component - just log the error
          // The component stays visible so user can see the last state
          eventSource.close();
          setStreamState('failed');
          setStreamingConversationId(null);
          // Set an error state so user knows something went wrong
          setDeepResearchV2Progress(prev => ({
            ...prev,
            message: 'Connection lost - results may be incomplete',
          }));
        };
      } else if (result.status === 'error') {
        setDeepResearchV2Progress(prev => ({
          ...prev,
          phase: 'error' as DeepResearchV2Phase,
          error: result.error || 'Unknown error',
        }));
        setStreamState('failed');
        setStreamingConversationId(null);
      }
    } catch (error) {
      logger.error('[DEEP_V2] Error continuing research:', error);
      setDeepResearchV2Progress(prev => ({
        ...prev,
        phase: 'error' as DeepResearchV2Phase,
        error: error instanceof Error ? error.message : 'Unknown error',
      }));
      setStreamState('failed');
      setStreamingConversationId(null);
    }
  }, [conversationId, deepResearchV2Progress.researchId, setStreamingConversationId, updateConversationLocal]);

  return {
    messages,
    sendMessage,
    isStreaming,
    streamState,
    clearMessages,
    newConversation,
    loadConversation,
    conversationId,
    toolStatus,
    statusInfo,
    lightResearchProgress,
    deepResearchV2Progress,
    continueDeepResearchV2,
    trace,
    traceEntries,
    hasMoreMessages,
    isLoadingOlderMessages,
    loadOlderMessages,
    traceSummary,
    hasTrace,
    isTracing,
  };
};
