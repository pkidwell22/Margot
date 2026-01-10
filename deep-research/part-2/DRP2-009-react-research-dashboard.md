# DRP2-009: React Research Dashboard

## Overview

Build the frontend React components for the deep research feature. The dashboard provides real-time visibility into research progress, discovered sources, extracted facts, and the final synthesized report.

## Estimated Time: 2.5 hours

## Dependencies: DRP2-008

## Design Philosophy

- **Real-time updates**: SSE streaming for live progress
- **Information density**: Show research happening in real-time
- **Apple glass aesthetic**: Consistent with Margot's design language
- **Progressive disclosure**: Summary → Details → Full report

## Component Architecture

```
DeepResearchDashboard/
├── DeepResearchTrigger.tsx      # Button/input to start research
├── ResearchProgress.tsx          # Overall progress display
├── AgentStatusGrid.tsx           # 4-agent status cards
├── SourcesFeed.tsx               # Live feed of discovered sources
├── FactsList.tsx                 # Extracted facts with confidence
├── KnowledgeGraphMini.tsx        # Entity relationship visualization
├── ResearchReport.tsx            # Final synthesized report
└── ResearchHistory.tsx           # Past research list
```

## Implementation

### File: `src/hooks/useDeepResearch.ts`

```typescript
import { useState, useCallback, useRef, useEffect } from 'react';

// Types
export interface ResearchProgress {
  state: ResearchState;
  progress_percent: number;
  current_agent?: string;
  message: string;
  sources_found: number;
  facts_extracted: number;
}

export type ResearchState = 
  | 'initializing'
  | 'exploring'
  | 'analyzing'
  | 'synthesizing'
  | 'specializing'
  | 'merging'
  | 'generating_report'
  | 'complete'
  | 'error';

export interface Source {
  url: string;
  title: string;
  domain: string;
  credibility: 'high' | 'medium' | 'low';
  agent: string;
  discovered_at: string;
}

export interface Fact {
  id: string;
  claim: string;
  confidence: number;
  source_url: string;
  agent: string;
  extracted_at: string;
}

export interface AgentStatus {
  agent: string;
  state: 'pending' | 'running' | 'complete' | 'error';
  sources_count: number;
  facts_count: number;
  execution_time?: number;
  error?: string;
}

export interface ResearchReport {
  title: string;
  executive_summary: string;
  sections: Array<{
    title: string;
    content: string;
  }>;
  key_findings: string[];
  sources: Source[];
  facts: Fact[];
  knowledge_graph: {
    entities: Array<{
      id: string;
      name: string;
      type: string;
    }>;
    relationships: Array<{
      source: string;
      target: string;
      type: string;
    }>;
  };
  execution_time_seconds: number;
}

export interface ResearchResult {
  research_id: string;
  sources_count: number;
  facts_count: number;
  total_time: number;
  report_ready: boolean;
}

interface UseDeepResearchOptions {
  onSource?: (source: Source) => void;
  onFact?: (fact: Fact) => void;
  onAgentComplete?: (status: AgentStatus) => void;
}

export function useDeepResearch(options: UseDeepResearchOptions = {}) {
  const [researchId, setResearchId] = useState<string | null>(null);
  const [isResearching, setIsResearching] = useState(false);
  const [progress, setProgress] = useState<ResearchProgress | null>(null);
  const [sources, setSources] = useState<Source[]>([]);
  const [facts, setFacts] = useState<Fact[]>([]);
  const [agentStatuses, setAgentStatuses] = useState<Record<string, AgentStatus>>({
    explorer: { agent: 'explorer', state: 'pending', sources_count: 0, facts_count: 0 },
    analyst: { agent: 'analyst', state: 'pending', sources_count: 0, facts_count: 0 },
    synthesizer: { agent: 'synthesizer', state: 'pending', sources_count: 0, facts_count: 0 },
    specialist: { agent: 'specialist', state: 'pending', sources_count: 0, facts_count: 0 },
  });
  const [result, setResult] = useState<ResearchResult | null>(null);
  const [report, setReport] = useState<ResearchReport | null>(null);
  const [error, setError] = useState<string | null>(null);
  
  const eventSourceRef = useRef<EventSource | null>(null);
  const { onSource, onFact, onAgentComplete } = options;
  
  // Reset state for new research
  const resetState = useCallback(() => {
    setSources([]);
    setFacts([]);
    setAgentStatuses({
      explorer: { agent: 'explorer', state: 'pending', sources_count: 0, facts_count: 0 },
      analyst: { agent: 'analyst', state: 'pending', sources_count: 0, facts_count: 0 },
      synthesizer: { agent: 'synthesizer', state: 'pending', sources_count: 0, facts_count: 0 },
      specialist: { agent: 'specialist', state: 'pending', sources_count: 0, facts_count: 0 },
    });
    setProgress(null);
    setResult(null);
    setReport(null);
    setError(null);
  }, []);
  
  // Start research
  const startResearch = useCallback(async (query: string, userId: string) => {
    resetState();
    setIsResearching(true);
    
    try {
      const response = await fetch('/api/research/start', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ query, user_id: userId }),
      });
      
      if (!response.ok) {
        const errData = await response.json();
        throw new Error(errData.detail || 'Failed to start research');
      }
      
      const { research_id, stream_url } = await response.json();
      setResearchId(research_id);
      
      // Connect to SSE stream
      const eventSource = new EventSource(stream_url);
      eventSourceRef.current = eventSource;
      
      // Progress updates
      eventSource.addEventListener('progress', (e) => {
        const data = JSON.parse(e.data) as ResearchProgress;
        setProgress(data);
        
        // Update current agent status to running
        if (data.current_agent) {
          setAgentStatuses(prev => ({
            ...prev,
            [data.current_agent!]: {
              ...prev[data.current_agent!],
              state: 'running',
            }
          }));
        }
      });
      
      // New source discovered
      eventSource.addEventListener('source', (e) => {
        const data = JSON.parse(e.data) as Source;
        setSources(prev => [...prev, { ...data, discovered_at: new Date().toISOString() }]);
        onSource?.(data);
      });
      
      // New fact extracted
      eventSource.addEventListener('fact', (e) => {
        const data = JSON.parse(e.data);
        const fact: Fact = {
          ...data,
          id: `fact-${Date.now()}-${Math.random().toString(36).slice(2, 9)}`,
          extracted_at: new Date().toISOString(),
        };
        setFacts(prev => [...prev, fact]);
        onFact?.(fact);
      });
      
      // Agent completed
      eventSource.addEventListener('agent_complete', (e) => {
        const data = JSON.parse(e.data) as AgentStatus;
        setAgentStatuses(prev => ({
          ...prev,
          [data.agent]: {
            ...data,
            state: data.success !== false ? 'complete' : 'error',
          }
        }));
        onAgentComplete?.(data);
      });
      
      // Report section streamed
      eventSource.addEventListener('report_section', (e) => {
        const data = JSON.parse(e.data);
        console.log('[RESEARCH] Report section:', data.title);
      });
      
      // Research complete
      eventSource.addEventListener('complete', (e) => {
        const data = JSON.parse(e.data) as ResearchResult;
        setResult(data);
        setIsResearching(false);
        eventSource.close();
        
        // Fetch full report
        if (data.report_ready) {
          fetchReport(research_id);
        }
      });
      
      // Error occurred
      eventSource.addEventListener('error', (e) => {
        try {
          const data = JSON.parse((e as MessageEvent).data);
          setError(data.message);
        } catch {
          setError('Connection error');
        }
        setIsResearching(false);
        eventSource.close();
      });
      
      // Stream ended
      eventSource.addEventListener('end', () => {
        eventSource.close();
        setIsResearching(false);
      });
      
      // Connection error
      eventSource.onerror = () => {
        if (eventSource.readyState === EventSource.CLOSED) {
          // Normal close, ignore
          return;
        }
        setError('Connection lost');
        setIsResearching(false);
        eventSource.close();
      };
      
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unknown error');
      setIsResearching(false);
    }
  }, [resetState, onSource, onFact, onAgentComplete]);
  
  // Fetch full report
  const fetchReport = useCallback(async (id: string) => {
    try {
      const response = await fetch(`/api/research/${id}/report`);
      if (response.ok) {
        const reportData = await response.json();
        setReport(reportData);
      }
    } catch (err) {
      console.error('Failed to fetch report:', err);
    }
  }, []);
  
  // Cancel research
  const cancelResearch = useCallback(async () => {
    if (eventSourceRef.current) {
      eventSourceRef.current.close();
      eventSourceRef.current = null;
    }
    
    if (researchId) {
      try {
        await fetch(`/api/research/${researchId}`, { method: 'DELETE' });
      } catch (err) {
        console.error('Failed to cancel research:', err);
      }
    }
    
    setIsResearching(false);
  }, [researchId]);
  
  // Cleanup on unmount
  useEffect(() => {
    return () => {
      if (eventSourceRef.current) {
        eventSourceRef.current.close();
      }
    };
  }, []);
  
  return {
    // Actions
    startResearch,
    cancelResearch,
    fetchReport,
    
    // State
    researchId,
    isResearching,
    progress,
    sources,
    facts,
    agentStatuses,
    result,
    report,
    error,
  };
}
```

