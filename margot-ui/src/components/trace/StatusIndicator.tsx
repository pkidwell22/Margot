/**
 * StatusIndicator — Status dot/icon for tool calls and steps.
 *
 * Visual states:
 *   pending  → gray dot
 *   running  → white pulsing dot
 *   success  → green checkmark
 *   error    → red X
 *   timeout  → amber clock
 *
 * Ticket: MARGOT-TRACE-001
 */

import React from 'react';


interface StatusIndicatorProps {
  status: 'pending' | 'running' | 'success' | 'error' | 'timeout';
  size?: 'sm' | 'md';
}


export const StatusIndicator: React.FC<StatusIndicatorProps> = ({
  status,
  size = 'md',
}) => {
  const px = size === 'sm' ? 10 : 14;

  switch (status) {
    case 'pending':
      return (
        <span data-slot="status-icon" data-status="pending">
          <svg width={px} height={px} viewBox="0 0 14 14">
            <circle cx="7" cy="7" r="3" fill="rgba(255,255,255,0.2)" />
          </svg>
        </span>
      );

    case 'running':
      return (
        <span data-slot="status-dot" data-status="running">
          <svg width={px} height={px} viewBox="0 0 14 14">
            <circle cx="7" cy="7" r="3" fill="rgba(255,255,255,0.92)" opacity="1">
              <animate
                attributeName="opacity"
                values="1;0.4;1"
                dur="1.5s"
                repeatCount="indefinite"
              />
            </circle>
          </svg>
        </span>
      );

    case 'success':
      return (
        <span data-slot="status-icon" data-status="success">
          <svg width={px} height={px} viewBox="0 0 14 14" fill="none" stroke="#22c55e" strokeWidth="2" strokeLinecap="round">
            <path d="M3 7.5l3 3 5-6" />
          </svg>
        </span>
      );

    case 'error':
      return (
        <span data-slot="status-icon" data-status="error">
          <svg width={px} height={px} viewBox="0 0 14 14" fill="none" stroke="#ef4444" strokeWidth="2" strokeLinecap="round">
            <path d="M4 4l6 6M10 4l-6 6" />
          </svg>
        </span>
      );

    case 'timeout':
      return (
        <span data-slot="status-icon" data-status="timeout">
          <svg width={px} height={px} viewBox="0 0 14 14" fill="none" stroke="#f59e0b" strokeWidth="1.5" strokeLinecap="round">
            <circle cx="7" cy="7" r="5" />
            <path d="M7 4v3.5l2.5 1.5" />
          </svg>
        </span>
      );

    default:
      return null;
  }
};


export default StatusIndicator;
