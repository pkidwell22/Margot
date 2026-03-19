/**
 * chatStreamTransport.ts
 *
 * Pure functions for SSE/fetch connection setup, URL building,
 * and request body construction for chat streaming.
 * No React hooks or state -- only data transformations.
 */

import { API_BASE_URL, API_CHAT_URL } from '../config/api';

/** Minimal message shape sent to the backend. */
export interface OutboundMessage {
  role: string;
  content: string;
}

/** Reference to an uploaded file to be resolved server-side. */
export interface AttachmentRef {
  id: string;
  filename: string;
  mimeType?: string;
}

export interface StreamRequestOptions {
  messages: OutboundMessage[];
  userId: string;
  conversationId: string;
  enableReasoning?: boolean;
  useNanoBanana?: boolean;
  useDeepResearch?: boolean;
  useDeepResearchV2?: boolean;
  useVeo?: boolean;
  useSora2?: boolean;
  attachedImageData?: string[];
  attachmentRefs?: AttachmentRef[];
  manualSkillNames?: string[];
  model?: string;
  reasoningLevel?: string;
  internetProvider?: string;
}

/**
 * Returns the correct endpoint URL based on mode.
 */
export function getEndpointUrl(): string {
  return API_CHAT_URL;
}

/**
 * Builds the JSON request body for the chat endpoint.
 */
export function buildRequestBody(opts: StreamRequestOptions): Record<string, unknown> {
  const {
    messages,
    userId,
    conversationId,
    enableReasoning = false,
    useNanoBanana = false,
    useDeepResearch = false,
    useDeepResearchV2 = false,
    useVeo = false,
    useSora2 = false,
    attachedImageData,
    attachmentRefs,
    manualSkillNames,
    model,
  } = opts;

  // Build outbound messages, attaching refs to the last user message
  const outboundMessages = messages.map((m, i) => {
    const msg: Record<string, unknown> = { role: m.role, content: m.content };
    if (i === messages.length - 1 && attachmentRefs && attachmentRefs.length > 0) {
      msg.attachment_ids = attachmentRefs.map(r => r.id);
      msg.attachments = attachmentRefs.map(r => ({
        id: r.id,
        filename: r.filename,
        mime_type: r.mimeType,
      }));
    }
    return msg;
  });

  const body: Record<string, unknown> = {
    messages: outboundMessages,
    stream: true,
    user_id: userId,
    enable_memory: true,
    enable_reasoning: enableReasoning,
    use_nano_banana: useNanoBanana,
    use_deep_research: useDeepResearch,
    use_deep_research_v2: useDeepResearchV2,
    use_veo: useVeo,
    use_sora2: useSora2,
    conversation_id: conversationId,
  };

  if (model) {
    body.model = model;
  }

  if (opts.reasoningLevel && opts.reasoningLevel !== 'default') {
    body.reasoning_level = opts.reasoningLevel;
  }

  if (opts.internetProvider) {
    body.internet_provider = opts.internetProvider;
  }

  if (manualSkillNames && manualSkillNames.length > 0) {
    body.manual_skill_names = manualSkillNames;
  }

  if (useNanoBanana) {
    body.image_resolution = '4K';
    body.image_aspect_ratio = '16:9';
    body.num_images = 1;
    if (attachedImageData && attachedImageData.length > 0) {
      body.attached_images = attachedImageData;
    }
  }

  if (useVeo) {
    body.video_resolution = '720p';
    body.video_aspect_ratio = '16:9';
    body.video_duration = 8;
    body.use_fast_video_model = false;
    if (attachedImageData && attachedImageData.length > 0) {
      body.attached_images = attachedImageData;
    }
  }

  if (useSora2) {
    body.sora_size = '1280x720';
    body.sora_seconds = 8;
    body.sora_use_pro = false;
    if (attachedImageData && attachedImageData.length > 0) {
      body.attached_images = attachedImageData;
    }
  }

  return body;
}

/**
 * Error thrown when the backend rejects a coordinator model selection.
 * Callers should catch this specifically to reset the model to default.
 */
export class UnsupportedModelError extends Error {
  constructor(public model: string) {
    super(`Unsupported coordinator model: ${model}`);
    this.name = 'UnsupportedModelError';
  }
}

/**
 * Opens a streaming fetch connection and returns the response.
 * Caller is responsible for reading the body stream.
 */
export async function openStreamConnection(
  endpoint: string,
  body: Record<string, unknown>,
  signal?: AbortSignal,
): Promise<Response> {
  const response = await fetch(endpoint, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal,
  });

  if (!response.ok) {
    const errorText = await response.text();

    // Detect unsupported coordinator model (Phase 3)
    if (response.status === 400) {
      try {
        const errorBody = JSON.parse(errorText);
        if (errorBody?.error?.code === 'unsupported_coordinator_model') {
          throw new UnsupportedModelError(errorBody.error.model || 'unknown');
        }
      } catch (e) {
        if (e instanceof UnsupportedModelError) throw e;
        // JSON parse failed — fall through to generic error
      }
    }

    throw new Error(`HTTP error! status: ${response.status} - ${errorText}`);
  }

  return response;
}

/**
 * Builds the URL for the Deep Research V2 continue endpoint.
 */
export function getDeepResearchContinueUrl(): string {
  return `${API_BASE_URL}/api/deep-research-v2/continue`;
}

/**
 * Builds the URL for the Deep Research V2 SSE stream.
 */
export function getDeepResearchStreamUrl(researchId: string): string {
  return `${API_BASE_URL}/api/deep-research-v2/stream/${researchId}`;
}
