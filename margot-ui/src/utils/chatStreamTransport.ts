/**
 * chatStreamTransport.ts
 *
 * Pure functions for SSE/fetch connection setup, URL building,
 * and request body construction for chat streaming.
 * No React hooks or state -- only data transformations.
 */

import { API_BASE_URL, API_CHAT_URL, API_CODING_URL } from '../config/api';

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
  useCodingMode?: boolean;
  attachedImageData?: string[];
  attachmentRefs?: AttachmentRef[];
}

/**
 * Returns the correct endpoint URL based on mode.
 */
export function getEndpointUrl(useCodingMode: boolean): string {
  return useCodingMode ? API_CODING_URL : API_CHAT_URL;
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
    useCodingMode = false,
    attachedImageData,
    attachmentRefs,
  } = opts;

  const trimmedContent = messages[messages.length - 1]?.content ?? '';

  if (useCodingMode) {
    return {
      message: trimmedContent,
      user_id: userId,
      conversation_id: conversationId,
    };
  }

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
 * Opens a streaming fetch connection and returns the response.
 * Caller is responsible for reading the body stream.
 */
export async function openStreamConnection(
  endpoint: string,
  body: Record<string, unknown>,
): Promise<Response> {
  const response = await fetch(endpoint, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });

  if (!response.ok) {
    const errorText = await response.text();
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
