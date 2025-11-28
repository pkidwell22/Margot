/**
 * Phase Progress Indicator
 * Shows current research phase with progress bar
 */

import React from 'react';

interface PhaseProgressProps {
  phase: string;
  progress: number;
  message: string;
}

const PHASES = [
  { id: 'analyzing', label: 'Analyzing', range: [0, 10] },
  { id: 'discovering', label: 'Discovering', range: [10, 20] },
  { id: 'planning', label: 'Planning', range: [20, 25] },
  { id: 'researching', label: 'Researching', range: [25, 75] },
  { id: 'synthesizing', label: 'Synthesizing', range: [75, 80] },
  { id: 'writing', label: 'Writing', range: [80, 90] },
  { id: 'citing', label: 'Verifying', range: [90, 100] }
];

export const PhaseProgress: React.FC<PhaseProgressProps> = ({
  phase,
  progress,
  message
}) => {
  const currentPhaseIndex = PHASES.findIndex(p => p.id === phase);

  return (
    <div className="phase-progress">
      {/* Phase Steps */}
      <div className="phase-steps">
        {PHASES.map((p, index) => (
          <div
            key={p.id}
            className={`phase-step ${
              index < currentPhaseIndex ? 'complete' :
              index === currentPhaseIndex ? 'active' : 'pending'
            }`}
          >
            <div className="phase-step-dot">
              {index < currentPhaseIndex ? '✓' : index + 1}
            </div>
            <span className="phase-step-label">{p.label}</span>
          </div>
        ))}
      </div>

      {/* Progress Bar */}
      <div className="progress-bar-container">
        <div
          className="progress-bar-fill"
          style={{ width: `${progress}%` }}
        />
      </div>

      {/* Status Message */}
      <div className="phase-message">
        <span className="phase-spinner">◌</span>
        {message || 'Processing...'}
      </div>
    </div>
  );
};
