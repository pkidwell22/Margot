/**
 * markdownConfig.tsx
 *
 * Shared ReactMarkdown configuration extracted from ChatMessage.tsx.
 * Used by both ChatMessage (for user/assistant messages) and
 * AssistantTurnView (for text parts in the interleaved timeline).
 *
 * NARROWLY SCOPED: Only the components mapping, plugins, and their
 * required helper functions. No rendering logic changes.
 *
 * Ticket: ICF-003
 */

import React, { useState, memo } from 'react';
import remarkGfm from 'remark-gfm';
import rehypeRaw from 'rehype-raw';
import { open } from '@tauri-apps/plugin-shell';
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter';
import { oneDark } from 'react-syntax-highlighter/dist/esm/styles/prism';
import { MermaidChart } from '../components/MermaidChart';
import { VegaChart } from '../components/VegaChart';
import { logger } from './logger';

// ---------------------------------------------------------------------------
// Plugin arrays
// ---------------------------------------------------------------------------

export const remarkPlugins = [remarkGfm];
export const rehypePlugins = [rehypeRaw];

// ---------------------------------------------------------------------------
// Helper functions (moved from ChatMessage.tsx)
// ---------------------------------------------------------------------------

// Global cache for loaded/failed images to persist across React re-renders
const imageLoadCache = new Map<string, 'loaded' | 'error'>();

// Memoized image component with global cache to prevent flickering
export const ResearchImage = memo(({ src, alt, onDoubleClick }: { src?: string; alt?: string; onDoubleClick?: (src: string) => void }) => {
  const cachedStatus = src ? imageLoadCache.get(src) : null;
  const [loaded, setLoaded] = useState(cachedStatus === 'loaded');
  const [error, setError] = useState(cachedStatus === 'error');

  const handleLoad = React.useCallback(() => {
    setLoaded(true);
    if (src) imageLoadCache.set(src, 'loaded');
  }, [src]);

  const handleError = React.useCallback(() => {
    setError(true);
    if (src) imageLoadCache.set(src, 'error');
  }, [src]);

  const handleDoubleClick = React.useCallback(() => {
    if (src && onDoubleClick) onDoubleClick(src);
  }, [src, onDoubleClick]);

  if (error || !src) return null;

  return (
    <span className={`research-essay-image-container ${loaded ? 'loaded' : ''}`}>
      <span
        className="research-essay-image-placeholder"
        style={{ opacity: loaded ? 0 : 1, pointerEvents: 'none' }}
      >
        Loading image...
      </span>
      <img
        src={src}
        alt={alt || 'Research image'}
        className={`research-essay-image ${loaded ? 'loaded' : 'loading'}`}
        loading="eager"
        onLoad={handleLoad}
        onError={handleError}
        onDoubleClick={handleDoubleClick}
        style={{ cursor: loaded ? 'zoom-in' : 'default' }}
      />
    </span>
  );
}, (prevProps, nextProps) => prevProps.src === nextProps.src && prevProps.onDoubleClick === nextProps.onDoubleClick);

// Highlight file names and commands in plain code blocks
export const highlightCodeElements = (text: string): (string | React.ReactElement)[] => {
  const patterns = [
    { regex: /(\S+\.(?:json|js|ts|tsx|jsx|css|scss|html|xml|yaml|yml|md|py|rb|go|rs|java|c|cpp|h|hpp|sh|bash|zsh|env|config|conf|txt|log|sql|graphql|vue|svelte|astro|php|swift|kt|scala|ex|exs|erl|hrl|hs|ml|clj|cljs|elm|dart|r|jl|lua|pl|pm|vim|toml|ini|cfg|lock|gitignore|dockerignore|dockerfile|makefile|cmake|gradle|maven|pom|gemfile|rakefile|podfile|cartfile|package|composer|requirements|setup|manifest|procfile|readme|license|changelog|contributing|authors|maintainers|codeowners|editorconfig|prettierrc|eslintrc|babelrc|tsconfig|jsconfig|webpack|rollup|vite|next|nuxt|gatsby|angular|svelte|tailwind|postcss|stylelint|jest|mocha|karma|cypress|playwright|vitest))/gi, className: 'code-filename' },
    { regex: /\b(pip)\b/g, className: 'code-command' },
  ];

  const matches: { index: number; length: number; text: string; className: string }[] = [];

  for (const { regex, className } of patterns) {
    let match;
    regex.lastIndex = 0;
    while ((match = regex.exec(text)) !== null) {
      matches.push({ index: match.index, length: match[1].length, text: match[1], className });
    }
  }

  matches.sort((a, b) => a.index - b.index);

  const filteredMatches = matches.filter((match, i) => {
    if (i === 0) return true;
    const prev = matches[i - 1];
    return match.index >= prev.index + prev.length;
  });

  const parts: (string | React.ReactElement)[] = [];
  let lastIndex = 0;

  for (const match of filteredMatches) {
    if (match.index > lastIndex) parts.push(text.slice(lastIndex, match.index));
    parts.push(<span key={match.index} className={match.className}>{match.text}</span>);
    lastIndex = match.index + match.length;
  }

  if (lastIndex < text.length) parts.push(text.slice(lastIndex));
  return parts.length > 0 ? parts : [text];
};

