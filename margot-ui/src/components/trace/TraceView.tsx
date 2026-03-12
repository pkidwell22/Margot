/**
 * TraceView — Main container for the execution trace.
 *
 * Renders between the user message and assistant response in the chat stream.
 * Shows either the full trace (during execution) or a compact summary
 * (after completion).
 *
 * Ticket: MARGOT-TRACE-001
 */

import React from 'react';
import type { ExecutionTrace, TraceSummary } from '../../types/trace';
import { TraceStep } from './TraceStep';
import './trace.css';


interface TraceViewProps {
  trace: ExecutionTrace;
  /** Show compact summary instead of full trace */
  compact?: boolean;
  /** Precomputed summary (from useTrace) */
  summary?: TraceSummary | null;
  isItemExpanded?: (itemId: string) => boolean;
  onItemExpandedChange?: (itemId: string, expanded: boolean) => void;
}


export const TraceView: React.FC<TraceViewProps> = ({
  trace,
  compact = false,
  isItemExpanded,
  onItemExpandedChange,
}) => {
  return (
    <div
      data-component="trace-view"
      data-status={trace.status}
      data-compact={compact}
    >
      {trace.steps.map((step, index) => (
        <TraceStep
          key={step.step}
          step={step}
          stepIndex={index}
          isLast={index === trace.steps.length - 1}
          defaultExpanded={step.toolCalls.some((tool) => tool.status === 'error')}
          traceId={trace.traceId}
          isItemExpanded={isItemExpanded}
          onItemExpandedChange={onItemExpandedChange}
        />
      ))}
    </div>
  );
};


export default TraceView;