### File: `src/components/research/DeepResearchTrigger.tsx`

```tsx
import React, { useState } from 'react';
import './research.css';

interface DeepResearchTriggerProps {
  onStart: (query: string) => void;
  isResearching: boolean;
  onCancel: () => void;
}

export const DeepResearchTrigger: React.FC<DeepResearchTriggerProps> = ({
  onStart,
  isResearching,
  onCancel,
}) => {
  const [query, setQuery] = useState('');
  const [isExpanded, setIsExpanded] = useState(false);
  
  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (query.trim().length >= 5) {
      onStart(query.trim());
    }
  };
  
  if (!isExpanded && !isResearching) {
    return (
      <button
        className="research-trigger-button"
        onClick={() => setIsExpanded(true)}
      >
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
          <circle cx="11" cy="11" r="8" />
          <line x1="21" y1="21" x2="16.65" y2="16.65" />
        </svg>
        Deep Research
      </button>
    );
  }
  
  return (
    <div className="research-trigger-expanded">
      <form onSubmit={handleSubmit}>
        <div className="research-input-wrapper">
          <textarea
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="What would you like to research? Be specific for better results..."
            className="research-query-input"
            rows={3}
            disabled={isResearching}
            autoFocus
          />
          <div className="research-input-footer">
            <span className="research-char-count">
              {query.length} / 1000
            </span>
            <div className="research-actions">
              {isResearching ? (
                <button
                  type="button"
                  onClick={onCancel}
                  className="research-cancel-button"
                >
                  Cancel
                </button>
              ) : (
                <>
                  <button
                    type="button"
                    onClick={() => setIsExpanded(false)}
                    className="research-close-button"
                  >
                    Close
                  </button>
                  <button
                    type="submit"
                    disabled={query.trim().length < 5}
                    className="research-start-button"
                  >
                    Start Research
                  </button>
                </>
              )}
            </div>
          </div>
        </div>
      </form>
    </div>
  );
};
```

