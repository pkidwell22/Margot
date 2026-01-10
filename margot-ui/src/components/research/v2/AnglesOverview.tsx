/**
 * Angles Overview Component
 * Displays the 4 research angles identified by Margot
 */

import React from 'react';
import { AngleAssignment, getModelDisplayName } from './types';

interface AnglesOverviewProps {
  angles: AngleAssignment[];
  reasoning?: string;
}

export const AnglesOverview: React.FC<AnglesOverviewProps> = ({
  angles,
  reasoning
}) => {
  if (!angles.length) return null;

  return (
    <div className="angles-overview">
      <h3>Research Angles</h3>
      <p className="angles-intro">
        Margot identified {angles.length} angles for this research:
      </p>

      <div className="angles-list">
        {angles.map((angle, index) => (
          <div key={angle.angleId} className="angle-item">
            <span className="angle-number">{index + 1}.</span>
            <div className="angle-content">
              <span className="angle-title">{angle.title}</span>
              <span className="angle-model">
                ({getModelDisplayName(angle.assignedAgent)})
              </span>
            </div>
            {angle.description && (
              <p className="angle-description">{angle.description}</p>
            )}
          </div>
        ))}
      </div>

      {reasoning && (
        <div className="angles-reasoning">
          <details>
            <summary>Why these angles?</summary>
            <p>{reasoning}</p>
          </details>
        </div>
      )}
    </div>
  );
};