// Remove all emojis from text
export const stripEmojis = (text: string): string => {
  return text.replace(/[\u{1F600}-\u{1F64F}]|[\u{1F300}-\u{1F5FF}]|[\u{1F680}-\u{1F6FF}]|[\u{1F1E0}-\u{1F1FF}]|[\u{2600}-\u{26FF}]|[\u{2700}-\u{27BF}]|[\u{1F900}-\u{1F9FF}]|[\u{1FA00}-\u{1FA6F}]|[\u{1FA70}-\u{1FAFF}]|[\u{231A}-\u{231B}]|[\u{23E9}-\u{23F3}]|[\u{23F8}-\u{23FA}]|[\u{25AA}-\u{25AB}]|[\u{25B6}]|[\u{25C0}]|[\u{25FB}-\u{25FE}]|[\u{2614}-\u{2615}]|[\u{2648}-\u{2653}]|[\u{267F}]|[\u{2693}]|[\u{26A1}]|[\u{26AA}-\u{26AB}]|[\u{26BD}-\u{26BE}]|[\u{26C4}-\u{26C5}]|[\u{26CE}]|[\u{26D4}]|[\u{26EA}]|[\u{26F2}-\u{26F3}]|[\u{26F5}]|[\u{26FA}]|[\u{26FD}]|[\u{2702}]|[\u{2705}]|[\u{2708}-\u{270D}]|[\u{270F}]|[\u{2712}]|[\u{2714}]|[\u{2716}]|[\u{271D}]|[\u{2721}]|[\u{2728}]|[\u{2733}-\u{2734}]|[\u{2744}]|[\u{2747}]|[\u{274C}]|[\u{274E}]|[\u{2753}-\u{2755}]|[\u{2757}]|[\u{2763}-\u{2764}]|[\u{2795}-\u{2797}]|[\u{27A1}]|[\u{27B0}]|[\u{27BF}]|[\u{2934}-\u{2935}]|[\u{2B05}-\u{2B07}]|[\u{2B1B}-\u{2B1C}]|[\u{2B50}]|[\u{2B55}]|[\u{3030}]|[\u{303D}]|[\u{3297}]|[\u{3299}]|[\u{FE0F}]|[\u{200D}]/gu, '');
};

// Process content to transform priority labels into styled HTML
export const processContent = (content: string): string => {
  let processed = stripEmojis(content);
  processed = processed.replace(
    /HIGH PRIORITY\s*(\([^)]+\))?/gi,
    (_, meta) => `<span class="priority-high">HIGH PRIORITY</span>${meta ? ` <span class="priority-meta">${meta}</span>` : ''}`
  );
  processed = processed.replace(
    /MEDIUM PRIORITY\s*(\([^)]+\))?/gi,
    (_, meta) => `<span class="priority-medium">MEDIUM PRIORITY</span>${meta ? ` <span class="priority-meta">${meta}</span>` : ''}`
  );
  processed = processed.replace(
    /LOW PRIORITY\s*(\([^)]+\))?/gi,
    (_, meta) => `<span class="priority-low">LOW PRIORITY</span>${meta ? ` <span class="priority-meta">${meta}</span>` : ''}`
  );
  return processed;
};