### File: `src/components/research/AgentStatusGrid.tsx`

```tsx
import React from 'react';
import { AgentStatus } from '../../hooks/useDeepResearch';
import './research.css';

interface AgentStatusGridProps {
  statuses: Record<string, AgentStatus>;
}

const AGENT_INFO = {
  explorer: {
    name: 'Explorer',
    model: 'GLM-4.6',
    icon: '🔍',
    description: 'Broad discovery & entity mapping',
  },
  analyst: {
    name: 'Analyst',
    model: 'Gemini 2.5',
    icon: '🔬',
    description: 'Claim verification & credibility',
  },
  synthesizer: {
    name: 'Synthesizer',
    model: 'DeepSeek V3',
    icon: '🔗',
    description: 'Pattern recognition & themes',
  },
  specialist: {
    name: 'Specialist',
    model: 'MiniMax-M2',
    icon: '🎯',
    description: 'Technical depth & expertise',
  },
};

export const AgentStatusGrid: React.FC<AgentStatusGridProps> = ({ statuses }) => {
  return (
    <div className="agent-status-grid">
      {Object.entries(AGENT_INFO).map(([key, info]) => {
        const status = statuses[key];
        
        return (
          <div
            key={key}
            className={`agent-card agent-card-${status.state}`}
          >
            <div className="agent-card-header">
              <span className="agent-icon">{info.icon}</span>
              <div className="agent-title">
                <span className="agent-name">{info.name}</span>
                <span className="agent-model">{info.model}</span>
              </div>
              <div className={`agent-status-indicator status-${status.state}`}>
                {status.state === 'running' && (
                  <span className="status-spinner" />
                )}
                {status.state === 'complete' && '✓'}
                {status.state === 'error' && '✗'}
              </div>
            </div>
            
            <p className="agent-description">{info.description}</p>
            
            {(status.state === 'running' || status.state === 'complete') && (
              <div className="agent-stats">
                <div className="agent-stat">
                  <span className="stat-value">{status.sources_count}</span>
                  <span className="stat-label">Sources</span>
                </div>
                <div className="agent-stat">
                  <span className="stat-value">{status.facts_count}</span>
                  <span className="stat-label">Facts</span>
                </div>
                {status.execution_time && (
                  <div className="agent-stat">
                    <span className="stat-value">{status.execution_time.toFixed(1)}s</span>
                    <span className="stat-label">Time</span>
                  </div>
                )}
              </div>
            )}
            
            {status.error && (
              <div className="agent-error">{status.error}</div>
            )}
          </div>
        );
      })}
    </div>
  );
};
```

### File: `src/components/research/SourcesFeed.tsx`

