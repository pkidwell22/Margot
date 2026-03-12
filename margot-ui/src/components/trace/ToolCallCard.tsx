/**
 * ToolCallCard — Collapsible card for a single tool invocation.
 *
 * This is the core component of the trace UI (OpenCode's BasicTool equivalent).
 *
 * Trigger row (always visible):
 *   [CategoryIcon] [Called `Tool`] [Subtitle] [Args...] [Duration] [StatusBadge]
 *
 * Expanded content (on click):
 *   Input section  — full input params as syntax-highlighted JSON
 *   Output section — type-aware rendering (JSON, text, markdown, diff, image, error)
 *   Footer         — duration, token usage
 *
 * Ticket: MARGOT-TRACE-001
 */

import React, { useState, useCallback, useEffect } from 'react';
import type { ToolTrace } from '../../types/trace';
import { ToolIcon } from './ToolIcon';
import { ToolOutput } from './ToolOutput';
import { StatusIndicator } from './StatusIndicator';
import { useCollapsibleMotion, useDeferredContent, useHeldValue } from './motion';


interface ToolCallCardProps {
  tool: ToolTrace;
  defaultExpanded?: boolean;
  itemId?: string;
  isExpanded?: boolean;
  onExpandedChange?: (itemId: string, expanded: boolean) => void;
}


