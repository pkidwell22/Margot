import { useState } from 'react';

interface ReasoningBlockProps {
  text: string;
  index: number;
}

/**
 * Collapsible reasoning block for displaying AI thinking process.
 * Extracts content from <think>...</think> tags if present.
 */
export const ReasoningBlock = ({ text, index }: ReasoningBlockProps) => {
  const [expanded, setExpanded] = useState(false);

  // Extract <think>...</think> content if present
  const thinkMatch = text.match(/<think>([\s\S]*?)<\/think>/);
  const thinkingContent = thinkMatch ? thinkMatch[1].trim() : text;

  // Truncate for preview
  const preview = thinkingContent.slice(0, 100) + (thinkingContent.length > 100 ? '...' : '');

  return (
    <div className="reasoning-block">
      <button
        className="reasoning-toggle"
        onClick={() => setExpanded(!expanded)}
        type="button"
      >
        <span className="reasoning-icon">🧠</span>
        <span className="reasoning-label">
          {expanded ? `Reasoning Step ${index + 1}` : preview}
        </span>
        <span className="reasoning-expand-icon">
          {expanded ? '▼' : '▶'}
        </span>
      </button>

      {expanded && (
        <div className="reasoning-content">
          <pre>{thinkingContent}</pre>
        </div>
      )}
    </div>
  );
};