```tsx
import React from 'react';
import { Source } from '../../hooks/useDeepResearch';
import './research.css';

interface SourcesFeedProps {
  sources: Source[];
  maxVisible?: number;
}

const CREDIBILITY_COLORS = {
  high: '#22c55e',
  medium: '#eab308',
  low: '#ef4444',
};

export const SourcesFeed: React.FC<SourcesFeedProps> = ({ 
  sources, 
  maxVisible = 10 
}) => {
  const visibleSources = sources.slice(-maxVisible).reverse();
  const hiddenCount = sources.length - maxVisible;
  
  if (sources.length === 0) {
    return (
      <div className="sources-feed sources-feed-empty">
        <p>Searching for sources...</p>
      </div>
    );
  }
  
  return (
    <div className="sources-feed">
      <div className="sources-header">
        <h3>Sources ({sources.length})</h3>
        {hiddenCount > 0 && (
          <span className="sources-more">+{hiddenCount} more</span>
        )}
      </div>
      
      <div className="sources-list">
        {visibleSources.map((source, index) => (
          <div
            key={`${source.url}-${index}`}
            className="source-item"
            style={{ animationDelay: `${index * 50}ms` }}
          >
            <div className="source-credibility">
              <span
                className="credibility-dot"
                style={{ backgroundColor: CREDIBILITY_COLORS[source.credibility] }}
                title={`Credibility: ${source.credibility}`}
              />
            </div>
            
            <div className="source-content">
              <a
                href={source.url}
                target="_blank"
                rel="noopener noreferrer"
                className="source-title"
              >
                {source.title || source.domain}
              </a>
              <div className="source-meta">
                <span className="source-domain">{source.domain}</span>
                <span className="source-agent">via {source.agent}</span>
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};
```

### File: `src/components/research/FactsList.tsx`

```tsx
import React, { useState } from 'react';
import { Fact } from '../../hooks/useDeepResearch';
import './research.css';

interface FactsListProps {
  facts: Fact[];
  maxVisible?: number;
}

export const FactsList: React.FC<FactsListProps> = ({ 
  facts, 
  maxVisible = 8 
}) => {
  const [expanded, setExpanded] = useState(false);
  
  const sortedFacts = [...facts].sort((a, b) => b.confidence - a.confidence);
  const visibleFacts = expanded ? sortedFacts : sortedFacts.slice(0, maxVisible);
  
  if (facts.length === 0) {
    return (
      <div className="facts-list facts-list-empty">
        <p>Extracting facts...</p>
      </div>
    );
  }
  
  return (
    <div className="facts-list">
      <div className="facts-header">
        <h3>Key Facts ({facts.length})</h3>
      </div>
      
      <div className="facts-items">
        {visibleFacts.map((fact) => (
          <div
            key={fact.id}
            className="fact-item"
          >
            <div className="fact-confidence">
              <div
                className="confidence-bar"
                style={{ width: `${fact.confidence * 100}%` }}
              />
              <span className="confidence-value">
                {Math.round(fact.confidence * 100)}%
              </span>
            </div>
            
            <p className="fact-claim">{fact.claim}</p>
            
            <div className="fact-meta">
              <span className="fact-agent">{fact.agent}</span>
              <a
                href={fact.source_url}
                target="_blank"
                rel="noopener noreferrer"
                className="fact-source-link"
              >
                Source
              </a>
            </div>
          </div>
        ))}
      </div>
      
      {facts.length > maxVisible && (
        <button
          onClick={() => setExpanded(!expanded)}
          className="facts-toggle"
        >
          {expanded ? 'Show less' : `Show ${facts.length - maxVisible} more`}
        </button>
      )}
    </div>
  );
};
```

### File: `src/components/research/ResearchProgress.tsx`

```tsx
import React from 'react';
import { ResearchProgress as Progress } from '../../hooks/useDeepResearch';
import './research.css';

interface ResearchProgressProps {
  progress: Progress | null;
  isResearching: boolean;
  error: string | null;
}

const STATE_LABELS: Record<string, string> = {
  initializing: 'Initializing research...',
  exploring: 'Exploring sources...',
  analyzing: 'Analyzing credibility...',
  synthesizing: 'Finding patterns...',
  specializing: 'Deep technical analysis...',
  merging: 'Merging findings...',
  generating_report: 'Generating report...',
  complete: 'Research complete!',
  error: 'Research failed',
};

export const ResearchProgressBar: React.FC<ResearchProgressProps> = ({
  progress,
  isResearching,
  error,
}) => {
  if (error) {
    return (
      <div className="research-progress research-progress-error">
        <div className="progress-content">
          <span className="progress-icon">⚠️</span>
          <span className="progress-message">{error}</span>
        </div>
      </div>
    );
  }
  
  if (!isResearching && !progress) {
    return null;
  }
  
  const percent = progress?.progress_percent || 0;
  const state = progress?.state || 'initializing';
  const message = progress?.message || STATE_LABELS[state] || 'Processing...';
  
  return (
    <div className="research-progress">
      <div className="progress-bar-container">
        <div
          className="progress-bar"
          style={{ width: `${percent}%` }}
        />
      </div>
      
      <div className="progress-content">
        <span className="progress-percent">{percent}%</span>
        <span className="progress-message">{message}</span>
        
        {progress && (
          <div className="progress-stats">
            <span>{progress.sources_found} sources</span>
            <span>•</span>
            <span>{progress.facts_extracted} facts</span>
          </div>
        )}
      </div>
    </div>
  );
};
```

