/**
 * LightResearchProgress V2 - Phase-based progress display for Light Research
 * Shows planning → researching → synthesizing phases with dynamic subtopics
 */

import React from 'react';
import { LightResearchProgress as ProgressState, ResearchPhase, SubtopicProgress } from '../hooks/useChat';
import './LightResearchProgress.css';

interface Props {
  progress: ProgressState;
}

const PHASE_LABELS: Record<ResearchPhase, string> = {
  planning: 'Planning',
  researching: 'Researching',
  synthesizing: 'Synthesizing',
  complete: 'Complete',
  failed: 'Failed',
};

const PhaseIndicator: React.FC<{
  phase: ResearchPhase;
  currentPhase: ResearchPhase;
  isComplete: boolean;
}> = ({ phase, currentPhase, isComplete }) => {
  const phases: ResearchPhase[] = ['planning', 'researching', 'synthesizing'];
  const phaseIndex = phases.indexOf(phase);
  const currentIndex = phases.indexOf(currentPhase);

  let status: 'complete' | 'active' | 'pending' = 'pending';
  if (isComplete || phaseIndex < currentIndex) status = 'complete';
  else if (phaseIndex === currentIndex) status = 'active';

  return (
    <div className={`phase-item ${status}`}>
      <div className="phase-indicator">
        {status === 'complete' && (
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3">
            <polyline points="20 6 9 17 4 12" />
          </svg>
        )}
        {status === 'active' && <div className="phase-spinner" />}
        {status === 'pending' && <div className="phase-dot" />}
      </div>
      <span className="phase-label">{PHASE_LABELS[phase]}</span>
    </div>
  );
};

const SubtopicRow: React.FC<{ subtopic: SubtopicProgress }> = ({ subtopic }) => (
  <div className={`subtopic-row ${subtopic.status}`}>
    <span className="subtopic-status">
      {subtopic.status === 'complete' && '\u2713'}
      {subtopic.status === 'running' && '\u25CF'}
      {subtopic.status === 'pending' && '\u25CB'}
      {subtopic.status === 'error' && '\u2717'}
    </span>
    <span className="subtopic-title">{subtopic.title}</span>
    {(subtopic.status === 'complete' || subtopic.status === 'running') && (
      <span className="subtopic-stats">
        ({subtopic.sources} sources, {subtopic.facts} facts)
      </span>
    )}
  </div>
);

export const LightResearchProgress: React.FC<Props> = ({ progress }) => {
  if (!progress.isActive) return null;

  const isComplete = progress.phase === 'complete';
  const isFailed = progress.phase === 'failed';

  return (
    <div className="light-research-progress">
      <div className="progress-header">
        <h3>
          {isComplete ? 'Research Complete' : isFailed ? 'Research Failed' : 'Light Research in Progress'}
        </h3>
        <span className="progress-subtitle">
          {progress.message || `Researching ${progress.subtopics.length} subtopics`}
        </span>
      </div>

      {/* Phase indicators */}
      <div className="phase-row">
        {(['planning', 'researching', 'synthesizing'] as ResearchPhase[]).map(phase => (
          <PhaseIndicator
            key={phase}
            phase={phase}
            currentPhase={progress.phase}
            isComplete={isComplete}
          />
        ))}
      </div>

      {/* Subtopics list */}
      {progress.subtopics.length > 0 && (
        <div className="subtopics-list">
          <div className="subtopics-header">Subtopics:</div>
          {progress.subtopics.map(st => (
            <SubtopicRow key={st.id} subtopic={st} />
          ))}
        </div>
      )}

      {/* Totals */}
      <div className="progress-totals">
        <span>Total: {progress.sourcesFound} sources, {progress.factsExtracted} facts</span>
        <span>Progress: {progress.progressPercent}%</span>
      </div>

      {/* Progress bar */}
      <div className="progress-bar-container">
        <div
          className="progress-bar"
          style={{ width: `${progress.progressPercent}%` }}
        />
      </div>

      {/* Error message */}
      {isFailed && progress.error && (
        <div className="error-message">{progress.error}</div>
      )}
    </div>
  );
};

export default LightResearchProgress;
