/**
 * chatStateHelpers.ts
 *
 * Pure functions for transforming message arrays, updating the
 * last assistant message, accumulating tool calls, and processing
 * reasoning blocks.
 * No React hooks or state -- only data transformations.
 */

import { Message } from '../types';

/**
 * Returns a copy of `messages` with the last assistant message updated
 * via `updater`.  If the last message is not an assistant message, a
 * new assistant message is appended instead.
 */
export function updateLastAssistantMessage(
  messages: Message[],
  updater: (existing: Message) => Partial<Message>,
): Message[] {
  const current = [...messages];
  const lastMsg = current[current.length - 1];

  if (lastMsg?.role === 'assistant') {
    const updates = updater(lastMsg);
    current[current.length - 1] = {
      ...lastMsg,
      ...updates,
      timestamp: updates.timestamp ?? lastMsg.timestamp ?? new Date(),
    };
  } else {
    const stub: Message = {
      role: 'assistant',
      content: '',
      timestamp: new Date(),
    };
    const updates = updater(stub);
    current.push({ ...stub, ...updates });
  }

  return current;
}

/**
 * Appends content to the running assistant message text and returns
 * the updated messages array plus the new accumulated text.
 */
export function appendAssistantContent(
  messages: Message[],
  accumulatedText: string,
  newChunk: string,
  extraFields?: Partial<Message>,
): { messages: Message[]; accumulatedText: string } {
  const updated = accumulatedText + newChunk;
  const newMessages = updateLastAssistantMessage(messages, (existing) => ({
    ...extraFields,
    content: updated,
    isSearching: false,
    // Preserve existing media attachments
    images: extraFields?.images ?? existing.images,
    searchImages: extraFields?.searchImages ?? existing.searchImages,
    video: extraFields?.video ?? existing.video,
  }));
  return { messages: newMessages, accumulatedText: updated };
}

/**
 * Updates the last assistant message with reasoning blocks.
 */
export function updateReasoningBlocks(
  messages: Message[],
  reasoningBlocks: string[],
): Message[] {
  return updateLastAssistantMessage(messages, () => ({
    reasoningBlocks: [...reasoningBlocks],
  }));
}

/**
 * Updates the last assistant message with image data.
 */
export function updateWithImages(
  messages: Message[],
  images: unknown[],
): Message[] {
  return updateLastAssistantMessage(messages, () => ({
    images: images as Message['images'],
  }));
}

/**
 * Updates the last assistant message with video data.
 */
export function updateWithVideo(
  messages: Message[],
  video: unknown,
): Message[] {
  return updateLastAssistantMessage(messages, () => ({
    video: video as Message['video'],
  }));
}

/**
 * Updates the last assistant message with search images.
 */
export function updateWithSearchImages(
  messages: Message[],
  searchImages: unknown[],
): Message[] {
  return updateLastAssistantMessage(messages, () => ({
    searchImages: searchImages as Message['searchImages'],
  }));
}

/**
 * Updates the last assistant message to show an error.
 */
export function updateWithError(
  messages: Message[],
  errorMessage: string,
): Message[] {
  return updateLastAssistantMessage(messages, () => ({
    content: `Error: ${errorMessage}`,
  }));
}

export function updateAssistantModel(
  messages: Message[],
  model: string,
): Message[] {
  return updateLastAssistantMessage(messages, () => ({ model }));
}

/**
 * Updates the last assistant message to show a search/loading state.
 */
export function updateWithSearchState(
  messages: Message[],
  isSearching: boolean,
  searchQuery: string,
): Message[] {
  return updateLastAssistantMessage(messages, () => ({
    content: '',
    isSearching,
    searchQuery,
  }));
}

/**
 * Determines the conversation type string from the feature flags.
 */
export function resolveConversationType(opts: {
  useNanoBanana: boolean;
  useVeo: boolean;
  useDeepResearchV2: boolean;
  useDeepResearch: boolean;
}): 'main' | 'image' | 'video' | 'research' | 'deep_research_v2' {
  if (opts.useNanoBanana) return 'image';
  if (opts.useVeo) return 'video';
  if (opts.useDeepResearchV2) return 'deep_research_v2';
  if (opts.useDeepResearch) return 'research';
  return 'main';
}