### File: `src/components/research/ResearchReport.tsx`

```tsx
import React, { useState } from 'react';
import { ResearchReport } from '../../hooks/useDeepResearch';
import './research.css';

interface ResearchReportViewProps {
  report: ResearchReport;
}

export const ResearchReportView: React.FC<ResearchReportViewProps> = ({ report }) => {
  const [activeTab, setActiveTab] = useState<'summary' | 'full' | 'sources'>('summary');
  
  return (
    <div className="research-report">
      <div className="report-header">
        <h2 className="report-title">{report.title}</h2>
        <div className="report-meta">
          <span>{report.sources.length} sources</span>
          <span>•</span>
          <span>{report.facts.length} facts</span>
          <span>•</span>
          <span>{report.execution_time_seconds.toFixed(1)}s</span>
        </div>
      </div>
      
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
      </div>
      
      <div className="report-content">
        {activeTab === 'summary' && (
          <div className="report-summary">
            <div className="executive-summary">
              <h3>Executive Summary</h3>
              <p>{report.executive_summary}</p>
            </div>
            
            <div className="key-findings">
              <h3>Key Findings</h3>
              <ul>
                {report.key_findings.map((finding, i) => (
                  <li key={i}>{finding}</li>
                ))}
              </ul>
            </div>
          </div>
        )}
        
        {activeTab === 'full' && (
          <div className="report-full">
            {report.sections.map((section, i) => (
              <div key={i} className="report-section">
                <h3>{section.title}</h3>
                <div
                  className="section-content"
                  dangerouslySetInnerHTML={{ __html: section.content }}
                />
              </div>
            ))}
          </div>
        )}
        
        {activeTab === 'sources' && (
          <div className="report-sources">
            <div className="sources-by-credibility">
              {['high', 'medium', 'low'].map((cred) => {
                const filtered = report.sources.filter(s => s.credibility === cred);
                if (filtered.length === 0) return null;
                
                return (
                  <div key={cred} className="credibility-group">
                    <h4>{cred.charAt(0).toUpperCase() + cred.slice(1)} Credibility ({filtered.length})</h4>
                    <ul>
                      {filtered.map((source, i) => (
                        <li key={i}>
                          <a href={source.url} target="_blank" rel="noopener noreferrer">
                            {source.title}
                          </a>
                          <span className="source-domain">({source.domain})</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                );
              })}
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
```

### File: `src/components/research/DeepResearchDashboard.tsx`

```tsx
import React from 'react';
import { useDeepResearch } from '../../hooks/useDeepResearch';
import { useUserManager } from '../../utils/userManager';
import { DeepResearchTrigger } from './DeepResearchTrigger';
import { ResearchProgressBar } from './ResearchProgress';
import { AgentStatusGrid } from './AgentStatusGrid';
import { SourcesFeed } from './SourcesFeed';
import { FactsList } from './FactsList';
import { ResearchReportView } from './ResearchReport';
import './research.css';

export const DeepResearchDashboard: React.FC = () => {
  const { userId } = useUserManager();
  
  const {
    startResearch,
    cancelResearch,
    isResearching,
    progress,
    sources,
    facts,
    agentStatuses,
    report,
    error,
  } = useDeepResearch();
  
  const handleStart = (query: string) => {
    startResearch(query, userId);
  };
  
  // Show report if complete
  if (report) {
    return (
      <div className="deep-research-dashboard">
        <button
          className="new-research-button"
          onClick={() => window.location.reload()}
        >
          ← New Research
        </button>
        <ResearchReportView report={report} />
      </div>
    );
  }
  
  return (
    <div className="deep-research-dashboard">
      <DeepResearchTrigger
        onStart={handleStart}
        isResearching={isResearching}
        onCancel={cancelResearch}
      />
      
      {(isResearching || error) && (
        <>
          <ResearchProgressBar
            progress={progress}
            isResearching={isResearching}
            error={error}
          />
          
          <AgentStatusGrid statuses={agentStatuses} />
          
          <div className="research-feeds">
            <SourcesFeed sources={sources} />
            <FactsList facts={facts} />
          </div>
        </>
      )}
    </div>
  );
};

export default DeepResearchDashboard;
```

