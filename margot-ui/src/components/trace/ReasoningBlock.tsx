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
  titleOverride?: string;
  defaultExpanded?: boolean;
  itemId?: string;
  isExpanded?: boolean;
  onExpandedChange?: (itemId: string, expanded: boolean) => void;
  source?: 'provider' | 'synthetic';
  running?: boolean;
}


export const ReasoningBlock: React.FC<ReasoningBlockProps> = ({
  text,
  titleOverride,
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

  const { title, sections } = useMemo(() => {
    return formatReasoningContent(text, titleOverride);
  }, [text, titleOverride]);
  const showLabel = !title.startsWith('Thinking ');

  const canExpand = sections.length > 0;
  const motion = useCollapsibleMotion(expanded && canExpand, [sections.length, text]);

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
        <span data-slot="reasoning-label" data-source={source || 'synthetic'} data-visible={showLabel}>
          {showLabel ? 'Reasoning' : ''}
        </span>
        <span data-slot="reasoning-title" data-has-label={showLabel}>{title}</span>
        <span data-slot="reasoning-meta" data-empty="true" aria-hidden="true" />
        <span data-slot="reasoning-duration" data-empty="true" aria-hidden="true" />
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
            {sections.map((section, index) => {
              if (section.type === 'heading') {
                return <div key={`h-${index}`} data-slot="reasoning-heading">{section.text}</div>;
              }
              if (section.type === 'list') {
                return (
                  <ul key={`l-${index}`} data-slot="reasoning-list">
                    {section.items.map((item, itemIndex) => (
                      <li key={`li-${index}-${itemIndex}`} data-slot="reasoning-list-item">{item}</li>
                    ))}
                  </ul>
                );
              }
              return <div key={`p-${index}`} data-slot="reasoning-line">{section.text}</div>;
            })}
          </div>
        </div>
      </div>
    </div>
  );
};


type ReasoningSection =
  | { type: 'heading'; text: string }
  | { type: 'line'; text: string }
  | { type: 'list'; items: string[] };

function formatReasoningContent(text: string, titleOverride?: string): { title: string; sections: ReasoningSection[] } {
  const cleaned = cleanReasoningText(text);
  const fallbackTitle = cleaned.split('\n').map(line => line.trim()).find(Boolean) || cleaned;
  const sections = buildReasoningSections(cleaned);

  return {
    title: titleOverride ? `Thinking "${titleOverride}"` : `Thinking ${normalizeTitle(fallbackTitle)}`,
    sections,
  };
}

function cleanReasoningText(text: string): string {
  return text
    .replace(/\*\*(.+?)\*\*/g, '$1')
    .replace(/\s*(#{2,6})\s*/g, '\n$1 ')
    .replace(/^([A-Za-z][A-Za-z ]+):\s*(?=[A-Z"'])/gm, '$1\n')
    .replace(/\s+-\s+/g, '\n- ')
    .replace(/[ \t]+\n/g, '\n')
    .replace(/\n{3,}/g, '\n\n')
    .split('\n')
    .map(line => line.trimRight())
    .filter((line, index, arr) => {
      if (!line.trim()) return false;
      if (/^[.\-–—,;:]+$/.test(line)) return false;
      if (/^[a-z]$/.test(line)) return false;
      return arr.indexOf(line) === index;
    })
    .join('\n');
}

function buildReasoningSections(text: string): ReasoningSection[] {
  const lines = text
    .split('\n')
    .map(line => line.trim())
    .filter(Boolean);

  const sections: ReasoningSection[] = [];
  let currentList: string[] = [];

  const flushList = () => {
    if (currentList.length > 0) {
      sections.push({ type: 'list', items: currentList });
      currentList = [];
    }
  };

  for (const line of lines) {
    if (line.startsWith('## ')) {
      flushList();
      sections.push({ type: 'heading', text: line.replace(/^##\s+/, '') });
      continue;
    }

    const bullet = line.match(/^[-*]\s+(.+)/);
    if (bullet) {
      currentList.push(bullet[1].trim());
      continue;
    }

    flushList();
    const paragraphs = splitReasoningParagraphs(line);
    for (const paragraph of paragraphs) {
      sections.push({ type: 'line', text: paragraph });
    }
  }

  flushList();
  return sections;
}

function splitReasoningParagraphs(text: string): string[] {
  const normalized = text.trim();
  if (!normalized) return [];
  if (normalized.includes('## ') || /^[-*]\s+/.test(normalized)) return [normalized];

  const paragraphs = normalized
    .split(/(?<=[.!?])\s+(?=(?:[A-Z"'`]|First\b|Next\b|Then\b|Finally\b|Meanwhile\b|However\b|Instead\b|So\b))/)
    .map(paragraph => paragraph.trim())
    .filter(Boolean);

  return paragraphs.length > 0 ? paragraphs : [normalized];
}

function normalizeSentence(text: string): string {
  return text
    .replace(/^['"`]+|['"`]+$/g, '')
    .replace(/\s+/g, ' ')
    .replace(/\s+([.,!?;:])/g, '$1')
    .trim();
}

function normalizeTitle(text: string): string {
  const sentence = normalizeSentence(text)
    .replace(/^first,?\s+/i, '')
    .replace(/^now,?\s+/i, '')
    .replace(/^so,?\s+/i, '');

  return sentence.length > 120 ? `${sentence.slice(0, 117).trim()}...` : sentence;
}


export default ReasoningBlock;
