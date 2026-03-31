/**
 * ToolOutput — Type-aware output renderer for tool results.
 *
 * Renders tool output differently based on output type:
 *   json     → syntax-highlighted, collapsible JSON
 *   text     → monospace plain text
 *   markdown → rendered markdown (reuses ChatMessage renderer)
 *   diff     → green/red highlighted diff view
 *   image    → inline image preview
 *   error    → red-tinted error block
 *
 * Ticket: MARGOT-TRACE-001
 */

import React, { useMemo, useState } from 'react';
import type { OutputType } from '../../types/trace';


interface ToolOutputProps {
  output: any;
  outputType: OutputType;
  maxHeight?: number;
}


export const ToolOutput: React.FC<ToolOutputProps> = ({
  output,
  outputType,
  maxHeight = 300,
}) => {
  switch (outputType) {
    case 'json':
      return <JsonOutput data={output} maxHeight={maxHeight} />;
    case 'markdown':
      return <MarkdownOutput text={String(output)} maxHeight={maxHeight} />;
    case 'diff':
      return <DiffOutput diff={output} maxHeight={maxHeight} />;
    case 'image':
      return <ImageOutput data={output} />;
    case 'error':
      return <ErrorOutput data={output} />;
    case 'text':
    default:
      return <TextOutput text={String(output)} maxHeight={maxHeight} />;
  }
};


/** JSON with syntax highlighting and collapsible deep objects. */
const JsonOutput: React.FC<{ data: any; maxHeight: number }> = ({ data, maxHeight }) => {
  const formatted = useMemo(() => {
    try {
      return JSON.stringify(data, null, 2);
    } catch {
      return String(data);
    }
  }, [data]);

  // Truncate very large outputs
  const [showFull, setShowFull] = useState(false);
  const truncated = formatted.length > 5000 && !showFull;
  const displayText = truncated ? formatted.slice(0, 5000) + '\n...' : formatted;

  return (
    <div data-slot="detail-content" data-scrollable="true" style={{ maxHeight }}>
      <pre data-output-type="json">{displayText}</pre>
      {truncated && (
        <button
          data-slot="show-more"
          onClick={() => setShowFull(true)}
        >
          Show full output ({(formatted.length / 1024).toFixed(1)}KB)
        </button>
      )}
    </div>
  );
};


/** Plain text output. */
const TextOutput: React.FC<{ text: string; maxHeight: number }> = ({ text, maxHeight }) => (
  <div data-slot="detail-content" data-scrollable="true" style={{ maxHeight }}>
    <pre data-output-type="text">{text}</pre>
  </div>
);


/** Markdown output — renders using a simple approach for now.
 *  TODO: Integrate with existing ChatMessage markdown renderer. */
const MarkdownOutput: React.FC<{ text: string; maxHeight: number }> = ({ text, maxHeight }) => (
  <div data-slot="detail-content" data-scrollable="true" data-output-type="markdown" style={{ maxHeight }}>
    {/* For now, render as preformatted text. During integration,
        replace with the ChatMessage markdown renderer component. */}
    <pre>{text}</pre>
  </div>
);


/** Diff output with green/red line highlighting. */
const DiffOutput: React.FC<{ diff: any; maxHeight: number }> = ({ diff, maxHeight }) => {
  const lines = useMemo(() => {
    const text = typeof diff === 'string' ? diff : JSON.stringify(diff, null, 2);
    return text.split('\n');
  }, [diff]);

  return (
    <div data-slot="detail-content" data-scrollable="true" style={{ maxHeight }}>
      <pre data-output-type="diff">
        {lines.map((line, i) => {
          let lineType = 'context';
          if (line.startsWith('+')) lineType = 'addition';
          else if (line.startsWith('-')) lineType = 'deletion';
          else if (line.startsWith('@')) lineType = 'hunk';

          return (
            <span key={i} data-diff-line={lineType}>
              {line}
              {'\n'}
            </span>
          );
        })}
      </pre>
    </div>
  );
};


/** Image output — inline preview. */
const ImageOutput: React.FC<{ data: any }> = ({ data }) => {
  const url = typeof data === 'string'
    ? data
    : data?.image_url || data?.url || data?.thumbnail_url || '';

  if (!url) {
    return <TextOutput text="Image generated (URL not available)" maxHeight={100} />;
  }

  return (
    <div data-slot="detail-content" data-output-type="image">
      <img
        src={url}
        alt="Tool output"
        style={{ maxWidth: '100%', maxHeight: 300, borderRadius: 6 }}
        loading="lazy"
      />
    </div>
  );
};


/** Error output with red tint. */
const ErrorOutput: React.FC<{ data: any }> = ({ data }) => {
  const message = typeof data === 'string'
    ? data
    : data?.error || data?.message || JSON.stringify(data);

  return (
    <div data-slot="detail-content" data-error="true">
      <pre data-output-type="error">{message}</pre>
    </div>
  );
};


export default ToolOutput;
