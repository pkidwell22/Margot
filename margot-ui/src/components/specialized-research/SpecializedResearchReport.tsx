/**
 * Specialized Research Report - Final synthesized report display
 */

import React, { useState } from 'react';
import { SpecializedResearchReport as Report } from '../../hooks/useSpecializedResearch';
import { AgentOutputsCollapsible } from './AgentOutputsCollapsible';

interface SpecializedResearchReportProps {
  report: Report;
}

type TabType = 'summary' | 'full' | 'sources' | 'entities';

const CREDIBILITY_COLORS = {
  high: '#22c55e',
  medium: '#eab308',
  low: '#ef4444',
};

export const SpecializedResearchReport: React.FC<SpecializedResearchReportProps> = ({
  report
}) => {
  const [activeTab, setActiveTab] = useState<TabType>('summary');

  return (
    <div className="research-report">
      <div className="report-header">
        <h2 className="report-title">{report.query}</h2>
        <div className="report-meta">
          <span>{report.sources.length} sources</span>
          <span className="meta-divider">•</span>
          <span>{report.facts.length} facts</span>
          <span className="meta-divider">•</span>
          <span>{report.entities.length} entities</span>
          <span className="meta-divider">•</span>
          <span>{report.execution_time_seconds.toFixed(1)}s</span>
        </div>
      </div>

      {/* Collapsible Agent Outputs - shows raw output from each of the 4 agents */}
      <AgentOutputsCollapsible agentOutputs={report.agent_outputs} />

      <div className="report-tabs">
        <button
          className={`report-tab ${activeTab === 'summary' ? 'active' : ''}`}
          onClick={() => setActiveTab('summary')}
        >
          Summary
        </button>
        <button
          className={`report-tab ${activeTab === 'full' ? 'active' : ''}`}
          onClick={() => setActiveTab('full')}
        >
          Full Report
        </button>
        <button
          className={`report-tab ${activeTab === 'sources' ? 'active' : ''}`}
          onClick={() => setActiveTab('sources')}
        >
          Sources
        </button>
        <button
          className={`report-tab ${activeTab === 'entities' ? 'active' : ''}`}
          onClick={() => setActiveTab('entities')}
        >
          Entities
        </button>
      </div>

      <div className="report-content">
        {activeTab === 'summary' && (
          <div className="report-summary">
            <div className="executive-summary">
              <h3>Executive Summary</h3>
              <p>{report.summary}</p>
            </div>

            {report.contradictions.length > 0 && (
              <div className="contradictions-section">
                <h3>Contradictions Found</h3>
                <ul>
                  {report.contradictions.map((item, i) => (
                    <li key={i} className="contradiction-item">{item}</li>
                  ))}
                </ul>
              </div>
            )}

            {report.gaps.length > 0 && (
              <div className="gaps-section">
                <h3>Information Gaps</h3>
                <ul>
                  {report.gaps.map((item, i) => (
                    <li key={i} className="gap-item">{item}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}

        {activeTab === 'full' && (
          <div className="report-full">
            {report.sections.map((section, i) => (
              <div key={i} className="report-section">
                <h3>{section.title}</h3>
                <div className="section-content">
                  {section.content.split('\n').map((paragraph, j) => (
                    paragraph.trim() && <p key={j}>{paragraph}</p>
                  ))}
                </div>
                {section.key_facts && section.key_facts.length > 0 && (
                  <div className="section-facts">
                    <h4>Key Facts</h4>
                    <ul>
                      {section.key_facts.map((fact, k) => (
                        <li key={k}>{fact}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}

        {activeTab === 'sources' && (
          <div className="report-sources">
            {['high', 'medium', 'low'].map((credLevel) => {
              const filtered = report.sources.filter(s => s.credibility === credLevel);
              if (filtered.length === 0) return null;

              return (
                <div key={credLevel} className="credibility-group">
                  <h4>
                    <span
                      className="credibility-indicator"
                      style={{ backgroundColor: CREDIBILITY_COLORS[credLevel as keyof typeof CREDIBILITY_COLORS] }}
                    />
                    {credLevel.charAt(0).toUpperCase() + credLevel.slice(1)} Credibility ({filtered.length})
                  </h4>
                  <ul>
                    {filtered.map((source, i) => (
                      <li key={i}>
                        <a href={source.url} target="_blank" rel="noopener noreferrer">
                          {source.title}
                        </a>
                        <span className="source-domain">({source.domain})</span>
                        {source.type !== 'web' && (
                          <span className="source-type">{source.type}</span>
                        )}
                      </li>
                    ))}
                  </ul>
                </div>
              );
            })}
          </div>
        )}

        {activeTab === 'entities' && (
          <div className="report-entities">
            {['person', 'org', 'product', 'technology', 'concept', 'event'].map((entityType) => {
              const filtered = report.entities.filter(e => e.type === entityType);
              if (filtered.length === 0) return null;

              return (
                <div key={entityType} className="entity-group">
                  <h4>{entityType.charAt(0).toUpperCase() + entityType.slice(1)}s ({filtered.length})</h4>
                  <div className="entity-cards">
                    {filtered.map((entity, i) => (
                      <div key={i} className="entity-card">
                        <span className="entity-name">{entity.name}</span>
                        <p className="entity-description">{entity.description}</p>
                        <span className="entity-mentions">{entity.mentions} mentions</span>
                      </div>
                    ))}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
};
