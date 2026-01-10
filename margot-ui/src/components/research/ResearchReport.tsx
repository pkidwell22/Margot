/**
 * Research Report
 * Displays the final report with citations
 */

import React, { useState } from 'react';
import { Citation } from '../../hooks/useDeepResearch';

interface ResearchReportProps {
  report: string;
  citations: Citation[];
}

export const ResearchReport: React.FC<ResearchReportProps> = ({
  report,
  citations
}) => {
  const [showCitations, setShowCitations] = useState(false);
  const [copied, setCopied] = useState(false);

  const copyReport = async () => {
    try {
      await navigator.clipboard.writeText(report);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch (err) {
      console.error('Failed to copy:', err);
    }
  };

  const downloadReport = () => {
    const blob = new Blob([report], { type: 'text/markdown' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'research-report.md';
    a.click();
    URL.revokeObjectURL(url);
  };

  // Simple markdown to HTML conversion for display
  const renderMarkdown = (text: string) => {
    // This is a basic implementation - in production, use a library like react-markdown
    return text
      .split('\n\n')
      .map((paragraph, i) => {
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
        // Lists
        if (paragraph.includes('\n- ') || paragraph.startsWith('- ')) {
          const items = paragraph.split('\n').filter(line => line.startsWith('- '));
          return (
            <ul key={i}>
              {items.map((item, j) => (
                <li key={j}>{item.slice(2)}</li>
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
                <li key={j}>{item.replace(/^\d+\. /, '')}</li>
              ))}
            </ol>
          );
        }
        // Italic metadata
        if (paragraph.startsWith('*') && paragraph.endsWith('*')) {
          return <p key={i} className="report-metadata"><em>{paragraph.slice(1, -1)}</em></p>;
        }
        // Regular paragraph
        return <p key={i}>{paragraph}</p>;
      });
  };

  return (
    <div className="research-report">
      {/* Actions */}
      <div className="report-actions">
        <button onClick={copyReport} className="report-action-button">
          {copied ? 'Copied!' : 'Copy'}
        </button>
        <button onClick={downloadReport} className="report-action-button">
          Download
        </button>
        <button
          onClick={() => setShowCitations(!showCitations)}
          className="report-action-button"
        >
          {showCitations ? 'Hide' : 'Show'} Citations ({citations.length})
        </button>
      </div>

      {/* Citations Panel */}
      {showCitations && citations.length > 0 && (
        <div className="citations-panel">
          <h4>Citations</h4>
          <div className="citations-list">
            {citations.map((citation) => (
              <div
                key={citation.id}
                className={`citation-item ${citation.verified ? 'verified' : 'unverified'}`}
              >
                <span className="citation-status">
                  {citation.verified ? '✓' : '?'}
                </span>
                <div className="citation-content">
                  <p className="citation-claim">{citation.claim}</p>
                  <span className="citation-source">{citation.source_title}</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Report Content */}
      <div className="report-content">
        {renderMarkdown(report)}
      </div>
    </div>
  );
};
