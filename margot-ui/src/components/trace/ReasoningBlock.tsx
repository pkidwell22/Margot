/**
 * ReasoningBlock — Displays the model's thinking/planning text.
 *
 * Collapsed by default, showing only the first line as a preview.
 * Click to expand. Italic + muted color to distinguish from response text.
 * OpenCode pattern: extract bold text from first line as a "title".
 *
 * Ticket: MARGOT-TRACE-001
 */

import React, { useEffect, useMemo, useState } from 'react';
import { useCollapsibleMotion } from './motion';


interface ReasoningBlockProps {
  text: string;
  defaultExpanded?: boolean;
  itemId?: string;
  isExpanded?: boolean;
  onExpandedChange?: (itemId: string, expanded: boolean) => void;
  source?: 'provider' | 'synthetic';
  running?: boolean;
}


export const ReasoningBlock: React.FC<ReasoningBlockProps> = ({
  text,
  defaultExpanded = false,
  itemId,
  isExpanded,
  onExpandedChange,
  source,
  running = false,
}) => {
  const [expanded, setExpanded] = useState(isExpanded ?? defaultExpanded);
  const toggle = () => setExpanded(prev => {
    const next = !prev;
    if (itemId) {
      onExpandedChange?.(itemId, next);
    }
    return next;
  });

  useEffect(() => {
    if (isExpanded != null) {
      setExpanded(isExpanded);
    }
  }, [isExpanded]);

  const { title, entries } = useMemo(() => {
    const normalized = text
      .replace(/\*\*(.+?)\*\*/g, '$1')
      .split('\n')
      .map(line => line.trim())
      .filter(Boolean);

    const cleaned = normalized.map((line) => line.replace(/^[A-Za-z ]+:\s*/, '').trim());
    const unique = cleaned.filter((line, index) => line && cleaned.indexOf(line) === index);
    const previewTitle = unique[unique.length - 1] || text.slice(0, 80);

    return { title: previewTitle, entries: unique };
  }, [text]);

  const canExpand = entries.length > 0;
  const motion = useCollapsibleMotion(expanded && canExpand, [entries.length, text]);

  return (
    <div
      data-component="reasoning"
      data-source={source || 'synthetic'}
      data-running={running}
      data-expanded={expanded}
      aria-expanded={expanded}
      onClick={() => {
        if (canExpand) toggle();
      }}
      role="button"
      tabIndex={0}
      onKeyDown={(e) => {
        if ((e.key === 'Enter' || e.key === ' ') && canExpand) toggle();
      }}
      title={canExpand ? (expanded ? 'Click to collapse' : 'Click to expand reasoning') : undefined}
    >
      <div data-slot="reasoning-preview">
        <span data-slot="reasoning-label" data-source={source || 'synthetic'}>
          {source === 'provider' ? 'Reasoning' : 'Coordinator Trace'}
        </span>
        <span data-slot="reasoning-title">{title}</span>
        <span data-slot="reasoning-chevron" data-visible={canExpand} aria-hidden="true">
          <svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
            <path d="M4 5.5 7 8.5l3-3" />
          </svg>
        </span>
      </div>

      <div
          ref={motion.shellRef}
          data-slot="reasoning-shell"
          data-expanded={expanded && canExpand}
          style={motion.shellStyle}
        >
        <div
          ref={motion.bodyRef}
          data-slot="reasoning-body"
          data-expanded={expanded && canExpand}
          style={motion.bodyStyle}
        >
          <div data-slot="reasoning-full">
            {entries.map((entry, index) => (
              <div key={`${entry}-${index}`} data-slot="reasoning-row">
                <div data-slot="reasoning-row-value">{entry}</div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};


export default ReasoningBlock;
