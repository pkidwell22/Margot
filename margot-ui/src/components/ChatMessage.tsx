import React, { useState, useEffect } from 'react';
import { Message } from '../types';
import { SearchResults } from './SearchResults';
import { SearchImageGallery } from './SearchImageGallery';
import { formatTimestamp } from '../utils/formatTimestamp';
import { ReasoningBlock } from './ReasoningBlock';
import ReactMarkdown from 'react-markdown';
import { Download } from 'lucide-react';
import { logger } from '../utils/logger';
import {
  remarkPlugins,
  rehypePlugins,
  createMarkdownComponents,
  processContent,
} from '../utils/markdownConfig';

interface ChatMessageProps {
  message: Message;
  index: number;
}

const MODEL_DISPLAY_NAMES: Record<string, string> = {
  'x-ai/grok-4.1-fast': 'Grok 4.1 Fast',
  'x-ai/grok-4.1-fast:free': 'Grok 4.1 Fast',
  'x-ai/grok-4': 'Grok 4',
  'anthropic/claude-sonnet-4.6': 'Claude Sonnet 4.6',
  'anthropic/claude-opus-4.1': 'Claude Opus 4.1',
  'openai/gpt-5.4': 'GPT-5.4',
  'google/gemini-3.1-pro-preview-customtools': 'Gemini 3.1 Pro',
  'google/gemini-3-flash-preview': 'Gemini 3 Flash',
  'google/gemini-2.5-flash': 'Gemini 2.5 Flash',
  'moonshotai/kimi-k2.5': 'Kimi K2.5',
  'z-ai/glm-5': 'GLM-5',
  'minimax/minimax-m2.5': 'MiniMax M2.5',
  'minimax/minimax-m2.7': 'MiniMax M2.7',
};

function formatModelDisplayName(model: string): string {
  const normalized = model.trim();
  if (!normalized) return '';
  if (MODEL_DISPLAY_NAMES[normalized]) return MODEL_DISPLAY_NAMES[normalized];

  const tail = normalized.split('/').pop() || normalized;
  return tail
    .split(/[-_:]+/)
    .filter(Boolean)
    .map(part => (/^[a-z]$/i.test(part) ? part.toUpperCase() : part.charAt(0).toUpperCase() + part.slice(1)))
    .join(' ');
}

