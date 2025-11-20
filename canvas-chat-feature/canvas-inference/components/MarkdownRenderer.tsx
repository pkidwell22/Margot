import React, { useMemo } from 'react';

// Regex patterns
const CODE_BLOCK_REGEX = /```(\w+)?\s*([\s\S]*?)```/g;
const INLINE_CODE_REGEX = /`([^`]+)`/g;
const BOLD_REGEX = /\*\*([^*]+)\*\*/g;
const URL_REGEX = /(https?:\/\/[^\s]+)/g;

interface MarkdownRendererProps {
  content: string;
}

const MarkdownRenderer: React.FC<MarkdownRendererProps> = ({ content }) => {
  const parsedContent = useMemo(() => {
    const parts = [];
    let lastIndex = 0;
    let match;

    // 1. Extract Code Blocks
    while ((match = CODE_BLOCK_REGEX.exec(content)) !== null) {
      if (match.index > lastIndex) {
        parts.push({ type: 'text', content: content.slice(lastIndex, match.index) });
      }
      parts.push({ type: 'code-block', lang: match[1], content: match[2] });
      lastIndex = match.index + match[0].length;
    }
    if (lastIndex < content.length) {
      parts.push({ type: 'text', content: content.slice(lastIndex) });
    }
    return parts;
  }, [content]);

  return (
    <div className="markdown-content space-y-2">
      {parsedContent.map((part, idx) => {
        if (part.type === 'code-block') {
          return (
            <div key={idx} className="my-3 rounded-lg overflow-hidden border border-zinc-800 bg-[#0d0d0d]">
              {part.lang && (
                <div className="bg-zinc-800/50 px-3 py-1 text-[10px] font-mono text-zinc-400 border-b border-zinc-800 uppercase tracking-wider select-none">
                  {part.lang}
                </div>
              )}
              <div className="p-3 overflow-x-auto custom-scrollbar">
                <pre className="font-mono text-xs text-zinc-300 leading-relaxed">
                  <code>{part.content.trim()}</code>
                </pre>
              </div>
            </div>
          );
        }
        return <TextBlock key={idx} text={part.content} />;
      })}
    </div>
  );
};

const TextBlock: React.FC<{ text: string }> = ({ text }) => {
  // Split by newlines to handle paragraphs, lists, headers
  const lines = text.split('\n');
  const renderedLines: React.ReactNode[] = [];
  
  let inList = false;

  lines.forEach((line, i) => {
    const trimmed = line.trim();
    if (!trimmed) {
      if (inList) inList = false;
      renderedLines.push(<div key={i} className="h-2" />); // Paragraph break
      return;
    }

    // Headers
    if (trimmed.startsWith('### ')) {
      inList = false;
      renderedLines.push(<h3 key={i} className="text-sm font-bold text-margot-accent mt-3 mb-1">{parseInline(trimmed.slice(4))}</h3>);
    } else if (trimmed.startsWith('## ')) {
      inList = false;
      renderedLines.push(<h2 key={i} className="text-base font-bold text-white mt-4 mb-2">{parseInline(trimmed.slice(3))}</h2>);
    } else if (trimmed.startsWith('# ')) {
      inList = false;
      renderedLines.push(<h1 key={i} className="text-lg font-bold text-white mt-4 mb-2 border-b border-zinc-800 pb-1">{parseInline(trimmed.slice(2))}</h1>);
    } 
    // Lists
    else if (trimmed.startsWith('- ') || trimmed.startsWith('* ')) {
      inList = true;
      renderedLines.push(
        <div key={i} className="flex gap-2 ml-1">
          <span className="text-margot-accent/70 mt-1.5 w-1 h-1 rounded-full bg-current shrink-0 block"></span>
          <span className="leading-relaxed">{parseInline(trimmed.slice(2))}</span>
        </div>
      );
    } else if (/^\d+\.\s/.test(trimmed)) {
      inList = true;
      const dotIndex = trimmed.indexOf('.');
      const num = trimmed.slice(0, dotIndex + 1);
      const rest = trimmed.slice(dotIndex + 1);
      renderedLines.push(
        <div key={i} className="flex gap-2 ml-1">
           <span className="text-margot-accent font-mono text-[10px] mt-0.5 shrink-0">{num}</span>
           <span className="leading-relaxed">{parseInline(rest)}</span>
        </div>
      );
    }
    // Regular Text
    else {
      inList = false;
      renderedLines.push(<p key={i} className="leading-relaxed mb-1">{parseInline(line)}</p>);
    }
  });

  return <div className="text-sm">{renderedLines}</div>;
};

// Helper to parse bold, inline code, links
const parseInline = (text: string): React.ReactNode[] => {
  const parts: React.ReactNode[] = [];
  let remaining = text;
  let key = 0;

  while (remaining) {
    // Find nearest match
    const codeMatch = remaining.match(INLINE_CODE_REGEX);
    const boldMatch = remaining.match(BOLD_REGEX);
    const urlMatch = remaining.match(URL_REGEX);

    const codeIdx = codeMatch?.index ?? Infinity;
    const boldIdx = boldMatch?.index ?? Infinity;
    const urlIdx = urlMatch?.index ?? Infinity;

    const firstIdx = Math.min(codeIdx, boldIdx, urlIdx);

    if (firstIdx === Infinity) {
      parts.push(remaining);
      break;
    }

    // Push text before match
    if (firstIdx > 0) {
      parts.push(remaining.slice(0, firstIdx));
    }

    // Handle Match
    if (firstIdx === codeIdx && codeMatch) {
      parts.push(
        <code key={key++} className="bg-white/10 text-margot-accent px-1 py-0.5 rounded text-[11px] font-mono mx-0.5">
          {codeMatch[1]}
        </code>
      );
      remaining = remaining.slice(firstIdx + codeMatch[0].length);
    } else if (firstIdx === boldIdx && boldMatch) {
      parts.push(
        <strong key={key++} className="font-bold text-white">
          {boldMatch[1]}
        </strong>
      );
      remaining = remaining.slice(firstIdx + boldMatch[0].length);
    } else if (firstIdx === urlIdx && urlMatch) {
      parts.push(
         <a key={key++} href={urlMatch[1]} target="_blank" rel="noopener noreferrer" className="text-margot-accent hover:underline decoration-margot-accent/50 underline-offset-2">
           {urlMatch[1]}
         </a>
      );
      remaining = remaining.slice(firstIdx + urlMatch[0].length);
    }
  }

  return parts;
};

export default MarkdownRenderer;
