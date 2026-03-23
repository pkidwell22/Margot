/**
 * AssistantTurnView — Parts-based timeline renderer for assistant turns.
 *
 * Walks the ordered `AssistantTurn.parts` array and renders each part
 * (text, reasoning, tool, status) in sequence. This is the primary
 * rendering abstraction that replaces the old message + anchor-based
 * trace rendering.
 *
 * Reuses the existing TraceStep component (with full step header, collapse,
 * and tool cards) for tool groups, and shared markdown config for text.
 *
 * Ticket: ICF-003
 */

import React, { useMemo, useState, useEffect } from 'react';
import ReactMarkdown from 'react-markdown';
import { formatTimestamp } from '../utils/formatTimestamp';
import { TraceStep } from './trace/TraceStep';
import { ReasoningBlock } from './trace/ReasoningBlock';
import { SearchImageGallery } from './SearchImageGallery';
import { Download } from 'lucide-react';
import {
  remarkPlugins,
  rehypePlugins,
  createMarkdownComponents,
  processContent,
} from '../utils/markdownConfig';
import type { AssistantTurn, AssistantPart, TextPart, ToolPart, ReasoningPart } from '../types/parts';
import type { TraceStep as TraceStepType } from '../types/trace';
import './trace/trace.css';

// ---------------------------------------------------------------------------
// Props
// ---------------------------------------------------------------------------

interface AssistantTurnViewProps {
  turn: AssistantTurn;
  isItemExpanded: (itemId: string) => boolean;
  onItemExpandedChange: (itemId: string, expanded: boolean) => void;
  isLastTurn: boolean;
  latestRunningWorkTarget: { kind: 'tool' | 'reasoning'; id: string } | null;
  scrollRef: React.RefObject<HTMLDivElement | null>;
}

// ---------------------------------------------------------------------------
// Model display names
// ---------------------------------------------------------------------------

const MODEL_DISPLAY_NAMES: Record<string, string> = {
  'x-ai/grok-4.1-fast': 'Grok 4.1 Fast',
  'x-ai/grok-4.1-fast:free': 'Grok 4.1 Fast',
  'x-ai/grok-4': 'Grok 4',
  'anthropic/claude-sonnet-4.6': 'Claude Sonnet 4.6',
  'anthropic/claude-opus-4.1': 'Claude Opus 4.1',
  'openai/gpt-5.4': 'GPT-5.4',
  'google/gemini-3.1-pro-preview-customtools': 'Gemini 3.1 Pro',
  'google/gemini-3-flash-preview': 'Gemini 3 Flash',
  'google/gemini-2.5-flash': 'Gemini 2.5 Flash',
  'moonshotai/kimi-k2.5': 'Kimi K2.5',
  'z-ai/glm-5': 'GLM-5',
  'minimax/minimax-m2.5': 'MiniMax M2.5',
  'minimax/minimax-m2.7': 'MiniMax M2.7',
};

function formatModelDisplayName(model: string): string {
  const normalized = model.trim();
  if (!normalized) return '';
  if (MODEL_DISPLAY_NAMES[normalized]) return MODEL_DISPLAY_NAMES[normalized];
  const tail = normalized.split('/').pop() || normalized;
  return tail
    .split(/[-_:]+/)
    .filter(Boolean)
    .map(part => (/^[a-z]$/i.test(part) ? part.toUpperCase() : part.charAt(0).toUpperCase() + part.slice(1)))
    .join(' ');
}

// ---------------------------------------------------------------------------
// Copy button
// ---------------------------------------------------------------------------