// Copy button for entire message
const MessageCopyButton = ({ content }: { content: string }) => {
  const [copied, setCopied] = useState(false);

  const handleCopy = async (e: React.MouseEvent) => {
    e.stopPropagation();
    try {
      await navigator.clipboard.writeText(content);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch (err) {
      logger.error('Failed to copy message:', err);
    }
  };

  return (
    <button
      className={`message-copy-button ${copied ? 'copied' : ''}`}
      onClick={handleCopy}
      title={copied ? 'Copied!' : 'Copy message'}
    >
      {copied ? (
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <polyline points="20 6 9 17 4 12" />
        </svg>
      ) : (
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <rect x="9" y="9" width="13" height="13" rx="2" ry="2" />
          <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1" />
        </svg>
      )}
    </button>
  );
};

export const ChatMessage = ({ message, index }: ChatMessageProps) => {
  const isUser = message.role === 'user';
  const isSearchResult = message.content?.includes('Search results for') ||
                         (message.content?.includes('Title:') && message.content?.includes('URL:'));

  // Lightbox state for enlarged images
  const [enlargedImage, setEnlargedImage] = useState<string | null>(null);

  // Escape key handler for lightbox
  useEffect(() => {
    const handleEsc = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setEnlargedImage(null);
    };
    if (enlargedImage) {
      document.addEventListener('keydown', handleEsc);
      return () => document.removeEventListener('keydown', handleEsc);
    }
  }, [enlargedImage]);

  return (
    <div
      className={`flex ${isUser ? 'justify-end' : 'justify-start'} message-wrapper fade-slide-up`}
      style={{ animationDelay: `${index * 0.05}s` }}
    >
      <div
        className={`message message-${isUser ? 'user' : 'assistant'} ${
          isSearchResult ? 'message-search-result' : ''
        }`}
      >
        {/* Error message for search */}
        {message.searchError && !message.isSearching && (
          <div className="error-message-card">
            <div className="error-icon">Error</div>
            <p className="error-text">Search failed: {message.searchError}</p>
            <button className="error-retry-button">Retry</button>
          </div>
        )}

        {/* Search results */}
        {isSearchResult && message.content && (
          <SearchResults content={message.content} />
        )}

        {/* Reasoning blocks (Coding mode) */}
        {message.reasoningBlocks && message.reasoningBlocks.length > 0 && (
          <div className="reasoning-blocks">
            {message.reasoningBlocks.map((block, idx) => (
              <ReasoningBlock key={idx} text={block} index={idx} />
            ))}
          </div>
        )}

        {/* Generated images (Nano Banana) */}
        {message.images && message.images.length > 0 && (
          <div className="message-images">
            {message.images.map((img, idx) => (
              <div key={idx} className="generated-image-container">
                <img
                  src={`data:${img.mime_type};base64,${img.image_data}`}
                  alt={`Generated image ${idx + 1}`}
                  className="generated-image"
                />
                <div className="generated-image-meta">
                  <span className="image-resolution">{img.resolution}</span>
                  {img.aspect_ratio && <span className="image-aspect">{img.aspect_ratio}</span>}
                  <span className="image-cost">${img.cost_estimate.toFixed(3)}</span>
                </div>
              </div>
            ))}
          </div>
        )}

        {/* Generated video (Veo 3.1) */}
        {message.video && (
          <div className="message-video">
            <div className="generated-video-container">
              <video
                src={`data:${message.video.mime_type};base64,${message.video.video_data}`}
                controls
                autoPlay={false}
                className="generated-video"
              />
              <button
                className="video-download-button"
                onClick={() => {
                  const link = document.createElement('a');
                  link.href = `data:${message.video!.mime_type};base64,${message.video!.video_data}`;
                  link.download = `margot-video-${Date.now()}.mp4`;
                  document.body.appendChild(link);
                  link.click();
                  document.body.removeChild(link);
                }}
                title="Download video"
              >
                <Download size={16} />
              </button>
            </div>
          </div>
        )}

        {/* Search images gallery (from web search) */}
        {message.searchImages && message.searchImages.length >= 2 && (
          <SearchImageGallery images={message.searchImages} />
        )}

        {/* Regular message content */}
        {message.content && !isSearchResult && (
          <div className="message-content">
            <ReactMarkdown
              remarkPlugins={remarkPlugins}
              rehypePlugins={rehypePlugins}
              components={createMarkdownComponents({ onImageDoubleClick: setEnlargedImage })}
            >
              {processContent(message.content)}
            </ReactMarkdown>
          </div>
        )}

        {message.interrupted && !isUser && (
          <div className="message-interrupted-note">
            Response interrupted before completion.
          </div>
        )}

      </div>

      {/* Message actions (copy button + timestamp) - below the bubble */}
      <div className={`message-actions ${isUser ? 'message-actions-right' : 'message-actions-left'}`}>
        {message.content && (
          <MessageCopyButton content={message.content} />
        )}
        {message.timestamp && (
          <span className="message-timestamp">
            {formatTimestamp(message.timestamp)}
          </span>
        )}
        {message.model && (
          <span className="message-timestamp message-model-label">
            {formatModelDisplayName(message.model)}
          </span>
        )}
      </div>

      {/* Image Lightbox Modal */}
      {enlargedImage && (
        <div
          className="image-lightbox-overlay"
          onClick={() => setEnlargedImage(null)}
        >
          <img
            src={enlargedImage}
            alt="Enlarged view"
            className="image-lightbox-content"
            onClick={(e) => e.stopPropagation()}
          />
        </div>
      )}
    </div>
  );
};
