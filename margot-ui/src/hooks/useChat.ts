import { useState, useCallback, useRef, useEffect } from 'react';
import { Message, Conversation } from '../types';
// import { fetch as tauriFetch } from '@tauri-apps/plugin-http';  // Disabled - using browser fetch for better streaming support
import { getToolMessage } from '../utils/toolMessages';
import { getUserId } from '../utils/userManager';
import { fetchConversationMessages } from '../services/conversationsApi';
import { useConversationStore } from '../store/conversationStore';

const API_BASE = 'http://127.0.0.1:8000';
const API_URL = `${API_BASE}/api/chat/completions`;
const CODING_API_URL = `${API_BASE}/api/chat/coding`;

// Always use browser fetch for better streaming support
// Tauri's HTTP plugin may not fully support ReadableStream
const fetchFn = fetch;

export type ChatMode = 'main' | 'coding';

export interface UseChatOptions {
  onConversationUpdate?: (conversationId: string) => void;
}

export interface StatusInfo {
  status: string;
  detail: string;
}

// Light Research agent progress tracking
export type AgentType = 'explorer' | 'analyst' | 'synthesizer' | 'specialist';
export type AgentStatus = 'pending' | 'running' | 'complete' | 'error';

export interface AgentProgress {
  status: AgentStatus;
  iteration?: number;
  toolCalls?: number;
  sources?: number;
  facts?: number;
  executionTime?: number;
  error?: string;
}

export interface LightResearchProgress {
  isActive: boolean;
  agents: Record<AgentType, AgentProgress>;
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

// Initial state for light research agents
const initialAgentProgress: Record<AgentType, AgentProgress> = {
  explorer: { status: 'pending' },
  analyst: { status: 'pending' },
  synthesizer: { status: 'pending' },
  specialist: { status: 'pending' },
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
    console.warn('[LIGHT_RESEARCH] Failed to save progress to localStorage:', e);
  }
};

const loadLightResearchProgress = (convId: string): LightResearchProgress | null => {
  try {
    const stored = JSON.parse(localStorage.getItem(LIGHT_RESEARCH_STORAGE_KEY) || '{}');
    return stored[convId] || null;
  } catch (e) {
    console.warn('[LIGHT_RESEARCH] Failed to load progress from localStorage:', e);
    return null;
  }
};

// localStorage helpers for Deep Research V2 progress persistence
const DEEP_RESEARCH_V2_STORAGE_KEY = 'deepResearchV2Progress';

const saveDeepResearchV2Progress = (convId: string, progress: DeepResearchV2Progress) => {
  try {
    const stored = JSON.parse(localStorage.getItem(DEEP_RESEARCH_V2_STORAGE_KEY) || '{}');
    stored[convId] = progress;
    localStorage.setItem(DEEP_RESEARCH_V2_STORAGE_KEY, JSON.stringify(stored));
  } catch (e) {
    console.warn('[DEEP_RESEARCH_V2] Failed to save progress to localStorage:', e);
  }
};

const loadDeepResearchV2Progress = (convId: string): DeepResearchV2Progress | null => {
  try {
    const stored = JSON.parse(localStorage.getItem(DEEP_RESEARCH_V2_STORAGE_KEY) || '{}');
    return stored[convId] || null;
  } catch (e) {
    console.warn('[DEEP_RESEARCH_V2] Failed to load progress from localStorage:', e);
    return null;
  }
};