export const ToolCallCard: React.FC<ToolCallCardProps> = ({
  tool,
  defaultExpanded = false,
  itemId,
  isExpanded,
  onExpandedChange,
}) => {
  const [expanded, setExpanded] = useState(isExpanded ?? defaultExpanded);
  const [manualOverride, setManualOverride] = useState(false);

  useEffect(() => {
    if (isExpanded != null) {
      setExpanded(isExpanded);
      return;
    }
    if (!manualOverride) {
      setExpanded(defaultExpanded || tool.status === 'error');
    }
  }, [defaultExpanded, isExpanded, manualOverride, tool.status]);

  const toggle = useCallback(() => {
    setManualOverride(true);
    setExpanded(prev => {
      const next = !prev;
      if (itemId) {
        onExpandedChange?.(itemId, next);
      }
      return next;
    });
  }, [itemId, onExpandedChange]);

  const durationStr = tool.durationMs != null ? formatDuration(tool.durationMs) : null;
  const detailRows = formatInputRows(tool.inputFull);
  const trigger = formatTrigger(tool);
  const running = useHeldValue(tool.status === 'running' || tool.status === 'pending');
  const motion = useCollapsibleMotion(expanded, [tool.status, tool.outputFull, tool.error, detailRows.length]);
  const detailReady = useDeferredContent(expanded);

  return (
    <div
      data-component="tool-card"
      data-status={tool.status}
      data-running={running}
      data-category={tool.category}
      data-expanded={expanded}
    >
      {/* Trigger row — always visible */}
      <div
        data-slot="trigger"
        onClick={toggle}
        role="button"
        tabIndex={0}
        aria-expanded={expanded}
        data-expanded={expanded}
        onKeyDown={(e) => {
          if (e.key === 'Enter' || e.key === ' ') toggle();
        }}
      >
        <span data-slot="trigger-icon">
          <ToolIcon category={tool.category} />
        </span>

        <span data-slot="trigger-name">
          {trigger.title}
        </span>

        {trigger.subtitle && (
          <span data-slot="trigger-summary" title={trigger.subtitle}>
            {trigger.subtitle}
          </span>
        )}

        {trigger.args.map((arg) => (
          <span key={arg} data-slot="trigger-tool">
            {arg}
          </span>
        ))}

        {!trigger.subtitle && trigger.args.length === 0 && (
          <span data-slot="trigger-summary" title={tool.displayName}>
            {tool.displayName}
          </span>
        )}

        {trigger.context && (
          <span data-slot="trigger-context" title={trigger.context}>
            {trigger.context}
          </span>
        )}

        {durationStr && (
          <span data-slot="trigger-duration">
            {durationStr}
          </span>
        )}

        <StatusIndicator status={tool.status} />

        <span data-slot="trigger-chevron" aria-hidden="true">
          <svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
            <path d="M4 5.5 7 8.5l3-3" />
          </svg>
        </span>
      </div>

      <div
        ref={motion.shellRef}
        data-slot="detail-shell"
        data-expanded={expanded}
        style={motion.shellStyle}
      >
        <div
          ref={motion.bodyRef}
          data-slot="detail-body"
          data-expanded={expanded}
          style={motion.bodyStyle}
        >
          <div data-slot="detail">
            {detailReady && (
              <>
                <div data-slot="detail-section">
                  <div data-slot="detail-label">Input</div>
                  {detailRows.length > 0 ? (
                    <div data-slot="detail-content">
                      <div data-slot="kv-list">
                        {detailRows.map(({ key, value }) => (
                          <div key={key} data-slot="kv-row">
                            <div data-slot="kv-key">{formatKeyLabel(key)}</div>
                            <div data-slot="kv-value">{value}</div>
                          </div>
                        ))}
                      </div>
                    </div>
                  ) : (
                    <div data-slot="detail-content" data-scrollable="true">
                      <pre>{JSON.stringify(tool.inputFull, null, 2)}</pre>
                    </div>
                  )}
                </div>

                {tool.outputFull != null && (
                  <div data-slot="detail-section">
                    <div data-slot="detail-label">Output</div>
                    <ToolOutput
                      output={tool.outputFull}
                      outputType={tool.outputType || 'text'}
                      maxHeight={300}
                    />
                  </div>
                )}

                {tool.error && (
                  <div data-slot="detail-section">
                    <div data-slot="detail-label">Error</div>
                    <div data-slot="detail-content" data-error="true">
                      <span data-slot="error-type">{tool.errorType || 'error'}</span>
                      <span data-slot="error-message">{tool.error}</span>
                    </div>
                  </div>
                )}

                <div data-slot="detail-footer">
                  {durationStr && (
                    <span data-slot="footer-item">
                      Duration: {durationStr}
                    </span>
                  )}
                  {tool.tokenUsage && (
                    <span data-slot="footer-item">
                      Tokens: {tool.tokenUsage.input.toLocaleString()} → {tool.tokenUsage.output.toLocaleString()}
                    </span>
                  )}
                </div>
              </>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};


function formatDuration(ms: number): string {
  if (ms < 1000) return `${ms}ms`;
  if (ms < 60000) return `${(ms / 1000).toFixed(1)}s`;
  const mins = Math.floor(ms / 60000);
  const secs = ((ms % 60000) / 1000).toFixed(0);
  return `${mins}m ${secs}s`;
}

function formatTrigger(tool: ToolTrace): {
  title: string;
  subtitle: string | null;
  context: string | null;
  args: string[];
} {
  const input = tool.inputFull || {};
  const subtitle = firstString(
    input.query,
    input.prompt,
    input.url,
    input.path,
    input.command,
    tool.inputSummary,
  );
  const context = typeof input.url === 'string'
    ? hostFromUrl(input.url)
    : typeof input.path === 'string'
      ? 'File path'
      : null;

  return {
    title: `Called \`${tool.displayName}\``,
    subtitle: subtitle ? shorten(subtitle, 72) : null,
    context,
    args: formatTriggerArgs(input),
  };
}

function formatInputRows(inputFull: Record<string, unknown>): Array<{ key: string; value: string }> {
  return Object.entries(inputFull || {})
    .filter(([, value]) => value !== undefined && value !== null && value !== '')
    .slice(0, 8)
    .map(([key, value]) => ({ key, value: formatValue(value) }));
}

function formatValue(value: unknown): string {
  if (typeof value === 'string') return value;
  if (typeof value === 'number' || typeof value === 'boolean') return String(value);
  if (Array.isArray(value)) return value.map(item => formatValue(item)).join(', ');
  try {
    return JSON.stringify(value);
  } catch {
    return String(value);
  }
}

function formatKeyLabel(key: string): string {
  return key
    .replace(/_/g, ' ')
    .replace(/([a-z])([A-Z])/g, '$1 $2')
    .replace(/^./, (char) => char.toUpperCase());
}

function formatTriggerArgs(input: Record<string, unknown>): string[] {
  const skip = new Set(['description', 'query', 'url', 'filePath', 'path', 'pattern', 'name', 'prompt', 'command']);
  return Object.entries(input)
    .filter(([key, value]) => !skip.has(key) && value !== undefined && value !== null && value !== '')
    .flatMap(([key, value]) => {
      if (typeof value === 'string' || typeof value === 'number' || typeof value === 'boolean') {
        return [`${key}=${String(value)}`];
      }
      return [];
    })
    .slice(0, 3);
}

function firstString(...values: unknown[]): string | null {
  for (const value of values) {
    if (typeof value === 'string' && value.trim()) {
      return value.trim();
    }
  }
  return null;
}

function shorten(value: string, max: number): string {
  return value.length > max ? `${value.slice(0, max - 1).trimEnd()}...` : value;
}

function hostFromUrl(url: string): string | null {
  try {
    return new URL(url).host;
  } catch {
    return null;
  }
}


export default ToolCallCard;