const MessageCopyButton = ({ content }: { content: string }) => {
  const [copied, setCopied] = useState(false);
  const handleCopy = async (e: React.MouseEvent) => {
    e.stopPropagation();
    try {
      await navigator.clipboard.writeText(content);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch { /* ignore */ }
  };
  return (
    <button className={`message-copy-button ${copied ? 'copied' : ''}`} onClick={handleCopy} title={copied ? 'Copied!' : 'Copy message'}>
      {copied ? (
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><polyline points="20 6 9 17 4 12" /></svg>
      ) : (
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><rect x="9" y="9" width="13" height="13" rx="2" ry="2" /><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1" /></svg>
      )}
    </button>
  );
};

// ---------------------------------------------------------------------------
// Step grouping: converts consecutive reasoning+tool parts into TraceStep
// ---------------------------------------------------------------------------

interface StepGroup {
  stepNumber: number;
  tools: ToolPart[];
  reasoning?: ReasoningPart;
}

function normalizeTraceText(text: string): string {
  return text.replace(/\s+/g, ' ').trim();
}

function shouldRenderReasoningPart(text: string): boolean {
  const normalized = normalizeTraceText(text);
  if (!normalized) return false;
  if (/^Using\s+.+\s+to gather the missing evidence for this step\./i.test(normalized)) return false;
  if (/^Using the latest findings to keep narrowing in on:/i.test(normalized)) return false;
  return true;
}

function isIgnorableReasoningPart(part: AssistantPart | undefined): boolean {
  return Boolean(part && part.type === 'reasoning' && !shouldRenderReasoningPart(part.text));
}

/**
 * Groups consecutive tool parts by stepNumber, attaching any immediately
 * preceding reasoning part. Exported for testing.
 */
export function groupToolsByStep(parts: AssistantPart[], startIdx: number): { groups: StepGroup[]; endIdx: number } {
  const groups: StepGroup[] = [];
  let i = startIdx;

  while (i < parts.length) {
    const part = parts[i];

    if (isIgnorableReasoningPart(part) || isIgnorableStatusPart(part)) {
      i++;
      continue;
    }

    if (part.type === 'reasoning') {
      const reasoning = part;
      let nextIdx = i + 1;
      while (nextIdx < parts.length && (isIgnorableStatusPart(parts[nextIdx]) || isIgnorableReasoningPart(parts[nextIdx]))) {
        nextIdx++;
      }
      if (nextIdx >= parts.length || parts[nextIdx].type !== 'tool') {
        break;
      }

      i = nextIdx;
      const stepNumber = (parts[i] as ToolPart).stepNumber;
      const tools: ToolPart[] = [];
      while (i < parts.length && parts[i].type === 'tool' && (parts[i] as ToolPart).stepNumber === stepNumber) {
        tools.push(parts[i] as ToolPart);
        i++;
      }
      groups.push({ stepNumber, tools, reasoning });
      continue;
    }

    if (part.type === 'tool') {
      const stepNumber = part.stepNumber;
      const tools: ToolPart[] = [];
      while (i < parts.length && parts[i].type === 'tool' && (parts[i] as ToolPart).stepNumber === stepNumber) {
        tools.push(parts[i] as ToolPart);
        i++;
      }
      groups.push({ stepNumber, tools });
      continue;
    }

    break;
  }

  return { groups, endIdx: i };
}

/**
 * Builds a synthetic TraceStepType from a StepGroup so we can pass it
 * to the real TraceStep component with full header/collapse behavior.
 */
function buildSyntheticTraceStep(group: StepGroup): TraceStepType {
  const hasRunning = group.tools.some(t => t.tool.status === 'running');
  return {
    step: group.stepNumber,
    reasoning: group.reasoning?.source === 'coordinator' ? group.reasoning.text : undefined,
    providerReasoning: group.reasoning?.source === 'provider'
      ? (group.reasoning.providerReasoning ?? { text: group.reasoning.text, details: [], isPartial: false })
      : undefined,
    toolCalls: group.tools.map(t => t.tool),
    status: hasRunning ? 'running' : 'complete',
    startedAt: group.tools[0]?.tool.startedAt || new Date().toISOString(),
    completedAt: hasRunning ? undefined : group.tools[group.tools.length - 1]?.tool.completedAt,
  };
}

function shouldRenderStatusPart(detail: string): boolean {
  const normalized = detail.trim();
  if (!normalized) return false;
  if (normalized === 'Understanding your request...') return false;
  if (normalized === 'Analyzing results...') return false;
  if (/^Using\s+\d+\s+tools?:/i.test(normalized)) return false;
  return true;
}

function isIgnorableStatusPart(part: AssistantPart | undefined): boolean {
  if (!part || part.type !== 'status') return false;
  return !shouldRenderStatusPart(part.detail || part.status);
}

// ---------------------------------------------------------------------------
// Component
// ---------------------------------------------------------------------------

export const AssistantTurnView: React.FC<AssistantTurnViewProps> = ({
  turn,
  isItemExpanded,
  onItemExpandedChange,
  isLastTurn,
  latestRunningWorkTarget,
  scrollRef,
}) => {
  const { parts, message, traceId } = turn;
  const effectiveTraceId = traceId || `parts-${turn.turnId}`;

  // Image lightbox state
  const [enlargedImage, setEnlargedImage] = useState<string | null>(null);

  useEffect(() => {
    const handleEsc = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setEnlargedImage(null);
    };
    if (enlargedImage) {
      document.addEventListener('keydown', handleEsc);
      return () => document.removeEventListener('keydown', handleEsc);
    }
  }, [enlargedImage]);

  const markdownComponents = useMemo(
    () => createMarkdownComponents({ onImageDoubleClick: setEnlargedImage }),
    [],
  );

  const lastTextPartIndex = useMemo(() => {
    for (let i = parts.length - 1; i >= 0; i--) {
      if (parts[i].type === 'text') return i;
    }
    return -1;
  }, [parts]);

  const fullTextContent = useMemo(
    () => parts
      .filter((p): p is TextPart => p.type === 'text')
      .map(p => p.content)
      .join('\n\n'),
    [parts],
  );

  // Pre-compute: count total step groups across the entire turn for correct
  // stepIndex and isLast values. Without this, separated tool sections
  // (e.g., text -> tools -> text -> tools) would each reset their index.
  const { totalStepGroupCount } = useMemo(() => {
    const collected: { group: StepGroup; partsStartIdx: number }[] = [];
    let idx = 0;
    while (idx < parts.length) {
      const part = parts[idx];
      if (part.type === 'reasoning') {
        const { groups, endIdx } = groupToolsByStep(parts, idx);
        if (groups.length > 0) {
          for (const g of groups) collected.push({ group: g, partsStartIdx: idx });
          idx = endIdx;
        } else {
          idx++;
        }
      } else if (part.type === 'tool') {
        const { groups, endIdx } = groupToolsByStep(parts, idx);
        for (const g of groups) collected.push({ group: g, partsStartIdx: idx });
        idx = endIdx;
      } else {
        idx++;
      }
    }
    return { totalStepGroupCount: collected.length };
  }, [parts]);

  // Track which global step group index we're at during rendering
  let globalStepIdx = 0;

  // Build rendered parts
  const renderedParts: React.ReactNode[] = [];
  let i = 0;

  while (i < parts.length) {
    const part = parts[i];

    switch (part.type) {
      case 'text': {
        const isLast = i === lastTextPartIndex;
        const previousPart = i > 0 ? parts[i - 1] : null;
        const followsTraceWork = previousPart?.type === 'reasoning' || previousPart?.type === 'tool' || previousPart?.type === 'status';
        renderedParts.push(
          <div
            key={part.id}
            className={`flex justify-start message-wrapper ${followsTraceWork ? 'assistant-text-after-trace' : ''}`}
          >
            <div className={`message message-assistant ${followsTraceWork ? 'assistant-text-after-trace' : ''}`}>
              {part.content && (
                <div className="message-content">
                  <ReactMarkdown
                    remarkPlugins={remarkPlugins}
                    rehypePlugins={rehypePlugins}
                    components={markdownComponents}
                  >
                    {processContent(part.content)}
                  </ReactMarkdown>
                </div>
              )}
              {message.interrupted && isLast && (
                <div className="message-interrupted-note">
                  Response interrupted before completion.
                </div>
              )}
            </div>
            {isLast && (
              <div className="message-actions message-actions-left">
                {fullTextContent && <MessageCopyButton content={fullTextContent} />}
                {message.timestamp && (
                  <span className="message-timestamp">{formatTimestamp(message.timestamp)}</span>
                )}
                {message.model && (
                  <span className="message-timestamp message-model-label">{formatModelDisplayName(message.model)}</span>
                )}
              </div>
            )}
          </div>
        );
        i++;
        break;
      }

      case 'reasoning':
      case 'tool':
      case 'status': {
        const { node, endIdx } = renderWorkBlock(i);
        renderedParts.push(node);
        i = endIdx;
        break;
      }

      default:
        i++;
    }
  }

  /**
   * Renders step groups using the real TraceStep component.
   * Uses globalStepIdx for correct stepIndex and isLast across the
   * entire turn, not just within a single renderStepGroups call.
   */
  function renderStepGroups(groups: StepGroup[]): React.ReactNode[] {
    return groups.map((group) => {
      const syntheticStep = buildSyntheticTraceStep(group);
      const currentGlobalIdx = globalStepIdx;
      globalStepIdx++;
      const stepKey = `step-${group.stepNumber}-${group.tools[0]?.tool.callId || currentGlobalIdx}`;

      return (
        <TraceStep
          key={stepKey}
          traceId={effectiveTraceId}
          step={syntheticStep}
          stepIndex={currentGlobalIdx}
          isLast={currentGlobalIdx === totalStepGroupCount - 1}
          defaultExpanded={syntheticStep.toolCalls.some(t => t.status === 'error')}
          isItemExpanded={isItemExpanded}
          onItemExpandedChange={onItemExpandedChange}
        />
      );
    });
  }

  function renderWorkBlock(startIdx: number): { node: React.ReactNode; endIdx: number } {
    const workNodes: React.ReactNode[] = [];
    let idx = startIdx;
    let shouldScrollToWork = false;

    while (idx < parts.length) {
      const current = parts[idx];
      if (current.type === 'text') break;

      if (isIgnorableStatusPart(current) || isIgnorableReasoningPart(current)) {
        idx++;
        continue;
      }

      if (current.type === 'reasoning') {
        const { groups, endIdx } = groupToolsByStep(parts, idx);
        if (groups.length > 0) {
          if (groups.some(group => group.tools.some(
            tool => latestRunningWorkTarget?.kind === 'tool' && tool.tool.callId === latestRunningWorkTarget.id,
          ))) {
            shouldScrollToWork = true;
          }
          workNodes.push(...renderStepGroups(groups));
          idx = endIdx;
          continue;
        }
      }

      if (current.type === 'tool') {
        const { groups, endIdx } = groupToolsByStep(parts, idx);
        if (groups.some(group => group.tools.some(
          tool => latestRunningWorkTarget?.kind === 'tool' && tool.tool.callId === latestRunningWorkTarget.id,
        ))) {
          shouldScrollToWork = true;
        }
        workNodes.push(...renderStepGroups(groups));
        idx = endIdx;
        continue;
      }

      if (current.type === 'reasoning') {
        const itemId = `${effectiveTraceId}:step:${idx}:reasoning`;
        const isRunningReasoning = Boolean(current.running);
        if (
          isLastTurn &&
          isRunningReasoning &&
          latestRunningWorkTarget?.kind === 'reasoning' &&
          latestRunningWorkTarget.id === current.id
        ) {
          shouldScrollToWork = true;
        }
        workNodes.push(
          <ReasoningBlock
            key={current.id}
            text={current.text}
            source={current.source === 'provider' ? 'provider' : 'synthetic'}
            running={isRunningReasoning}
            itemId={itemId}
            isExpanded={isItemExpanded(itemId)}
            onExpandedChange={onItemExpandedChange}
          />,
        );
        idx++;
        continue;
      }

      const statusText = current.detail || current.status;
      if (shouldRenderStatusPart(statusText)) {
        workNodes.push(
          <div key={current.id} className="assistant-trace-status">
            {statusText}
          </div>,
        );
      }
      idx++;
    }

    return {
      node: (
        <div
          key={`work-${startIdx}`}
          className="flex justify-start message-wrapper trace-message-wrapper assistant-trace-segment"
          ref={shouldScrollToWork && isLastTurn ? scrollRef : undefined}
        >
          <div className="message message-assistant trace-inline-container" data-component="trace-view" data-compact="true">
            {workNodes}
          </div>
        </div>
      ),
      endIdx: idx,
    };
  }

  return (
    <>
      {renderedParts}

      {/* Generated images (Nano Banana) */}
      {message.images && message.images.length > 0 && (
        <div className="flex justify-start message-wrapper">
          <div className="message message-assistant">
            <div className="generated-images-grid">
              {message.images.map((img, idx) => (
                <div key={idx} className="generated-image-container">
                  <img src={`data:${img.mime_type};base64,${img.image_data}`} alt={`Generated image ${idx + 1}`} className="generated-image" />
                  <div className="generated-image-meta">
                    <span className="image-resolution">{img.resolution}</span>
                    {img.aspect_ratio && <span className="image-aspect">{img.aspect_ratio}</span>}
                    <span className="image-cost">${img.cost_estimate.toFixed(3)}</span>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* Generated video (Veo 3.1) */}
      {message.video && (
        <div className="flex justify-start message-wrapper">
          <div className="message message-assistant">
            <div className="generated-video-container">
              <video
                src={`data:${message.video.mime_type};base64,${message.video.video_data}`}
                controls autoPlay loop className="generated-video"
              />
              <div className="generated-video-meta">
                <span className="video-resolution">{message.video.resolution}</span>
                <span className="video-duration">{message.video.duration}s</span>
                <span className="video-aspect">{message.video.aspect_ratio}</span>
                {message.video.has_audio && <span className="video-audio">Audio</span>}
                <span className="video-cost">${message.video.cost_estimate.toFixed(3)}</span>
                <button
                  className="video-download-button"
                  onClick={() => {
                    if (!message.video) return;
                    const link = document.createElement('a');
                    link.href = `data:${message.video.mime_type};base64,${message.video.video_data}`;
                    link.download = `margot-video-${Date.now()}.mp4`;
                    link.click();
                  }}
                  title="Download video"
                >
                  <Download size={14} />
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Search images gallery */}
      {message.searchImages && message.searchImages.length >= 2 && (
        <div className="flex justify-start message-wrapper">
          <div className="message message-assistant">
            <SearchImageGallery images={message.searchImages} />
          </div>
        </div>
      )}

      {/* Image Lightbox Modal */}
      {enlargedImage && (
        <div className="image-lightbox-overlay" onClick={() => setEnlargedImage(null)}>
          <img
            src={enlargedImage}
            alt="Enlarged view"
            className="image-lightbox-content"
            onClick={(e) => e.stopPropagation()}
          />
        </div>
      )}
    </>
  );
};

export default AssistantTurnView;
