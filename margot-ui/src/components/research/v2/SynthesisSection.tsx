/**
 * Synthesis Section Component
 * Displays Margot's final synthesis combining all research perspectives
 */

import React from 'react';
import { SynthesisResult } from './types';

interface SynthesisSectionProps {
  synthesis: SynthesisResult | string | null;
}

// Simple markdown renderer
const renderMarkdown = (text: string): React.ReactNode[] => {
  return text.split('\n\n').map((paragraph, i) => {
    // Headers
    if (paragraph.startsWith('# ')) {
      return <h1 key={i}>{paragraph.slice(2)}</h1>;
    }
    if (paragraph.startsWith('## ')) {
      return <h2 key={i}>{paragraph.slice(3)}</h2>;
    }
    if (paragraph.startsWith('### ')) {
      return <h3 key={i}>{paragraph.slice(4)}</h3>;
    }

    // Horizontal rule
    if (paragraph.trim() === '---') {
      return <hr key={i} />;
    }

    // Bullet lists
    if (paragraph.includes('\n- ') || paragraph.startsWith('- ')) {
      const items = paragraph.split('\n').filter(line => line.startsWith('- '));
      return (
        <ul key={i}>
          {items.map((item, j) => (
            <li key={j}>{formatInlineMarkdown(item.slice(2))}</li>
          ))}
        </ul>
      );
    }

    // Numbered lists
    if (/^\d+\. /.test(paragraph)) {
      const items = paragraph.split('\n').filter(line => /^\d+\. /.test(line));
      return (
        <ol key={i}>
          {items.map((item, j) => (
            <li key={j}>{formatInlineMarkdown(item.replace(/^\d+\. /, ''))}</li>
          ))}
        </ol>
      );
    }

    // Regular paragraph
    return <p key={i}>{formatInlineMarkdown(paragraph)}</p>;
  });
};

// Format bold and italic
const formatInlineMarkdown = (text: string): React.ReactNode => {
  // Handle **bold**
  const parts = text.split(/(\*\*[^*]+\*\*)/g);
  return parts.map((part, i) => {
    if (part.startsWith('**') && part.endsWith('**')) {
      return <strong key={i}>{part.slice(2, -2)}</strong>;
    }
    return part;
  });
};

export const SynthesisSection: React.FC<SynthesisSectionProps> = ({ synthesis }) => {
  if (!synthesis) return null;

  const synthesisText = typeof synthesis === 'string'
    ? synthesis
    : synthesis.synthesisText;

  if (!synthesisText) return null;

  return (
    <div className="synthesis-section">
      <div className="synthesis-header">
        <h3>Margot's Synthesis</h3>
        <p className="synthesis-subtitle">
          Combined analysis from all 4 research perspectives
        </p>
      </div>

      <div className="synthesis-content">
        {renderMarkdown(synthesisText)}
      </div>

      {/* Quick stats if available */}
      {typeof synthesis !== 'string' && (
        <div className="synthesis-meta">
          {synthesis.consensusFindings.length > 0 && (
            <span className="meta-badge consensus">
              {synthesis.consensusFindings.length} consensus points
            </span>
          )}
          {synthesis.disagreements.length > 0 && (
            <span className="meta-badge disagreements">
              {synthesis.disagreements.length} disagreements
            </span>
          )}
          {synthesis.crossCuttingInsights.length > 0 && (
            <span className="meta-badge insights">
              {synthesis.crossCuttingInsights.length} insights
            </span>
          )}
        </div>
      )}
    </div>
  );
};
