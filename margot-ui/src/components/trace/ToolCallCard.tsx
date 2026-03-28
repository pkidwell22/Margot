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
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';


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
  const detailRows = formatInputRows(tool.toolName, tool.inputFull);
  const trigger = formatTrigger(tool);
  const running = useHeldValue(tool.status === 'running' || tool.status === 'pending');
  const showTriggerIcon = shouldShowTriggerIcon(tool);
  const motion = useCollapsibleMotion(expanded, [tool.status, tool.outputFull, tool.error, detailRows.length]);
  const detailReady = useDeferredContent(expanded);

  return (
    <div
      data-component="tool-card"
      data-tool-name={tool.toolName}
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
        {showTriggerIcon && (
          <span data-slot="trigger-icon">
            <ToolIcon category={tool.category} />
          </span>
        )}

        <span data-slot="trigger-name">
          {trigger.title}
        </span>

        {trigger.subtitle && (
          <span data-slot="trigger-summary" title={trigger.subtitle}>
            {trigger.subtitle}
          </span>
        )}

        {!trigger.subtitle && trigger.args.length === 0 && (
          <span data-slot="trigger-summary" title={tool.displayName}>
            {tool.displayName}
          </span>
        )}

        {!trigger.subtitle && trigger.args.length > 0 && (
          <span data-slot="trigger-summary" data-empty="true" aria-hidden="true" />
        )}

        {(trigger.args.length > 0 || trigger.context) && (
          <span data-slot="trigger-meta">
            {trigger.args.length > 0 && (
              <span data-slot="trigger-tool-group">
                {trigger.args.map((arg) => (
                  <span key={arg} data-slot="trigger-tool">
                    {arg}
                  </span>
                ))}
              </span>
            )}

            {trigger.context && (
              <span data-slot="trigger-context" title={trigger.context}>
                {trigger.context}
              </span>
            )}
          </span>
        )}

        {trigger.args.length === 0 && !trigger.context && (
          <span data-slot="trigger-meta" data-empty="true" aria-hidden="true" />
        )}

        {durationStr && (
          <span data-slot="trigger-duration">
            {durationStr}
          </span>
        )}

        {!durationStr && (
          <span data-slot="trigger-duration" data-empty="true" aria-hidden="true" />
        )}

        <span data-slot="trigger-status" data-empty={tool.status === 'success' || tool.status === 'running' || tool.status === 'pending'}>
          {tool.status !== 'success' && tool.status !== 'running' && tool.status !== 'pending' && (
            <StatusIndicator status={tool.status} />
          )}
        </span>

        <span data-slot="trigger-chevron" aria-hidden="true">
          <svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
            <path d="M4 5.5 7 8.5l3-3" />
          </svg>
        </span>
      </div>

      {(expanded || detailReady) && (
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
                  <div data-slot="detail-section" data-role="input">
                    <div data-slot="detail-label">Input</div>
                    {detailRows.length > 0 ? (
                      <div data-slot="detail-content">
                        <div data-slot="kv-list">
                          {detailRows.map(({ key, value }) => (
                            <div key={key} data-slot="kv-row">
                              <div data-slot="kv-key">{formatKeyLabel(key)}</div>
                              <div data-slot="kv-value" data-key={key.toLowerCase()}>
                                {shouldRenderMarkdownValue(tool, key, value) ? (
                                  <ReactMarkdown remarkPlugins={[remarkGfm]}>
                                    {value}
                                  </ReactMarkdown>
                                ) : (
                                  value
                                )}
                              </div>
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
      )}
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
  if (tool.category === 'email') {
    const recipient = formatEmailRecipient(input.to);
    const subject = typeof input.subject === 'string' && input.subject.trim() ? input.subject.trim() : null;

    return {
      title: tool.displayName,
      subtitle: subject ? shorten(subject, 72) : null,
      context: recipient,
      args: [],
    };
  }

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
    title: normalizeDisplayName(tool.toolName, tool.displayName),
    subtitle: subtitle ? shorten(subtitle, 72) : null,
    context,
    args: formatTriggerArgs(input),
  };
}

function shouldShowTriggerIcon(tool: ToolTrace): boolean {
  if (tool.toolName.startsWith('gcloud_')) return false;

  return tool.category !== 'search'
    && tool.category !== 'analytics'
    && tool.category !== 'email'
    && tool.category !== 'file';
}

function normalizeDisplayName(toolName: string, displayName: string): string {
  if (toolName.startsWith('gcloud_')) {
    return displayName.replace(/^Gcloud\s+/i, '');
  }
  return displayName;
}

function formatInputRows(toolName: string, inputFull: Record<string, unknown>): Array<{ key: string; value: string }> {
  if (toolName === 'gcloud_run_ga4_report' || toolName === 'gcloud_run_realtime_report') {
    return formatAnalyticsInputRows(inputFull);
  }
  if (toolName === 'gmail_send_message' || toolName === 'gmail_reply_message') {
    return formatEmailInputRows(inputFull);
  }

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
  const analyticsArgs = formatAnalyticsTriggerArgs(input);
  if (analyticsArgs.length > 0) {
    return analyticsArgs;
  }

  const emailArgs = formatEmailTriggerArgs(input);
  if (emailArgs.length > 0) {
    return emailArgs;
  }

  const skip = new Set(['description', 'query', 'url', 'filePath', 'path', 'pattern', 'name', 'prompt', 'command']);
  return Object.entries(input)
    .filter(([key, value]) => !skip.has(key) && value !== undefined && value !== null && value !== '')
    .flatMap(([key, value]) => {
      if (key === 'num_results' && typeof value === 'number') {
        return [`${value} ${value === 1 ? 'Result' : 'Results'}`];
      }
      if (typeof value === 'string' || typeof value === 'number' || typeof value === 'boolean') {
        return [`${key}=${String(value)}`];
      }
      return [];
    })
    .slice(0, 3);
}

function formatAnalyticsInputRows(input: Record<string, unknown>): Array<{ key: string; value: string }> {
  const rows: Array<{ key: string; value: string }> = [];

  const dateRange = formatAnalyticsDateRange(input.start_date, input.end_date);
  if (dateRange) rows.push({ key: 'Date Range', value: dateRange });

  if (input.metrics) rows.push({ key: 'Metrics', value: formatValue(input.metrics) });
  if (input.dimensions) rows.push({ key: 'Dimensions', value: formatValue(input.dimensions) });
  if (input.property_id != null && input.property_id !== '') {
    rows.push({ key: 'Property', value: String(input.property_id) });
  }

  return rows.length > 0
    ? rows
    : Object.entries(input || {})
      .filter(([, value]) => value !== undefined && value !== null && value !== '')
      .slice(0, 8)
      .map(([key, value]) => ({ key, value: formatValue(value) }));
}

function formatAnalyticsTriggerArgs(input: Record<string, unknown>): string[] {
  const args: string[] = [];
  const dateRange = formatAnalyticsDateRange(input.start_date, input.end_date, true);
  if (dateRange) args.push(dateRange);

  const metricsCount = countListItems(input.metrics);
  if (metricsCount) args.push(`${metricsCount} ${metricsCount === 1 ? 'Metric' : 'Metrics'}`);

  return args.slice(0, 3);
}

function formatAnalyticsDateRange(start: unknown, end: unknown, compact = false): string | null {
  if (typeof start !== 'string' || typeof end !== 'string' || !start || !end) return null;

  const startDate = new Date(`${start}T00:00:00`);
  const endDate = new Date(`${end}T00:00:00`);
  if (Number.isNaN(startDate.getTime()) || Number.isNaN(endDate.getTime())) return compact ? `${start} to ${end}` : `${start} to ${end}`;

  const sameYear = startDate.getFullYear() === endDate.getFullYear();
  const startLabel = startDate.toLocaleDateString(undefined, {
    month: 'short',
    day: 'numeric',
    ...(sameYear ? {} : { year: 'numeric' }),
  });
  const endLabel = endDate.toLocaleDateString(undefined, {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  });

  return compact ? `${startLabel}-${endLabel}` : `${startLabel} to ${endLabel}`;
}

function countListItems(value: unknown): number {
  if (Array.isArray(value)) return value.length;
  if (typeof value === 'string') return value.split(',').map(item => item.trim()).filter(Boolean).length;
  return 0;
}

function formatEmailInputRows(input: Record<string, unknown>): Array<{ key: string; value: string }> {
  const rows: Array<{ key: string; value: string }> = [];

  if (input.to) rows.push({ key: 'To', value: formatValue(input.to) });
  if (input.subject) rows.push({ key: 'Subject', value: formatValue(input.subject) });
  if (input.message_id) rows.push({ key: 'Message', value: formatValue(input.message_id) });
  if (input.thread_id) rows.push({ key: 'Thread', value: formatValue(input.thread_id) });
  if (input.body) rows.push({ key: 'Body', value: shortenMultiline(formatValue(input.body), 420) });

  return rows.length > 0
    ? rows
    : Object.entries(input || {})
      .filter(([, value]) => value !== undefined && value !== null && value !== '')
      .slice(0, 8)
      .map(([key, value]) => ({ key, value: formatValue(value) }));
}

function formatEmailTriggerArgs(input: Record<string, unknown>): string[] {
  const args: string[] = [];

  const recipient = formatEmailRecipient(input.to);
  if (recipient) {
    args.push(shorten(recipient, 28));
  }

  if (typeof input.subject === 'string' && input.subject.trim()) {
    args.push(shorten(input.subject.trim(), 44));
  }

  return args.slice(0, 2);
}

function shortenMultiline(value: string, max: number): string {
  const normalized = value.replace(/\s+/g, ' ').trim();
  return shorten(normalized, max);
}

function shouldRenderMarkdownValue(tool: ToolTrace, key: string, value: string): boolean {
  const normalizedKey = key.toLowerCase();
  if (tool.category === 'email' && normalizedKey === 'body') {
    return true;
  }

  if (value.length < 24) return false;

  const hasMarkdownSignals =
    value.includes('## ') ||
    value.includes('### ') ||
    /(^|\n)[-*]\s+/.test(value) ||
    /\*\*[^*]+\*\*/.test(value) ||
    /(^|\n)\d+\.\s+/.test(value);

  return hasMarkdownSignals;
}

function formatEmailRecipient(value: unknown): string | null {
  if (typeof value === 'string' && value.trim()) {
    return stripEmailDecorators(value.trim());
  }
  if (Array.isArray(value)) {
    const first = value.find(item => typeof item === 'string' && item.trim()) as string | undefined;
    return first ? stripEmailDecorators(first.trim()) : null;
  }
  return null;
}

function stripEmailDecorators(value: string): string {
  return value.replace(/^\[+|\]+$/g, '').replace(/^'+|'+$/g, '').replace(/^"+|"+$/g, '');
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