### File: `src/components/research/research.css`

```css
/* Deep Research Dashboard Styles */
/* Follows Margot's Apple glass aesthetic */

.deep-research-dashboard {
  max-width: 1200px;
  margin: 0 auto;
  padding: var(--space-lg);
}

/* Trigger Button & Input */
.research-trigger-button {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
  padding: var(--space-sm) var(--space-md);
  background: transparent;
  border: 1px solid rgba(255, 255, 255, 0.2);
  border-radius: var(--radius-lg);
  color: var(--text-primary);
  font-size: 0.9rem;
  cursor: pointer;
  transition: all 150ms ease;
}

.research-trigger-button:hover {
  background: rgba(255, 255, 255, 0.05);
  border-color: rgba(255, 255, 255, 0.3);
}

.research-trigger-expanded {
  background: rgba(255, 255, 255, 0.02);
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: var(--radius-lg);
  padding: var(--space-md);
}

.research-query-input {
  width: 100%;
  padding: var(--space-md);
  background: transparent;
  border: 1px solid rgba(255, 255, 255, 0.2);
  border-radius: var(--radius-md);
  color: var(--text-primary);
  font-size: 1rem;
  font-family: inherit;
  resize: none;
}

.research-query-input:focus {
  outline: none;
  border-color: rgba(255, 255, 255, 0.4);
}

.research-input-footer {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-top: var(--space-sm);
}

.research-char-count {
  font-size: 0.75rem;
  color: var(--text-secondary);
}

.research-actions {
  display: flex;
  gap: var(--space-sm);
}

.research-start-button {
  padding: var(--space-sm) var(--space-md);
  background: white;
  border: none;
  border-radius: var(--radius-md);
  color: black;
  font-weight: 500;
  cursor: pointer;
}

.research-start-button:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.research-close-button,
.research-cancel-button {
  padding: var(--space-sm) var(--space-md);
  background: transparent;
  border: 1px solid rgba(255, 255, 255, 0.2);
  border-radius: var(--radius-md);
  color: var(--text-primary);
  cursor: pointer;
}

.research-cancel-button {
  border-color: #ef4444;
  color: #ef4444;
}

/* Progress Bar */
.research-progress {
  margin: var(--space-lg) 0;
}

.progress-bar-container {
  height: 4px;
  background: rgba(255, 255, 255, 0.1);
  border-radius: 2px;
  overflow: hidden;
}

.progress-bar {
  height: 100%;
  background: linear-gradient(90deg, #3b82f6, #8b5cf6);
  border-radius: 2px;
  transition: width 300ms ease;
}

.progress-content {
  display: flex;
  align-items: center;
  gap: var(--space-md);
  margin-top: var(--space-sm);
}

.progress-percent {
  font-weight: 600;
  font-size: 0.875rem;
  color: var(--text-primary);
}

.progress-message {
  color: var(--text-secondary);
  font-size: 0.875rem;
}

.progress-stats {
  margin-left: auto;
  display: flex;
  gap: var(--space-sm);
  font-size: 0.75rem;
  color: var(--text-secondary);
}

.research-progress-error .progress-content {
  color: #ef4444;
}

/* Agent Status Grid */
.agent-status-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: var(--space-md);
  margin: var(--space-lg) 0;
}

@media (max-width: 900px) {
  .agent-status-grid {
    grid-template-columns: repeat(2, 1fr);
  }
}

@media (max-width: 500px) {
  .agent-status-grid {
    grid-template-columns: 1fr;
  }
}

.agent-card {
  background: rgba(255, 255, 255, 0.02);
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: var(--radius-lg);
  padding: var(--space-md);
  transition: all 200ms ease;
}

.agent-card-running {
  border-color: #3b82f6;
  background: rgba(59, 130, 246, 0.05);
}

.agent-card-complete {
  border-color: #22c55e;
}

.agent-card-error {
  border-color: #ef4444;
}

.agent-card-header {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
  margin-bottom: var(--space-sm);
}

.agent-icon {
  font-size: 1.5rem;
}

.agent-title {
  flex: 1;
}

.agent-name {
  display: block;
  font-weight: 600;
  font-size: 0.875rem;
}

.agent-model {
  font-size: 0.75rem;
  color: var(--text-secondary);
}

.agent-status-indicator {
  width: 24px;
  height: 24px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 50%;
  font-size: 0.75rem;
}

.status-pending {
  background: rgba(255, 255, 255, 0.1);
  color: var(--text-secondary);
}

.status-running {
  background: rgba(59, 130, 246, 0.2);
  color: #3b82f6;
}

.status-complete {
  background: rgba(34, 197, 94, 0.2);
  color: #22c55e;
}

.status-error {
  background: rgba(239, 68, 68, 0.2);
  color: #ef4444;
}

.status-spinner {
  width: 12px;
  height: 12px;
  border: 2px solid transparent;
  border-top-color: currentColor;
  border-radius: 50%;
  animation: spin 1s linear infinite;
}

@keyframes spin {
  to { transform: rotate(360deg); }
}

.agent-description {
  font-size: 0.75rem;
  color: var(--text-secondary);
  margin: 0 0 var(--space-sm);
}

.agent-stats {
  display: flex;
  gap: var(--space-md);
  padding-top: var(--space-sm);
  border-top: 1px solid rgba(255, 255, 255, 0.05);
}

.agent-stat {
  text-align: center;
}

.stat-value {
  display: block;
  font-weight: 600;
  font-size: 1rem;
}

.stat-label {
  font-size: 0.625rem;
  color: var(--text-secondary);
  text-transform: uppercase;
}

.agent-error {
  margin-top: var(--space-sm);
  padding: var(--space-xs) var(--space-sm);
  background: rgba(239, 68, 68, 0.1);
  border-radius: var(--radius-sm);
  font-size: 0.75rem;
  color: #ef4444;
}

/* Research Feeds */
.research-feeds {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: var(--space-lg);
  margin-top: var(--space-lg);
}

@media (max-width: 768px) {
  .research-feeds {
    grid-template-columns: 1fr;
  }
}

/* Sources Feed */
.sources-feed,
.facts-list {
  background: rgba(255, 255, 255, 0.02);
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: var(--radius-lg);
  padding: var(--space-md);
}

.sources-header,
.facts-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: var(--space-md);
}

.sources-header h3,
.facts-header h3 {
  font-size: 0.875rem;
  font-weight: 600;
  margin: 0;
}

.sources-more {
  font-size: 0.75rem;
  color: var(--text-secondary);
}

.sources-list {
  display: flex;
  flex-direction: column;
  gap: var(--space-xs);
  max-height: 300px;
  overflow-y: auto;
}

.source-item {
  display: flex;
  gap: var(--space-sm);
  padding: var(--space-xs) 0;
  animation: slideIn 200ms ease;
}

@keyframes slideIn {
  from {
    opacity: 0;
    transform: translateY(-10px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

.credibility-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex-shrink: 0;
  margin-top: 6px;
}

.source-content {
  flex: 1;
  min-width: 0;
}

.source-title {
  display: block;
  font-size: 0.8125rem;
  color: var(--text-primary);
  text-decoration: none;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.source-title:hover {
  text-decoration: underline;
}

.source-meta {
  display: flex;
  gap: var(--space-sm);
  font-size: 0.6875rem;
  color: var(--text-secondary);
}

/* Facts List */
.facts-items {
  display: flex;
  flex-direction: column;
  gap: var(--space-sm);
  max-height: 400px;
  overflow-y: auto;
}

.fact-item {
  padding: var(--space-sm);
  background: rgba(255, 255, 255, 0.02);
  border-radius: var(--radius-sm);
}

.fact-confidence {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
  margin-bottom: var(--space-xs);
}

.confidence-bar {
  height: 4px;
  background: linear-gradient(90deg, #22c55e, #eab308, #ef4444);
  border-radius: 2px;
  flex: 1;
}

.confidence-value {
  font-size: 0.6875rem;
  font-weight: 600;
  color: var(--text-secondary);
}

.fact-claim {
  font-size: 0.8125rem;
  margin: 0 0 var(--space-xs);
  line-height: 1.4;
}

.fact-meta {
  display: flex;
  gap: var(--space-sm);
  font-size: 0.6875rem;
  color: var(--text-secondary);
}

.fact-source-link {
  color: #3b82f6;
  text-decoration: none;
}

.fact-source-link:hover {
  text-decoration: underline;
}

.facts-toggle {
  width: 100%;
  margin-top: var(--space-sm);
  padding: var(--space-xs);
  background: transparent;
  border: 1px dashed rgba(255, 255, 255, 0.2);
  border-radius: var(--radius-sm);
  color: var(--text-secondary);
  font-size: 0.75rem;
  cursor: pointer;
}

.facts-toggle:hover {
  border-color: rgba(255, 255, 255, 0.3);
  color: var(--text-primary);
}

/* Research Report */
.research-report {
  background: rgba(255, 255, 255, 0.02);
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: var(--radius-lg);
}

.report-header {
  padding: var(--space-lg);
  border-bottom: 1px solid rgba(255, 255, 255, 0.1);
}

.report-title {
  margin: 0 0 var(--space-sm);
  font-size: 1.5rem;
}

.report-meta {
  display: flex;
  gap: var(--space-sm);
  font-size: 0.875rem;
  color: var(--text-secondary);
}

.report-tabs {
  display: flex;
  border-bottom: 1px solid rgba(255, 255, 255, 0.1);
}

.report-tab {
  padding: var(--space-md) var(--space-lg);
  background: transparent;
  border: none;
  color: var(--text-secondary);
  font-size: 0.875rem;
  cursor: pointer;
  border-bottom: 2px solid transparent;
  margin-bottom: -1px;
}

.report-tab:hover {
  color: var(--text-primary);
}

.report-tab.active {
  color: var(--text-primary);
  border-bottom-color: white;
}

.report-content {
  padding: var(--space-lg);
}

.executive-summary,
.key-findings {
  margin-bottom: var(--space-lg);
}

.executive-summary h3,
.key-findings h3,
.report-section h3 {
  font-size: 1rem;
  margin: 0 0 var(--space-sm);
}

.executive-summary p {
  line-height: 1.6;
  color: var(--text-secondary);
}

.key-findings ul {
  margin: 0;
  padding-left: var(--space-lg);
}

.key-findings li {
  margin-bottom: var(--space-xs);
  line-height: 1.5;
}

.report-section {
  margin-bottom: var(--space-lg);
  padding-bottom: var(--space-lg);
  border-bottom: 1px solid rgba(255, 255, 255, 0.05);
}

.section-content {
  line-height: 1.6;
  color: var(--text-secondary);
}

.credibility-group {
  margin-bottom: var(--space-md);
}

.credibility-group h4 {
  font-size: 0.875rem;
  margin: 0 0 var(--space-sm);
}

.credibility-group ul {
  margin: 0;
  padding-left: var(--space-lg);
}

.credibility-group li {
  margin-bottom: var(--space-xs);
}

.credibility-group a {
  color: #3b82f6;
  text-decoration: none;
}

.credibility-group a:hover {
  text-decoration: underline;
}

.source-domain {
  color: var(--text-secondary);
  font-size: 0.75rem;
  margin-left: var(--space-xs);
}

.new-research-button {
  margin-bottom: var(--space-lg);
  padding: var(--space-sm) var(--space-md);
  background: transparent;
  border: 1px solid rgba(255, 255, 255, 0.2);
  border-radius: var(--radius-md);
  color: var(--text-primary);
  cursor: pointer;
}

.new-research-button:hover {
  background: rgba(255, 255, 255, 0.05);
}

/* Empty States */
.sources-feed-empty,
.facts-list-empty {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 100px;
  color: var(--text-secondary);
  font-size: 0.875rem;
}
```

