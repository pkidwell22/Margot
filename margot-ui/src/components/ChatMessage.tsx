import React, { useState } from 'react';
import { Message } from '../types';
import { SearchResults } from './SearchResults';
import { formatTimestamp } from '../utils/formatTimestamp';
import { ReasoningBlock } from './ReasoningBlock';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { open } from '@tauri-apps/plugin-shell';
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter';
import { oneDark } from 'react-syntax-highlighter/dist/esm/styles/prism';
import { Download } from 'lucide-react';

interface ChatMessageProps {
  message: Message;
  index: number;
}

// Highlight file names and commands in plain code blocks
const highlightCodeElements = (text: string): (string | React.ReactElement)[] => {
  // Combined pattern for file names and pip commands
  const patterns = [
    // File names with extensions
    { regex: /(\S+\.(?:json|js|ts|tsx|jsx|css|scss|html|xml|yaml|yml|md|py|rb|go|rs|java|c|cpp|h|hpp|sh|bash|zsh|env|config|conf|txt|log|sql|graphql|vue|svelte|astro|php|swift|kt|scala|ex|exs|erl|hrl|hs|ml|clj|cljs|elm|dart|r|jl|lua|pl|pm|vim|toml|ini|cfg|lock|gitignore|dockerignore|dockerfile|makefile|cmake|gradle|maven|pom|gemfile|rakefile|podfile|cartfile|package|composer|requirements|setup|manifest|procfile|readme|license|changelog|contributing|authors|maintainers|codeowners|editorconfig|prettierrc|eslintrc|babelrc|tsconfig|jsconfig|webpack|rollup|vite|next|nuxt|gatsby|angular|svelte|tailwind|postcss|stylelint|jest|mocha|karma|cypress|playwright|vitest))/gi, className: 'code-filename' },
    // pip command (just the word "pip")
    { regex: /\b(pip)\b/g, className: 'code-command' },
  ];

  // Find all matches with their positions
  const matches: { index: number; length: number; text: string; className: string }[] = [];

  for (const { regex, className } of patterns) {
    let match;
    regex.lastIndex = 0; // Reset regex state
    while ((match = regex.exec(text)) !== null) {
      matches.push({
        index: match.index,
        length: match[1].length,
        text: match[1],
        className,
      });
    }
  }

  // Sort by position
  matches.sort((a, b) => a.index - b.index);

  // Remove overlapping matches (keep first)
  const filteredMatches = matches.filter((match, i) => {
    if (i === 0) return true;
    const prev = matches[i - 1];
    return match.index >= prev.index + prev.length;
  });

  const parts: (string | React.ReactElement)[] = [];
  let lastIndex = 0;

  for (const match of filteredMatches) {
    // Add text before the match
    if (match.index > lastIndex) {
      parts.push(text.slice(lastIndex, match.index));
    }
    // Add the highlighted element
    parts.push(
      <span key={match.index} className={match.className}>{match.text}</span>
    );
    lastIndex = match.index + match.length;
  }

  // Add remaining text
  if (lastIndex < text.length) {
    parts.push(text.slice(lastIndex));
  }

  return parts.length > 0 ? parts : [text];
};