// Copy button for code blocks
export const CodeBlockCopyButton = ({ code }: { code: string }) => {
  const [copied, setCopied] = useState(false);

  const handleCopy = async (e: React.MouseEvent) => {
    e.stopPropagation();
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch (err) {
      logger.error('Failed to copy code:', err);
    }
  };

  return (
    <div className="code-block-actions">
      <button
        className={`code-block-copy-button ${copied ? 'copied' : ''}`}
        onClick={handleCopy}
        title={copied ? 'Copied!' : 'Copy code'}
      >
        {copied ? (
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <polyline points="20 6 9 17 4 12" />
          </svg>
        ) : (
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <rect x="9" y="9" width="13" height="13" rx="2" ry="2" />
            <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1" />
          </svg>
        )}
      </button>
    </div>
  );
};

// ---------------------------------------------------------------------------
// Factory: create ReactMarkdown components config
// ---------------------------------------------------------------------------

export interface MarkdownComponentsOptions {
  /** Callback for image double-click (lightbox). If omitted, no double-click behavior. */
  onImageDoubleClick?: (src: string) => void;
}

/**
 * Creates the ReactMarkdown `components` prop object.
 * Shared between ChatMessage and AssistantTurnView.
 */
export function createMarkdownComponents(opts: MarkdownComponentsOptions = {}) {
  return {
    h1: ({node: _node, ...props}: any) => <h1 className="markdown-h1" {...props} />,
    h2: ({node: _node, ...props}: any) => <h2 className="markdown-h2" {...props} />,
    h3: ({node: _node, ...props}: any) => <h3 className="markdown-h3" {...props} />,
    h4: ({node: _node, ...props}: any) => <h4 className="markdown-h4" {...props} />,
    p: ({node: _node, ...props}: any) => <p className="markdown-p" {...props} />,
    strong: ({node: _node, ...props}: any) => <strong className="markdown-bold" {...props} />,
    em: ({node: _node, ...props}: any) => <em className="markdown-italic" {...props} />,
    ul: ({node: _node, ...props}: any) => <ul className="markdown-ul" {...props} />,
    ol: ({node: _node, ...props}: any) => <ol className="markdown-ol" {...props} />,
    li: ({node: _node, ...props}: any) => <li className="markdown-li" {...props} />,
    blockquote: ({node: _node, ...props}: any) => <blockquote className="markdown-blockquote" {...props} />,
    hr: ({node: _node, ...props}: any) => <hr className="markdown-hr" {...props} />,
    table: ({node: _node, ...props}: any) => <div className="markdown-table-wrapper"><table className="markdown-table" {...props} /></div>,
    thead: ({node: _node, ...props}: any) => <thead className="markdown-thead" {...props} />,
    tbody: ({node: _node, ...props}: any) => <tbody className="markdown-tbody" {...props} />,
    tr: ({node: _node, ...props}: any) => <tr className="markdown-tr" {...props} />,
    th: ({node: _node, ...props}: any) => <th className="markdown-th" {...props} />,
    td: ({node: _node, ...props}: any) => <td className="markdown-td" {...props} />,
    img: ({src, alt}: any) => (
      <ResearchImage key={src} src={src} alt={alt} onDoubleClick={opts.onImageDoubleClick} />
    ),
    a: ({node: _node, ...props}: any) => {
      const handleLinkClick = async (e: React.MouseEvent<HTMLAnchorElement>) => {
        e.preventDefault();
        if (props.href) {
          try {
            await open(props.href);
          } catch (error) {
            logger.error('Failed to open URL:', error);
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
    code: ({node: _node, inline, className, children, ...props}: any) => {
      const match = /language-(\w+)/.exec(className || '');
      const language = match ? match[1] : '';
      const codeString = String(children).replace(/\n$/, '');
      const isInlineCode = !language && !codeString.includes('\n') && inline !== false;

      if (isInlineCode) {
        return (
          <span style={{
            fontFamily: "'SF Mono', Monaco, Menlo, 'Courier New', monospace",
            fontSize: '0.9em',
            color: 'rgba(255, 255, 255, 0.9)',
            background: 'transparent',
            padding: '0 2px',
          }}>
            {children}
          </span>
        );
      }

      const isMermaid = language === 'mermaid' || (
        !language && /^(graph\s+(TD|LR|TB|BT|RL)|flowchart\s+(TD|LR|TB|BT|RL)|sequenceDiagram|classDiagram|stateDiagram|erDiagram|journey|gantt|pie|gitgraph|mindmap|timeline)/m.test(codeString.trim())
      );
      if (isMermaid) return <MermaidChart chart={codeString} />;

      if (language === 'vega-lite' || language === 'vega' || language === 'json-chart') {
        return <VegaChart spec={codeString} />;
      }

      const isTreeStructure = !language && /[├└]──/.test(codeString);
      if (isTreeStructure) {
        const treeItems = codeString.split('\n')
          .filter((line: string) => /[├└]──/.test(line))
          .map((line: string, idx: number) => {
            const cleaned = line.replace(/^[│\s]*├──\s*/, '').replace(/^[│\s]*└──\s*/, '');
            const m = cleaned.match(/^([^\s#]+(?:\/)?)\s*#?\s*(.*)$/);
            const name = m ? m[1].trim() : cleaned.trim();
            const desc = m ? m[2].trim() : '';
            return (
              <div key={idx} className="tree-item">
                <span className="tree-name">{name}</span>
                {desc && <span className="tree-desc">{desc}</span>}
              </div>
            );
          });
        return <div className="tree-list">{treeItems}</div>;
      }

      const hasPriorityLabels = !language && /(?:HIGH|MEDIUM|LOW)\s*PRIORITY/i.test(codeString);
      if (hasPriorityLabels) {
        return (
          <div className="structured-content" dangerouslySetInnerHTML={{ __html: processContent(codeString) }} />
        );
      }

      if (language) {
        const isShell = ['bash', 'shell', 'sh', 'zsh'].includes(language);
        if (isShell) {
          const lines = codeString.split('\n');
          const sections: { header?: string; lines: string[] }[] = [];
          for (const line of lines) {
            const commentMatch = line.match(/^#\s+(.+)/);
            if (commentMatch) {
              sections.push({ header: commentMatch[1], lines: [] });
            } else {
              if (sections.length === 0) sections.push({ lines: [] });
              sections[sections.length - 1].lines.push(line);
            }
          }
          return (
            <div className="code-block-wrapper">
              <div style={{ padding: '16px' }}>
                {sections.map((section, i) => (
                  <React.Fragment key={i}>
                    {section.header && <div className="code-section-header">{section.header}</div>}
                    {section.lines.some(l => l.trim()) && (
                      <SyntaxHighlighter
                        style={oneDark} language={language} PreTag="div"
                        customStyle={{ background: 'transparent', padding: 0, margin: 0, fontSize: '13px', lineHeight: '1.6', fontFamily: "'SF Mono', Monaco, Menlo, 'Courier New', monospace" }}
                        codeTagProps={{ style: { background: 'transparent' } }}
                      >
                        {section.lines.join('\n').trim()}
                      </SyntaxHighlighter>
                    )}
                  </React.Fragment>
                ))}
              </div>
              <CodeBlockCopyButton code={codeString} />
            </div>
          );
        }

        return (
          <div className="code-block-wrapper">
            <SyntaxHighlighter
              style={oneDark} language={language} PreTag="div"
              customStyle={{ background: 'transparent', padding: '16px', margin: 0, fontSize: '13px', lineHeight: '1.6', fontFamily: "'SF Mono', Monaco, Menlo, 'Courier New', monospace", borderRadius: '8px' }}
              codeTagProps={{ style: { background: 'transparent' } }}
              {...props}
            >
              {codeString}
            </SyntaxHighlighter>
            <CodeBlockCopyButton code={codeString} />
          </div>
        );
      }

      return (
        <div className="code-block-wrapper">
          <pre className="code-block-content">
            <code {...props}>{highlightCodeElements(codeString)}</code>
          </pre>
          <CodeBlockCopyButton code={codeString} />
        </div>
      );
    },
  };
}