export const useChat = (options?: UseChatOptions) => {
  const [messages, setMessages] = useState<Message[]>([]);
  const [isStreaming, setIsStreaming] = useState(false);
  const [toolStatus, setToolStatus] = useState<string | null>(null);
  const [statusInfo, setStatusInfo] = useState<StatusInfo | null>(null);
  const [conversationId, setConversationId] = useState<string | null>(null);  // Start null, client generates on first message
  const [chatMode, setChatMode] = useState<ChatMode>('main');  // 'main' = Grok coordinator, 'coding' = Freya

  // Access conversation store for instant sidebar updates
  const addConversation = useConversationStore((state) => state.addConversation);
  const updateConversationLocal = useConversationStore((state) => state.updateConversationLocal);

  // Light Research progress state - tracks 4 specialized agents
  const [lightResearchProgress, setLightResearchProgress] = useState<LightResearchProgress>({
    isActive: false,
    agents: { ...initialAgentProgress },
  });

  // Deep Research V2 progress state - tracks 4 independent researchers with cross-pollination
  const [deepResearchV2Progress, setDeepResearchV2Progress] = useState<DeepResearchV2Progress>(initialDeepResearchV2Progress);
  const deepResearchV2StartTimeRef = useRef<number | null>(null);

  const messagesRef = useRef<Message[]>([]);
  // Use lazy initialization to prevent getUserId() from running on every render
  const userIdRef = useRef<string | null>(null);
  if (userIdRef.current === null) {
    userIdRef.current = getUserId();
  }
  const { onConversationUpdate } = options || {};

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
    useCodingMode: boolean = false,  // Route to Freya coding agent
    useDeepResearch: boolean = false,  // Route to Light Research orchestrator (Part 2)
    useVeo: boolean = false,  // Route to Veo 3.1 video generation
    useDeepResearchV2: boolean = false,  // Route to Deep Research V2 orchestrator (Part 3)
    useSora2: boolean = false  // Route to Sora 2 video generation
  ) => {
    console.log('[STREAM] ========== sendMessage called ==========');
    console.log('[STREAM] Content:', content);
    console.log('[STREAM] isStreaming:', isStreaming);
    console.log('[STREAM] useNanoBanana:', useNanoBanana);
    console.log('[STREAM] useCodingMode:', useCodingMode);
    console.log('[STREAM] useDeepResearch (Light):', useDeepResearch);
    console.log('[STREAM] useDeepResearchV2:', useDeepResearchV2);
    console.log('[STREAM] useVeo:', useVeo);
    console.log('[STREAM] useSora2:', useSora2);
    console.log('[STREAM] attachedImageData:', attachedImageData?.length || 0, 'images');

    if (!content.trim() || isStreaming) {
      console.log('[STREAM] Message rejected:', { reason: !content.trim() ? 'empty' : 'already streaming' });
      return;
    }

    const trimmedContent = content.trim();
    console.log('[STREAM] Starting stream for message:', trimmedContent.substring(0, 50) + '...');

    // Add user message
    const userMessage: Message = {
      role: 'user',
      content: trimmedContent,
      timestamp: new Date()
    };
    const messagesToSend = [...messagesRef.current, userMessage];
    updateMessages(messagesToSend);

    // Determine endpoint based on mode
    const endpoint = useCodingMode ? CODING_API_URL : API_URL;
    console.log('[STREAM] Using endpoint:', endpoint);

    setIsStreaming(true);
    let assistantMessage = '';
    let reasoningBlocks: string[] = [];  // Track reasoning blocks for coding mode
    let chunkCount = 0;
    let lineCount = 0;
    let activeConversationId = conversationId;  // Track conversation ID for this request

    // Generate client-side UUID for new conversations (instant sidebar appearance)
    if (!activeConversationId) {
      activeConversationId = crypto.randomUUID();
      setConversationId(activeConversationId);
      console.log('[STREAM] Generated client conversation ID:', activeConversationId);

      // Immediately add to sidebar with temp title (first 40 chars of prompt)
      const tempTitle = trimmedContent.slice(0, 40) + (trimmedContent.length > 40 ? '...' : '');
      const now = new Date().toISOString();
      const tempConversation: Conversation = {
        id: activeConversationId,
        title: tempTitle,
        preview_text: trimmedContent.slice(0, 100),
        is_pinned: false,
        last_message_at: now,
        message_count: 1,
        created_at: now,
      };
      addConversation(tempConversation);
      console.log('[STREAM] Added temp conversation to sidebar:', tempConversation.id);
    }

    // Initialize light research progress if enabled
    if (useDeepResearch) {
      console.log('[STREAM] Initializing light research progress tracking');
      setLightResearchProgress({
        isActive: true,
        agents: { ...initialAgentProgress },
      });
    }

    // Initialize Deep Research V2 progress if enabled
    if (useDeepResearchV2) {
      console.log('[STREAM] Initializing Deep Research V2 progress tracking');
      deepResearchV2StartTimeRef.current = Date.now();
      // Track the index of the user message that triggered the research
      const triggerIndex = messagesToSend.length - 1;
      console.log('[STREAM] Deep Research V2 trigger message index:', triggerIndex);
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
      console.log('[STREAM] Fetching from:', endpoint);
      console.log('[STREAM] Using fetch function: Browser (native fetch)');
      console.log('[STREAM] User ID:', userIdRef.current);
      console.log('[STREAM] Conversation ID:', activeConversationId);

      // Build request body based on mode
      let requestBody: any;

      if (useCodingMode) {
        // Coding mode uses different request format
        requestBody = {
          message: trimmedContent,
          user_id: userIdRef.current,
          conversation_id: activeConversationId
        };
        console.log('[STREAM] Coding mode request body:', requestBody);
      } else {
        // Standard chat request
        requestBody = {
          messages: messagesToSend.map(m => ({
            role: m.role,
            content: m.content
          })),
          stream: true,
          user_id: userIdRef.current,
          enable_memory: true,  // Always enable memory to save conversation history
          enable_reasoning: enableReasoning,
          // Nano Banana image generation
          use_nano_banana: useNanoBanana,
          // Light Research (Part 2)
          use_deep_research: useDeepResearch,
          // Deep Research V2 (Part 3)
          use_deep_research_v2: useDeepResearchV2,
          // Veo 3.1 video generation
          use_veo: useVeo,
          // Sora 2 video generation
          use_sora2: useSora2,
          ...(useNanoBanana && {
            image_resolution: '4K',  // Highest resolution for best quality
            image_aspect_ratio: '16:9',
            num_images: 1,
            // Include attached images for editing/blending (only when Nano Banana is active)
            ...(attachedImageData && attachedImageData.length > 0 && {
              attached_images: attachedImageData
            })
          }),
          ...(useVeo && {
            video_resolution: '720p',  // 720p for now (faster), can upgrade to 1080p
            video_aspect_ratio: '16:9',
            video_duration: 8,  // Max duration
            use_fast_video_model: false,  // Use full quality model
            // Include attached images for image-to-video generation
            ...(attachedImageData && attachedImageData.length > 0 && {
              attached_images: attachedImageData
            })
          }),
          ...(useSora2 && {
            sora_size: '1280x720',  // 720p for faster generation
            sora_seconds: 8,  // Duration
            sora_use_pro: false,  // Use standard model for faster iteration
            // Include attached images for image-to-video generation
            ...(attachedImageData && attachedImageData.length > 0 && {
              attached_images: attachedImageData
            })
          }),
          // Always include conversation_id (client generates if new)
          conversation_id: activeConversationId
        };
      }
      console.log('[STREAM] Reasoning enabled:', enableReasoning);
      console.log('[STREAM] Nano Banana enabled:', useNanoBanana);
      console.log('[STREAM] Deep Research enabled:', useDeepResearch);
      console.log('[STREAM] Veo enabled:', useVeo);
      console.log('[STREAM] Coding mode enabled:', useCodingMode);
      console.log('[STREAM] Attached images:', attachedImageData?.length || 0);

      const response = await fetchFn(endpoint, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify(requestBody)
      });

      console.log('[STREAM] Response status:', response.status, response.statusText);
      console.log('[STREAM] Response headers:', response.headers);
      console.log('[STREAM] Response body type:', typeof response.body);
      console.log('[STREAM] Response body:', response.body);

      // Read conversation ID from response header
      const serverConversationId = response.headers.get('X-Conversation-ID');
      console.log('[STREAM] DEBUG: X-Conversation-ID header =', serverConversationId);
      if (serverConversationId) {
        console.log('[STREAM] Server returned conversation ID:', serverConversationId);
        activeConversationId = serverConversationId;  // Update local variable
        setConversationId(serverConversationId);
      } else {
        console.log('[STREAM] WARNING: No X-Conversation-ID header in response!');
      }

      if (!response.ok) {
        const errorText = await response.text();
        console.error('[STREAM] Error response body:', errorText);
        throw new Error(`HTTP error! status: ${response.status} - ${errorText}`);
      }

      const reader = response.body?.getReader();
      if (!reader) {
        console.error('[STREAM] Response body is not readable');
        console.error('[STREAM] Attempting to read as text instead...');
        const text = await response.text();
        console.error('[STREAM] Got text response:', text.substring(0, 200));
        throw new Error('Response body is not readable - streaming not supported');
      }

      console.log('[STREAM] Reader obtained, starting to read stream...');
      const decoder = new TextDecoder();

      // Add empty assistant message for streaming
      updateMessages([...messagesRef.current, {
        role: 'assistant',
        content: '',
        timestamp: new Date()
      }]);

      let streamDone = false;
      let buffer = ''; // Buffer for incomplete lines across chunks

      try {
        while (true) {
          console.log(`[STREAM] Reading chunk #${++chunkCount}...`);
          const { done, value } = await reader.read();

          if (done) {
            console.log('[STREAM] [OK] Stream complete (done=true)');
            streamDone = true;
            break;
          }

          console.log(`[STREAM] Chunk #${chunkCount} received, length:`, value?.length || 0);
          const chunk = decoder.decode(value, { stream: true });
          console.log(`[STREAM] Decoded chunk (first 200 chars):`, chunk.substring(0, 200));

          // Append to buffer and split by double newline (SSE event separator)
          buffer += chunk;
          const events = buffer.split('\n\n');
          // Keep the last incomplete event in buffer
          buffer = events.pop() || '';

          // Process complete events
          const lines: string[] = [];
          for (const event of events) {
            const eventLines = event.split('\n');
            lines.push(...eventLines);
          }
          console.log(`[STREAM] Processing ${lines.length} lines from ${events.length} events`);

          for (const line of lines) {
            if (!line.trim()) {
              continue;
            }
            
            lineCount++;
            if (line.startsWith('data: ')) {
              const data = line.slice(6).trim();
              console.log(`[STREAM] Line #${lineCount} - data:`, data.substring(0, 100));
              
              if (data === '[DONE]') {
                console.log('[STREAM] [OK] Received [DONE] signal');
                streamDone = true;
                break;
              }

              if (!data) {
                console.log(`[STREAM] Line #${lineCount} - empty data, skipping`);
                continue;
              }

              try {
                const parsed = JSON.parse(data);
                console.log(`[STREAM] Line #${lineCount} - parsed JSON:`, JSON.stringify(parsed).substring(0, 200));

                // Handle new status event format (type: "status")
                if (parsed.type === 'status') {
                  console.log(`[STREAM] [STATUS] ${parsed.status}: ${parsed.detail}`);
                  setStatusInfo({
                    status: parsed.status,
                    detail: parsed.detail || ''
                  });
                  // Also set legacy toolStatus for backward compatibility
                  setToolStatus(parsed.detail || parsed.status);

                  // Handle new conversation ID from coding mode
                  if (parsed.conversation_id) {
                    console.log('[STREAM] Got conversation ID from status:', parsed.conversation_id);
                    activeConversationId = parsed.conversation_id;
                    setConversationId(parsed.conversation_id);
                  }
                  continue;
                }

                // Handle title update event (auto-generated title from backend)
                if (parsed.type === 'title_update') {
                  console.log('[STREAM] [TITLE_UPDATE] New title:', parsed.title);
                  if (parsed.conversation_id && parsed.title) {
                    updateConversationLocal(parsed.conversation_id, { title: parsed.title });
                  }
                  continue;
                }

                // Handle deep research agent events
                if (parsed.type === 'subagent_started') {
                  const agent = parsed.agent as AgentType;
                  console.log(`[STREAM] [LIGHT_RESEARCH] Agent started: ${agent}`);
                  setLightResearchProgress(prev => ({
                    ...prev,
                    agents: {
                      ...prev.agents,
                      [agent]: { status: 'running' as AgentStatus }
                    }
                  }));
                  continue;
                }

                if (parsed.type === 'subagent_progress') {
                  const agent = parsed.agent as AgentType;
                  console.log(`[STREAM] [LIGHT_RESEARCH] Agent progress: ${agent} - iter ${parsed.iteration}, tools ${parsed.tool_calls}, sources ${parsed.sources}, facts ${parsed.facts}`);
                  setLightResearchProgress(prev => ({
                    ...prev,
                    agents: {
                      ...prev.agents,
                      [agent]: {
                        status: 'running' as AgentStatus,
                        iteration: parsed.iteration,
                        toolCalls: parsed.tool_calls,
                        sources: parsed.sources,
                        facts: parsed.facts,
                      }
                    }
                  }));
                  continue;
                }

                if (parsed.type === 'subagent_complete') {
                  const agent = parsed.agent as AgentType;
                  console.log(`[STREAM] [LIGHT_RESEARCH] Agent complete: ${agent} - ${parsed.sources} sources, ${parsed.facts} facts, ${parsed.time?.toFixed(1)}s`);
                  setLightResearchProgress(prev => ({
                    ...prev,
                    agents: {
                      ...prev.agents,
                      [agent]: {
                        status: 'complete' as AgentStatus,
                        sources: parsed.sources,
                        facts: parsed.facts,
                        executionTime: parsed.time,
                      }
                    }
                  }));
                  continue;
                }

                if (parsed.type === 'agent_complete') {
                  const agent = parsed.agent as AgentType;
                  console.log(`[STREAM] [LIGHT_RESEARCH] Agent final: ${agent} - success: ${parsed.success}`);
                  setLightResearchProgress(prev => ({
                    ...prev,
                    agents: {
                      ...prev.agents,
                      [agent]: {
                        status: parsed.success ? 'complete' as AgentStatus : 'error' as AgentStatus,
                        sources: parsed.sources_count,
                        facts: parsed.facts_count,
                        executionTime: parsed.execution_time,
                        error: parsed.error,
                      }
                    }
                  }));
                  continue;
                }

                // ====== DEEP RESEARCH V2 EVENT HANDLERS ======

                // Handle Deep Research V2 qualifying (initial status)
                if (parsed.type === 'deep_v2_qualifying') {
                  console.log(`[STREAM] [DEEP_V2] Qualifying phase started for research ${parsed.research_id}`);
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
                  console.log(`[STREAM] [DEEP_V2] Clarification needed: ${parsed.questions?.length || 0} questions`);
                  setDeepResearchV2Progress(prev => ({
                    ...prev,
                    isActive: true,
                    researchId: parsed.research_id || prev.researchId,
                    phase: 'qualifying' as DeepResearchV2Phase,
                    clarificationQuestions: parsed.questions || [],
                    message: parsed.message || 'Please answer the following questions to help focus the research:',
                    progress: 5,
                  }));
                  setIsStreaming(false);
                  continue;
                }

                // Handle Deep Research V2 angles generated
                if (parsed.type === 'deep_v2_angles_generated') {
                  console.log(`[STREAM] [DEEP_V2] Angles generated:`, parsed.angles);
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
                  console.log(`[STREAM] [DEEP_V2] Round 1 started: ${parsed.agent_count} agents`);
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
                  console.log(`[STREAM] [DEEP_V2] Agent ${parsed.agent_id} started: ${parsed.angle_title}`);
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
                  console.log(`[STREAM] [DEEP_V2] Agent ${parsed.agent_id} search #${parsed.search_count} (${parsed.source_count} sources): ${parsed.query?.substring(0, 50)}...`);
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
                  console.log(`[STREAM] [DEEP_V2] Report chunk for ${agentId}: ${(parsed.chunk || '').length} chars`);
                  setDeepResearchV2Progress(prev => {
                    const existingAgent = prev.agents[agentId];
                    const newContent = (existingAgent?.reportContent || '') + (parsed.chunk || '');
                    console.log(`[STREAM] [DEEP_V2] ${agentId} reportContent now ${newContent.length} chars`);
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
                  console.log(`[STREAM] [DEEP_V2] Agent ${parsed.agent_id} complete: ${parsed.searches} searches, ${parsed.sources} sources, ${parsed.word_count} words`);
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
                  console.log(`[STREAM] [DEEP_V2] Round 1 complete`);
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
                  console.log(`[STREAM] [DEEP_V2] Round 2 started (cross-pollination)`);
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
                  console.log(`[STREAM] [DEEP_V2] Round 2 complete: ${parsed.total_connections} connections`);
                  setDeepResearchV2Progress(prev => ({
                    ...prev,
                    progress: 80,
                    message: `Round 2 complete. ${parsed.total_connections || 0} connections found.`,
                  }));
                  continue;
                }

                // Handle Deep Research V2 synthesizing
                if (parsed.type === 'deep_v2_synthesizing') {
                  console.log(`[STREAM] [DEEP_V2] Generating synthesis`);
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
                  console.log(`[STREAM] [DEEP_V2] Research complete`);
                  console.log(`[STREAM] [DEEP_V2] Agent reports:`, parsed.agent_reports);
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
                  console.error(`[STREAM] [DEEP_V2] Error:`, parsed.error);
                  setDeepResearchV2Progress(prev => ({
                    ...prev,
                    phase: 'error' as DeepResearchV2Phase,
                    error: parsed.error || 'Unknown error',
                    message: `Error: ${parsed.error}`,
                  }));
                  continue;
                }

                // Handle Deep Research V2 essay start (1500-word essay after dashboard)
                if (parsed.type === 'deep_v2_essay_start') {
                  console.log(`[STREAM] [DEEP_V2] Essay generation starting`);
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
                  console.log(`[STREAM] [DEEP_V2] Essay complete: ${parsed.word_count} words`);
                  setDeepResearchV2Progress(prev => ({
                    ...prev,
                    message: `Essay complete (${parsed.word_count} words)`,
                  }));
                  continue;
                }

                // Handle Deep Research V2 essay error
                if (parsed.type === 'deep_v2_essay_error') {
                  console.error(`[STREAM] [DEEP_V2] Essay error:`, parsed.error);
                  // Don't set phase to error - the research itself completed successfully
                  setDeepResearchV2Progress(prev => ({
                    ...prev,
                    message: `Essay generation failed: ${parsed.error}`,
                  }));
                  continue;
                }

                // Handle reasoning blocks (Freya coding mode)
                if (parsed.type === 'reasoning') {
                  console.log(`[STREAM] [REASONING] Received reasoning block:`, parsed.text?.substring(0, 100));
                  reasoningBlocks.push(parsed.text || '');

                  // Update message with reasoning blocks
                  const current = [...messagesRef.current];
                  const lastMsg = current[current.length - 1];

                  if (lastMsg?.role === 'assistant') {
                    current[current.length - 1] = {
                      ...lastMsg,
                      reasoningBlocks: [...reasoningBlocks],
                      timestamp: lastMsg.timestamp || new Date()
                    };
                  } else {
                    current.push({
                      role: 'assistant',
                      content: '',
                      reasoningBlocks: [...reasoningBlocks],
                      timestamp: new Date()
                    });
                  }
                  updateMessages(current);
                  continue;
                }

                // Handle tool_call events (Freya coding mode)
                if (parsed.type === 'tool_call') {
                  console.log(`[STREAM] [TOOL_CALL] ${parsed.name}:`, parsed.arguments?.substring(0, 100));
                  setToolStatus(`Using ${parsed.name}...`);
                  setStatusInfo({
                    status: 'tool_call',
                    detail: `Using ${parsed.name}...`
                  });
                  continue;
                }

                // Handle tool_result events (Freya coding mode)
                if (parsed.type === 'tool_result') {
                  console.log(`[STREAM] [TOOL_RESULT] Tool completed:`, parsed.id);
                  setToolStatus(null);
                  setStatusInfo(null);
                  continue;
                }

                // Handle image generation response (Nano Banana)
                if (parsed.type === 'images') {
                  console.log(`[STREAM] [IMAGES] Received ${parsed.images?.length || 0} image(s)`);
                  setToolStatus(null);
                  setStatusInfo(null);

                  // Update assistant message with images
                  const current = [...messagesRef.current];
                  const lastMsg = current[current.length - 1];

                  if (lastMsg?.role === 'assistant') {
                    current[current.length - 1] = {
                      ...lastMsg,
                      images: parsed.images,
                      timestamp: lastMsg.timestamp || new Date()
                    };
                  } else {
                    current.push({
                      role: 'assistant',
                      content: '',
                      images: parsed.images,
                      timestamp: new Date()
                    });
                  }
                  updateMessages(current);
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
                  console.log(`[STREAM] [VIDEO] Received video: ${videoData.duration}s at ${videoData.resolution}`);
                  setToolStatus(null);
                  setStatusInfo(null);

                  // Update assistant message with video
                  const current = [...messagesRef.current];
                  const lastMsg = current[current.length - 1];

                  if (lastMsg?.role === 'assistant') {
                    current[current.length - 1] = {
                      ...lastMsg,
                      video: videoData,
                      timestamp: lastMsg.timestamp || new Date()
                    };
                  } else {
                    current.push({
                      role: 'assistant',
                      content: '',
                      video: videoData,
                      timestamp: new Date()
                    });
                  }
                  updateMessages(current);
                  continue;
                }

                // Handle search images from Firecrawl web search
                if (parsed.type === 'searchImages') {
                  console.log(`[STREAM] [SEARCH_IMAGES] Received ${parsed.searchImages?.length || 0} image(s)`);

                  // Update assistant message with search images
                  const current = [...messagesRef.current];
                  const lastMsg = current[current.length - 1];

                  if (lastMsg?.role === 'assistant') {
                    current[current.length - 1] = {
                      ...lastMsg,
                      searchImages: parsed.searchImages,
                      timestamp: lastMsg.timestamp || new Date()
                    };
                  } else {
                    current.push({
                      role: 'assistant',
                      content: '',
                      searchImages: parsed.searchImages,
                      timestamp: new Date()
                    });
                  }
                  updateMessages(current);
                  continue;
                }

                // Handle content event (including from image generation completion message)
                if (parsed.type === 'content') {
                  console.log(`[STREAM] [CONTENT] Received content:`, parsed.content?.substring(0, 100));
                  setToolStatus(null);
                  setStatusInfo(null);
                  assistantMessage += parsed.content || '';

                  const current = [...messagesRef.current];
                  const lastMsg = current[current.length - 1];

                  if (lastMsg?.role === 'assistant') {
                    current[current.length - 1] = {
                      ...lastMsg,
                      content: assistantMessage,
                      // Preserve reasoning blocks if present
                      reasoningBlocks: reasoningBlocks.length > 0 ? [...reasoningBlocks] : lastMsg.reasoningBlocks,
                      timestamp: lastMsg.timestamp || new Date()
                    };
                  } else {
                    current.push({
                      role: 'assistant',
                      content: assistantMessage,
                      reasoningBlocks: reasoningBlocks.length > 0 ? [...reasoningBlocks] : undefined,
                      timestamp: new Date()
                    });
                  }
                  updateMessages(current);
                  continue;
                }

                // Handle done event
                if (parsed.type === 'done') {
                  console.log('[STREAM] [DONE] Stream complete signal received');
                  streamDone = true;
                  break;
                }

                // Handle error event
                if (parsed.type === 'error') {
                  console.error('[STREAM] [ERROR] Server error:', parsed.error);
                  setToolStatus(null);
                  setStatusInfo(null);

                  const current = [...messagesRef.current];
                  const lastMsg = current[current.length - 1];

                  if (lastMsg?.role === 'assistant') {
                    current[current.length - 1] = {
                      ...lastMsg,
                      content: `Error: ${parsed.error}`,
                      timestamp: lastMsg.timestamp || new Date()
                    };
                  } else {
                    current.push({
                      role: 'assistant',
                      content: `Error: ${parsed.error}`,
                      timestamp: new Date()
                    });
                  }
                  updateMessages(current);
                  continue;
                }

                // Handle tool execution status (legacy format)
                if (parsed.status === 'executing_tool') {
                  const toolName = parsed.tool || '';
                  const query = parsed.query || '';
                  const statusMessage = getToolMessage(toolName, query);
                  console.log(`[STREAM] [TOOL] Tool execution status: ${statusMessage}`);
                  setToolStatus(statusMessage);
                  setStatusInfo({
                    status: 'tool_call',
                    detail: statusMessage
                  });
                  continue;
                }

                // Handle status updates (searching, accessing files, etc.)
                if (parsed.status) {
                  console.log(`[STREAM] 📊 Status update:`, parsed.status, parsed.query ? `query: ${parsed.query}` : '');
                  const current = [...messagesRef.current];
                  const lastMsg = current[current.length - 1];
                  
                  // Determine loading message based on status or tool type
                  let loadingMessage = 'Thinking...';
                  if (parsed.status === 'searching') {
                    loadingMessage = 'Searching web...';
                  } else if (parsed.status === 'accessing_files' || parsed.tool === 'list_directory' || parsed.tool === 'read_file') {
                    loadingMessage = 'Accessing files...';
                  }
                  console.log(`[STREAM] Loading message: ${loadingMessage}`);
                  
                  if (lastMsg?.role === 'assistant') {
                    current[current.length - 1] = {
                      role: 'assistant',
                      content: '',
                      isSearching: parsed.status === 'searching',
                      searchQuery: parsed.query || '',
                      timestamp: lastMsg.timestamp || new Date()
                    };
                  } else {
                    current.push({
                      role: 'assistant',
                      content: '',
                      isSearching: parsed.status === 'searching',
                      searchQuery: parsed.query || '',
                      timestamp: new Date()
                    });
                  }
                  updateMessages(current);
                  continue;
                }
                
                // Handle tool calls (transparent - don't show to user, just keep loading)
                const toolCalls = parsed.choices?.[0]?.delta?.tool_calls;
                if (toolCalls) {
                  console.log('[STREAM] [TOOL] Tool call detected:', toolCalls);
                  
                  // Detect tool type from function name
                  const toolCall = toolCalls[0];
                  const functionName = toolCall?.function?.name || '';
                  console.log(`[STREAM] Tool function name: ${functionName}`);
                  
                  // Update loading message based on tool type
                  const current = [...messagesRef.current];
                  const lastMsg = current[current.length - 1];
                  
                  // Desktop Commander tools: list_directory, read_file, search_files, start_process, write_file
                  const desktopCommanderTools = ['list_directory', 'read_file', 'search_files', 'start_process', 'write_file'];
                  const isDesktopCommander = desktopCommanderTools.includes(functionName);
                  const isSearchWeb = functionName === 'search_web';
                  
                  console.log(`[STREAM] Tool type - Desktop Commander: ${isDesktopCommander}, Search Web: ${isSearchWeb}`);
                  
                  if (lastMsg?.role === 'assistant') {
                    // Update loading state based on tool type
                    // Note: tool call arguments may be partial during streaming, so don't parse yet
                    current[current.length - 1] = {
                      role: 'assistant',
                      content: '',
                      isSearching: isSearchWeb,
                      searchQuery: '', // Will be set when status update arrives
                      timestamp: lastMsg.timestamp || new Date()
                    };
                    updateMessages(current);
                  }
                  
                  // Keep loading, don't create message - tool execution happens server-side
                  continue;
                }
                
                // Handle content (the actual response)
                const content = parsed.content || parsed.choices?.[0]?.delta?.content;
                if (content) {
                  console.log(`[STREAM] 📝 Content received (${content.length} chars):`, content.substring(0, 100));
                  // Clear status when content starts streaming
                  setToolStatus(null);
                  setStatusInfo(null);
                  assistantMessage += content;
                  console.log(`[STREAM] Total assistant message length: ${assistantMessage.length}`);

                  // Update assistant message in real-time
                  const current = [...messagesRef.current];
                  const lastMsg = current[current.length - 1];

                  if (lastMsg?.role === 'assistant') {
                    current[current.length - 1] = {
                      ...lastMsg,  // Preserve searchImages, images, video, etc.
                      content: assistantMessage,
                      isSearching: false,
                      timestamp: lastMsg.timestamp || new Date()
                    };
                  } else {
                    current.push({
                      role: 'assistant',
                      content: assistantMessage,
                      isSearching: false,
                      timestamp: new Date()
                    });
                  }
                  updateMessages(current);
                } else {
                  console.log(`[STREAM] Line #${lineCount} - No content in parsed data`);
                }
              } catch (e) {
                console.error(`[STREAM] [ERROR] Parse error on line #${lineCount}:`, e);
                console.error(`[STREAM] Raw data that failed to parse:`, data);
                // Continue, don't close stream
              }
            } else {
              console.log(`[STREAM] Line #${lineCount} - Not a data line:`, line.substring(0, 50));
            }
          }
          
          // Break outer loop if [DONE] was received
          if (streamDone) {
            console.log('[STREAM] Breaking outer loop due to streamDone flag');
            break;
          }
        }
        console.log(`[STREAM] [OK] Stream reading loop completed. Total chunks: ${chunkCount}, Total lines: ${lineCount}`);
      } finally {
        // CRITICAL: Always release reader lock and clear loading state
        console.log('[STREAM] Releasing reader lock...');
        reader.releaseLock();
        console.log('[STREAM] Reader lock released');
      }
    } catch (error) {
      console.error('[STREAM] [ERROR] Chat error:', error);
      console.error('[STREAM] Error type:', typeof error);
      console.error('[STREAM] Error constructor:', error?.constructor?.name);
      console.error('[STREAM] Error instanceof Error:', error instanceof Error);
      console.error('[STREAM] Error stack:', error instanceof Error ? error.stack : 'No stack trace');
      console.error('[STREAM] Error keys:', error ? Object.keys(error) : 'null/undefined');
      console.error('[STREAM] Error JSON:', JSON.stringify(error, null, 2));

      // Determine error message with more detail
      let errorMessage = 'Unknown error';
      if (error instanceof Error) {
        errorMessage = error.message;
      } else if (error && typeof error === 'object') {
        errorMessage = JSON.stringify(error);
      } else if (error) {
        errorMessage = String(error);
      }

      // Clear status on error
      setToolStatus(null);
      setStatusInfo(null);
      // Add error message
      const current = [...messagesRef.current];
      const lastMsg = current[current.length - 1];
      if (lastMsg?.role === 'assistant' && lastMsg.content === '') {
        current[current.length - 1] = {
          role: 'assistant',
          content: `Error: ${errorMessage}`,
          timestamp: lastMsg.timestamp || new Date()
        };
      } else {
        current.push({
          role: 'assistant',
          content: `Error: ${errorMessage}`,
          timestamp: new Date()
        });
      }
      updateMessages(current);
    } finally {
      console.log('[STREAM] Setting isStreaming to false');
      setIsStreaming(false);
      // Clear status when stream completes
      setToolStatus(null);
      setStatusInfo(null);
      // Keep deep research dashboard visible after completion (don't reset isActive)
      console.log('[STREAM] [OK] Stream handling complete');

      // DEBUG: Log values before callback
      console.log('[STREAM] DEBUG: activeConversationId =', activeConversationId);
      console.log('[STREAM] DEBUG: onConversationUpdate =', !!onConversationUpdate);

      // Notify conversation update to refresh sidebar
      if (onConversationUpdate && activeConversationId) {
        console.log('[STREAM] Notifying conversation update:', activeConversationId);
        onConversationUpdate(activeConversationId);
      } else {
        console.log('[STREAM] Callback NOT called - missing:', {
          hasCallback: !!onConversationUpdate,
          hasConvId: !!activeConversationId
        });
      }
    }
  }, [isStreaming, conversationId, onConversationUpdate]);

  const clearMessages = useCallback(() => {
    updateMessages([]);
    setToolStatus(null);
    setStatusInfo(null);
  }, []);

  const newConversation = useCallback(() => {
    updateMessages([]);
    setToolStatus(null);
    setStatusInfo(null);
    setConversationId(null);  // Clear conversation ID, backend will create new one
    // Reset light research progress for new conversation
    setLightResearchProgress({
      isActive: false,
      agents: { ...initialAgentProgress },
    });
    // Reset Deep Research V2 progress for new conversation
    setDeepResearchV2Progress(initialDeepResearchV2Progress);
    console.log('[MEMORY] Starting new conversation (backend will create ID)');
  }, []);

  const loadConversation = useCallback(async (convId: string) => {
    try {
      console.log('[MEMORY] Loading conversation:', convId);
      const data = await fetchConversationMessages(convId);

      // Convert backend messages to frontend Message type
      // Filter out system messages and synthesis messages (shown in dashboard instead)
      const loadedMessages: Message[] = data.messages
        .filter(msg => {
          // Filter out system messages
          if (msg.role !== 'user' && msg.role !== 'assistant') return false;
          // Filter out synthesis messages (shown in Deep Research dashboard)
          if (msg.metadata?.type === 'synthesis') return false;
          return true;
        })
        .map(msg => {
        const message: Message = {
          role: msg.role as 'user' | 'assistant',
          content: msg.content,
          timestamp: new Date(msg.timestamp)
        };

        // Restore images from metadata (Nano Banana generations)
        if (msg.metadata?.images) {
          console.log('[MEMORY] Restoring', msg.metadata.images.length, 'images from metadata');
          message.images = msg.metadata.images;
        }

        // Restore video from metadata (Veo 3.1 generations)
        if (msg.metadata?.video) {
          console.log('[MEMORY] Restoring video from metadata:', msg.metadata.video.duration + 's');
          message.video = msg.metadata.video;
        }

        // Restore search images from metadata (Firecrawl web searches)
        if (msg.metadata?.searchImages) {
          console.log('[MEMORY] Restoring', msg.metadata.searchImages.length, 'search images from metadata');
          message.searchImages = msg.metadata.searchImages;
        }

        return message;
      });

      console.log('[MEMORY] Loaded', loadedMessages.length, 'messages');
      updateMessages(loadedMessages);
      setConversationId(convId);
      setToolStatus(null);

      // Restore light research progress from localStorage
      const savedProgress = loadLightResearchProgress(convId);
      if (savedProgress) {
        console.log('[MEMORY] Restoring light research progress for conversation:', convId);
        setLightResearchProgress(savedProgress);
      } else {
        // Reset to initial state if no saved progress
        setLightResearchProgress({
          isActive: false,
          agents: { ...initialAgentProgress },
        });
      }

      // Restore Deep Research V2 progress from localStorage
      const savedDeepV2Progress = loadDeepResearchV2Progress(convId);
      if (savedDeepV2Progress) {
        console.log('[MEMORY] Restoring Deep Research V2 progress for conversation:', convId);
        // Also check if we have a synthesis message in DB that's not in localStorage
        const synthesisMsg = data.messages.find(msg => msg.metadata?.type === 'synthesis');
        if (synthesisMsg && !savedDeepV2Progress.synthesisText) {
          console.log('[MEMORY] Restoring synthesis from DB message');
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
          console.log('[MEMORY] Found synthesis message, creating minimal deep research state');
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
      console.error('[MEMORY] Failed to load conversation:', error);
      // Don't throw - just log error and keep current state
    }
  }, []);

  // Continue Deep Research V2 after user answers clarification questions
  const continueDeepResearchV2 = useCallback(async (userResponse: string) => {
    const researchId = deepResearchV2Progress.researchId;
    if (!researchId) {
      console.error('[DEEP_V2] No research ID for continue');
      return;
    }

    console.log('[DEEP_V2] Continuing research with user response:', userResponse);
    setIsStreaming(true);
    setDeepResearchV2Progress(prev => ({
      ...prev,
      message: 'Processing your response...',
    }));

    try {
      const response = await fetch(`${API_BASE}/api/deep-research-v2/continue`, {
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
      console.log('[DEEP_V2] Continue response:', result);

      if (result.status === 'qualifying') {
        // Still needs more clarification
        setDeepResearchV2Progress(prev => ({
          ...prev,
          clarificationQuestions: result.questions || [],
          message: result.message || 'Please answer additional questions:',
        }));
        setIsStreaming(false);
      } else if (result.status === 'started') {
        // Research started, update with angles
        console.log('[DEEP_V2] Research started, setting up state and SSE');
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
        console.log('[DEEP_V2] Connecting to SSE stream for research:', researchId);
        const eventSource = new EventSource(`${API_BASE}/api/deep-research-v2/stream/${researchId}`);

        eventSource.onmessage = (event) => {
          try {
            const parsed = JSON.parse(event.data);
            console.log('[DEEP_V2] SSE event:', parsed.type);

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
              setIsStreaming(false);
            } else if (parsed.type === 'deep_v2_error') {
              setDeepResearchV2Progress(prev => ({
                ...prev,
                phase: 'error',
                error: parsed.error || 'Unknown error',
              }));
              eventSource.close();
              setIsStreaming(false);
            }
          } catch (e) {
            console.error('[DEEP_V2] Error parsing SSE event:', e);
          }
        };

        eventSource.onerror = (error) => {
          console.error('[DEEP_V2] SSE error:', error);
          // Don't hide the component - just log the error
          // The component stays visible so user can see the last state
          eventSource.close();
          setIsStreaming(false);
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
        setIsStreaming(false);
      }
    } catch (error) {
      console.error('[DEEP_V2] Error continuing research:', error);
      setDeepResearchV2Progress(prev => ({
        ...prev,
        phase: 'error' as DeepResearchV2Phase,
        error: error instanceof Error ? error.message : 'Unknown error',
      }));
      setIsStreaming(false);
    }
  }, [deepResearchV2Progress.researchId]);

  return {
    messages,
    sendMessage,
    isStreaming,
    clearMessages,
    newConversation,
    loadConversation,
    conversationId,
    toolStatus,
    statusInfo,
    chatMode,
    setChatMode,
    lightResearchProgress,
    deepResearchV2Progress,
    continueDeepResearchV2,
  };
};