// Copy button component for code blocks
const CopyButton = ({ code }: { code: string }) => {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch (err) {
      console.error('Failed to copy:', err);
    }
  };

  return (
    <button
      className={`code-copy-button ${copied ? 'copied' : ''}`}
      onClick={handleCopy}
      title={copied ? 'Copied!' : 'Copy code'}
    >
      {copied ? (
        // Checkmark icon
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <polyline points="20 6 9 17 4 12" />
        </svg>
      ) : (
        // Copy icon
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <rect x="9" y="9" width="13" height="13" rx="2" ry="2" />
          <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1" />
        </svg>
      )}
    </button>
  );
};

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
      console.error('Failed to copy message:', err);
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

        {/* Regular message content */}
        {message.content && !isSearchResult && (
          <div className="message-content">
            <ReactMarkdown
              remarkPlugins={[remarkGfm]}
              components={{
                h1: ({node, ...props}) => <h1 className="markdown-h1" {...props} />,
                h2: ({node, ...props}) => <h2 className="markdown-h2" {...props} />,
                h3: ({node, ...props}) => <h3 className="markdown-h3" {...props} />,
                p: ({node, ...props}) => <p className="markdown-p" {...props} />,
                strong: ({node, ...props}) => <strong className="markdown-bold" {...props} />,
                em: ({node, ...props}) => <em className="markdown-italic" {...props} />,
                ul: ({node, ...props}) => <ul className="markdown-ul" {...props} />,
                ol: ({node, ...props}) => <ol className="markdown-ol" {...props} />,
                li: ({node, ...props}) => <li className="markdown-li" {...props} />,
                table: ({node, ...props}) => <table className="markdown-table" {...props} />,
                thead: ({node, ...props}) => <thead className="markdown-thead" {...props} />,
                tbody: ({node, ...props}) => <tbody className="markdown-tbody" {...props} />,
                tr: ({node, ...props}) => <tr className="markdown-tr" {...props} />,
                th: ({node, ...props}) => <th className="markdown-th" {...props} />,
                td: ({node, ...props}) => <td className="markdown-td" {...props} />,
                a: ({node, ...props}) => {
                  const handleLinkClick = async (e: React.MouseEvent<HTMLAnchorElement>) => {
                    e.preventDefault();
                    if (props.href) {
                      try {
                        await open(props.href);
                      } catch (error) {
                        console.error('Failed to open URL:', error);
                        window.open(props.href, '_blank', 'noopener,noreferrer');
                      }
                    }
                  };
                  
                  return (
                    <a 
                      className="markdown-link" 
                      target="_blank" 
                      rel="noopener noreferrer"
                      onClick={handleLinkClick}
                      {...props} 
                    />
                  );
                },
                code: ({node, inline, className, children, ...props}: any) => {
                  const match = /language-(\w+)/.exec(className || '');
                  const language = match ? match[1] : '';
                  const codeString = String(children).replace(/\n$/, '');

                  // Syntax highlighted code block (with language specified)
                  if (!inline && language) {
                    return (
                      <div className="code-block-wrapper">
                        <SyntaxHighlighter
                          style={oneDark}
                          language={language}
                          PreTag="div"
                          customStyle={{
                            background: 'transparent',
                            padding: '16px',
                            margin: 0,
                            fontSize: '13px',
                            lineHeight: '1.6',
                            fontFamily: "'SF Mono', Monaco, Menlo, 'Courier New', monospace",
                            borderRadius: '8px',
                          }}
                          codeTagProps={{
                            style: {
                              background: 'transparent',
                            }
                          }}
                          {...props}
                        >
                          {codeString}
                        </SyntaxHighlighter>
                        <CopyButton code={codeString} />
                      </div>
                    );
                  }

                  // Plain code block (no language specified)
                  if (!inline) {
                    return (
                      <div className="code-block-wrapper">
                        <pre className="code-block-content">
                          <code {...props}>{highlightCodeElements(codeString)}</code>
                        </pre>
                        <CopyButton code={codeString} />
                      </div>
                    );
                  }

                  // Inline code
                  return (
                    <code className="markdown-code-inline" {...props}>
                      {children}
                    </code>
                  );
                },
              }}
            >
              {message.content}
            </ReactMarkdown>
          </div>
        )}

        {/* Message actions (copy button + timestamp) */}
        <div className="message-actions">
          {message.content && (
            <MessageCopyButton content={message.content} />
          )}
          {message.timestamp && (
            <span className="message-timestamp">
              {formatTimestamp(message.timestamp)}
            </span>
          )}
        </div>
      </div>
    </div>
  );
};