## Integration with Chat

The Deep Research feature can be accessed from:

1. **Dedicated page**: `/research` route with full dashboard
2. **Chat integration**: Via tool delegation from Grok (future ticket)
3. **Menu item**: In the `+` menu alongside other features

## Acceptance Criteria

- [ ] useDeepResearch hook manages all state
- [ ] DeepResearchTrigger handles query input
- [ ] AgentStatusGrid shows 4 agent cards with live status
- [ ] SourcesFeed displays sources as they're found
- [ ] FactsList shows extracted facts with confidence
- [ ] ResearchProgressBar tracks overall progress
- [ ] ResearchReportView displays final report with tabs
- [ ] SSE events update UI in real-time
- [ ] Error states handled gracefully
- [ ] Responsive design works on mobile
- [ ] Animations smooth at 60fps
- [ ] Consistent with Margot's design language

## Testing

```typescript
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { DeepResearchDashboard } from './DeepResearchDashboard';

describe('DeepResearchDashboard', () => {
  it('renders trigger button initially', () => {
    render(<DeepResearchDashboard />);
    expect(screen.getByText('Deep Research')).toBeInTheDocument();
  });
  
  it('expands to show input on click', async () => {
    render(<DeepResearchDashboard />);
    await userEvent.click(screen.getByText('Deep Research'));
    expect(screen.getByPlaceholderText(/what would you like to research/i)).toBeInTheDocument();
  });
  
  it('shows agent grid during research', async () => {
    // Mock SSE and test agent status updates
  });
  
  it('displays report when complete', async () => {
    // Mock completed research and verify report display
  });
});
```

## Notes

- Uses same design tokens as main Margot UI
- SSE for real-time updates (no polling)
- Progressive enhancement for slow connections
- Accessible with keyboard navigation
- Report can be copied/exported (future enhancement)
