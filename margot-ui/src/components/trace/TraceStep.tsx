/**
 * TraceStep — Renders one ReAct iteration (step).
 *
 * Shows a step number badge, optional reasoning block,
 * and all tool call cards for that iteration.
 *
 * Ticket: MARGOT-TRACE-001
 */

import React, { useCallback, useEffect, useState } from 'react';
import type { TraceStep as TraceStepType } from '../../types/trace';
import { ToolCallCard } from './ToolCallCard';
import { ReasoningBlock } from './ReasoningBlock';
import { useCollapsibleMotion } from './motion';


interface TraceStepProps {
  traceId: string;
  step: TraceStepType;
  stepIndex: number;
  isLast: boolean;
  defaultExpanded: boolean;
  isItemExpanded?: (itemId: string) => boolean;
  onItemExpandedChange?: (itemId: string, expanded: boolean) => void;
}


export const TraceStep: React.FC<TraceStepProps> = ({
  traceId,
  step,
  // stepIndex reserved for future use
  isLast,
  defaultExpanded,
  isItemExpanded,
  onItemExpandedChange,
}) => {
  // Readable provider reasoning = has displayable text (not just opaque/encrypted metadata)
  const hasReadableProviderReasoning = Boolean(step.providerReasoning?.text);
  // Any provider reasoning content (including opaque-only) — used for visibility checks
  const hasAnyProviderReasoning = Boolean(
    step.providerReasoning?.text || step.providerReasoning?.details?.length || step.providerReasoning?.hasOpaque
  );
  const hasVisibleContent = Boolean(
    step.reasoning || hasAnyProviderReasoning || step.toolCalls.length > 0
  );
  const showRunningReasoning = step.status === 'running' && isLast;
  const [expanded, setExpanded] = useState(hasVisibleContent || defaultExpanded);
  const [manualOverride, setManualOverride] = useState(false);

  useEffect(() => {
    if (!manualOverride) {
      setExpanded(hasVisibleContent || defaultExpanded || step.status === 'running');
    }
  }, [defaultExpanded, hasVisibleContent, manualOverride, step.status]);

  const toggleExpanded = useCallback(() => {
    setManualOverride(true);
    setExpanded((prev) => {
      const next = !prev;
      return next;
    });
  }, []);

  const isExpanded = expanded;
  const motion = useCollapsibleMotion(isExpanded, [step.reasoning, step.providerReasoning?.text, step.toolCalls.length, step.status]);

  const toolCount = step.toolCalls.length;
  const totalMs = step.toolCalls.reduce((sum, t) => sum + (t.durationMs || 0), 0);

  return (
    <div
      data-component="trace-step"
      data-status={step.status}
      data-expanded={isExpanded}
    >
      {/* Step header — clickable to expand/collapse */}
      <div
        data-slot="step-header"
        onClick={toggleExpanded}
        role="button"
        tabIndex={0}
        aria-expanded={isExpanded}
        onKeyDown={(e) => {
          if (e.key === 'Enter' || e.key === ' ') toggleExpanded();
        }}
      >
        <span data-slot="step-label">
          Step {step.step}
        </span>

        {step.status === 'complete' && toolCount > 0 && (
          <span data-slot="step-meta">
            {toolCount} tool{toolCount !== 1 ? 's' : ''}
            {totalMs > 0 && ` · ${formatMs(totalMs)}`}
          </span>
        )}

      </div>

      <div
        ref={motion.shellRef}
        data-slot="step-content-shell"
        data-expanded={isExpanded}
        style={motion.shellStyle}
      >
        <div
          ref={motion.bodyRef}
          data-slot="step-content-body"
          data-expanded={isExpanded}
          style={motion.bodyStyle}
        >
          <div data-slot="step-content">
          {/* Provider reasoning — native model thinking (shown first when available) */}
          {step.providerReasoning?.text && (
            <ReasoningBlock
              text={step.providerReasoning.text}
              defaultExpanded={step.status === 'running'}
              source="provider"
              running={showRunningReasoning}
              itemId={`${traceId}:step:${step.step}:provider-reasoning`}
              isExpanded={isItemExpanded?.(`${traceId}:step:${step.step}:provider-reasoning`)}
              onExpandedChange={onItemExpandedChange}
            />
          )}

          {/* Encrypted/opaque-only notice */}
          {!step.providerReasoning?.text && (
            step.providerReasoning?.details?.some(d => d.type === 'reasoning.encrypted') ||
            step.providerReasoning?.hasOpaque
          ) && (
            <div data-component="reasoning" data-source="provider" data-encrypted="true">
              <div data-slot="reasoning-preview">
                <span data-slot="reasoning-label" data-source="provider">Reasoning</span>
                <span data-slot="reasoning-title" style={{ opacity: 0.5, fontStyle: 'italic' }}>
                  Model reasoning was redacted by the provider
                </span>
              </div>
            </div>
          )}

          {/* Synthetic trace reasoning — only hide when readable provider reasoning exists.
              Opaque-only provider reasoning still allows synthetic fallback. */}
          {!hasReadableProviderReasoning && step.reasoning && (
            <ReasoningBlock
              text={step.reasoning}
              defaultExpanded={false}
              source="synthetic"
              running={showRunningReasoning}
              itemId={`${traceId}:step:${step.step}:reasoning`}
              isExpanded={isItemExpanded?.(`${traceId}:step:${step.step}:reasoning`)}
              onExpandedChange={onItemExpandedChange}
            />
          )}

          {/* Tool call cards */}
          {step.toolCalls.map(tool => (
            <ToolCallCard
              key={tool.callId}
              tool={tool}
              defaultExpanded={
                tool.status === 'error'
              }
              itemId={`${traceId}:tool:${tool.callId}`}
              isExpanded={isItemExpanded?.(`${traceId}:tool:${tool.callId}`)}
              onExpandedChange={onItemExpandedChange}
            />
          ))}
          </div>
        </div>
      </div>

      {/* Connector line to next step (unless last) */}
      {!isLast && <div data-slot="step-connector" />}
    </div>
  );
};


function formatMs(ms: number): string {
  if (ms < 1000) return `${ms}ms`;
  return `${(ms / 1000).toFixed(1)}s`;
}


export default TraceStep;
