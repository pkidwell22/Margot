import { Message } from '../types';
import { SearchResults } from './SearchResults';
import { formatTimestamp } from '../utils/formatTimestamp';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { open } from '@tauri-apps/plugin-shell';
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter';
import { oneDark } from 'react-syntax-highlighter/dist/esm/styles/prism';

interface ChatMessageProps {
  message: Message;
  index: number;
}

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
                  
                  return !inline && language ? (
                    <div className="syntax-highlighter-wrapper">
                      <SyntaxHighlighter
                        style={oneDark}
                        language={language}
                        PreTag="div"
                        customStyle={{
                          background: 'transparent',
                          padding: 0,
                          margin: 0,
                          fontSize: '14px',
                          fontFamily: 'Monaco, Menlo, Courier New, monospace',
                        }}
                        codeTagProps={{
                          style: {
                            background: 'transparent',
                          }
                        }}
                        {...props}
                      >
                        {String(children).replace(/\n$/, '')}
                      </SyntaxHighlighter>
                    </div>
                  ) : inline ? (
                    <code className="markdown-code-inline" {...props}>
                      {children}
                    </code>
                  ) : (
                    <code className="markdown-code-block" {...props}>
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

        {/* Timestamp (shown on hover) */}
        {message.timestamp && (
          <div className="message-timestamp">
            {formatTimestamp(message.timestamp)}
          </div>
        )}
      </div>
    </div>
  );
};

