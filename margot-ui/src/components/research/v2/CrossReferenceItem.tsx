/**
 * Cross Reference Item Component
 * Displays a single cross-reference connection between agents
 */

import React from 'react';
import { CrossReference, CONNECTION_TYPE_COLORS } from './types';

interface CrossReferenceItemProps {
  crossRef: CrossReference;
}

export const CrossReferenceItem: React.FC<CrossReferenceItemProps> = ({
  crossRef
}) => {
  const color = CONNECTION_TYPE_COLORS[crossRef.connectionType];

  return (
    <div className="cross-reference-item">
      <div className="cr-header">
        <span className="cr-arrow">→</span>
        <span className="cr-target">
          Agent {crossRef.otherAgentId}: {crossRef.otherAngleTitle}
        </span>
        <span
          className={`cr-type cr-type-${crossRef.connectionType}`}
          style={{ color }}
        >
          {crossRef.connectionType}
        </span>
      </div>
      <p className="cr-description">{crossRef.description}</p>
      {crossRef.additionalEvidence && (
        <p className="cr-evidence">
          <em>Evidence: {crossRef.additionalEvidence}</em>
        </p>
      )}
      {crossRef.searchQuery && (
        <p className="cr-search">
          <small>Search: "{crossRef.searchQuery}"</small>
        </p>
      )}
    </div>
  );
};
