# DR-006: React Research Dashboard

## Overview

Create the React frontend for the deep research feature. This includes a real-time dashboard showing research progress, perspective cards, source feeds, and the final report. The visual progress is what makes this impressive.

## Estimated Time: 2 hours

## Dependencies
- DR-004: Parallel Orchestration (for SSE event structure)

## Key Design Principles

1. **Real-time updates**: Show progress as it happens
2. **Visual feedback**: Users should see something happening at all times
3. **Professional output**: The final report should look impressive
4. **Consistent theme**: Match Margot's existing black/white aesthetic

## Files to Create

### 1. `src/hooks/useDeepResearch.ts`

```typescript
/**
 * Hook for managing deep research state and SSE connection
 */

import { useState, useCallback, useRef } from 'react';

// Types
export interface Perspective {
  id: string;
  type: string;
  name: string;
  description: string;
  key_questions: string[];
  suggested_sources: string[];
  priority: number;
}

export interface Source {
  id: string;
  title: string;
  domain: string;
  url?: string;
  relevance: number;
}

export interface Finding {
  id: string;
  content: string;
  confidence: 'high' | 'medium' | 'low' | 'unverified';
  source_count: number;
}

export interface SubagentStatus {
  id: string;
  perspective: string;
  status: 'pending' | 'searching' | 'evaluating' | 'extracting' | 'iterating' | 'complete' | 'failed';
  iteration: number;
  sources_count: number;
  findings_count: number;
  coverage: number;
}

export interface ReportSection {
  id: string;
  title: string;
  content: string;
  order: number;
}

export interface Citation {
  id: string;
  claim: string;
  source_title: string;
  verified: boolean;
}

export interface ResearchState {
  id: string;
  phase: string;
  progress: number;
  message: string;
  perspectives: Perspective[];
  subagents: Map<string, SubagentStatus>;
  sources: Source[];
  findings: Finding[];
  reportSections: ReportSection[];
  citations: Citation[];
  finalReport: string | null;
  error: string | null;
  isComplete: boolean;
  duration: number;
}

export interface ResearchOptions {
  maxPerspectives?: number;
  maxSourcesPerPerspective?: number;
  includeDrive?: boolean;
  includeGmail?: boolean;
  includeMemory?: boolean;
}

const initialState: ResearchState = {
  id: '',
  phase: 'idle',
  progress: 0,
  message: '',
  perspectives: [],
  subagents: new Map(),
  sources: [],
  findings: [],
  reportSections: [],
  citations: [],
  finalReport: null,
  error: null,
  isComplete: false,
  duration: 0
};

export function useDeepResearch() {
  const [state, setState] = useState<ResearchState>(initialState);
  const [isResearching, setIsResearching] = useState(false);
  const eventSourceRef = useRef<EventSource | null>(null);
  const startTimeRef = useRef<number>(0);

  const startResearch = useCallback(async (
    query: string,
    userId: string,
    options: ResearchOptions = {}
  ) => {
    // Reset state
    setState(initialState);
    setIsResearching(true);
    startTimeRef.current = Date.now();

    // Close any existing connection
    if (eventSourceRef.current) {
      eventSourceRef.current.close();
    }

    try {
      // Start research with POST request
      const response = await fetch('/api/research/start', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          query,
          user_id: userId,
          options: {
            max_perspectives: options.maxPerspectives ?? 4,
            max_sources_per_perspective: options.maxSourcesPerPerspective ?? 15,
            include_drive: options.includeDrive ?? false,
            include_gmail: options.includeGmail ?? false,
            include_memory: options.includeMemory ?? true,
          }
        })
      });

      if (!response.ok) {
        throw new Error(`Research failed: ${response.statusText}`);
      }

      // Process SSE stream
      const reader = response.body?.getReader();
      const decoder = new TextDecoder();

      if (!reader) {
        throw new Error('No response body');
      }

      let buffer = '';

      while (true) {
        const { done, value } = await reader.read();
        
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        
        // Process complete events
        const events = buffer.split('\n\n');
        buffer = events.pop() || ''; // Keep incomplete event in buffer

        for (const event of events) {
          if (event.trim()) {
            processEvent(event);
          }
        }
      }

    } catch (error) {
      setState(prev => ({
        ...prev,
        error: error instanceof Error ? error.message : 'Unknown error',
        phase: 'failed'
      }));
    } finally {
      setIsResearching(false);
    }
  }, []);

  const processEvent = useCallback((eventText: string) => {
    try {
      // Parse SSE format
      const lines = eventText.split('\n');
      let eventType = '';
      let data = '';

      for (const line of lines) {
        if (line.startsWith('event:')) {
          eventType = line.slice(6).trim();
        } else if (line.startsWith('data:')) {
          data = line.slice(5).trim();
        }
      }

      if (!data) return;

      const parsed = JSON.parse(data);
      
      setState(prev => {
        const newState = { ...prev };
        newState.id = parsed.research_id || prev.id;
        newState.phase = parsed.phase || prev.phase;
        newState.progress = parsed.progress_percent ?? prev.progress;
        newState.duration = (Date.now() - startTimeRef.current) / 1000;

        switch (eventType) {
          case 'phase_change':
            newState.message = parsed.data?.message || '';
            break;

          case 'perspective_discovered':
            if (parsed.data?.perspective) {
              newState.perspectives = [...prev.perspectives, parsed.data.perspective];
            }
            break;

          case 'subagent_started':
            if (parsed.data?.subagent_id) {
              const newSubagents = new Map(prev.subagents);
              newSubagents.set(parsed.data.subagent_id, {
                id: parsed.data.subagent_id,
                perspective: parsed.data.perspective,
                status: 'searching',
                iteration: 0,
                sources_count: 0,
                findings_count: 0,
                coverage: 0
              });
              newState.subagents = newSubagents;
            }
            break;

          case 'subagent_update':
          case 'subagent_complete':
            if (parsed.data?.subagent_id) {
              const newSubagents = new Map(prev.subagents);
              const existing = newSubagents.get(parsed.data.subagent_id);
              newSubagents.set(parsed.data.subagent_id, {
                ...existing,
                id: parsed.data.subagent_id,
                perspective: parsed.data.perspective || existing?.perspective || '',
                status: eventType === 'subagent_complete' ? 'complete' : 'searching',
                iteration: parsed.data.iteration ?? existing?.iteration ?? 0,
                sources_count: parsed.data.sources_count ?? existing?.sources_count ?? 0,
                findings_count: parsed.data.findings_count ?? existing?.findings_count ?? 0,
                coverage: parsed.data.coverage ?? existing?.coverage ?? 0
              });
              newState.subagents = newSubagents;
            }
            break;

          case 'source_found':
            if (parsed.data?.source) {
              newState.sources = [...prev.sources, parsed.data.source];
            }
            break;

          case 'fact_extracted':
            if (parsed.data?.finding) {
              newState.findings = [...prev.findings, parsed.data.finding];
            }
            break;

          case 'report_section':
            if (parsed.data?.section) {
              newState.reportSections = [...prev.reportSections, parsed.data.section];
            }
            break;

          case 'citation_added':
            if (parsed.data?.citation) {
              newState.citations = [...prev.citations, parsed.data.citation];
            }
            break;

          case 'complete':
            newState.isComplete = true;
            newState.finalReport = parsed.data?.report || null;
            newState.message = 'Research complete';
            break;

          case 'error':
            newState.error = parsed.data?.error || 'Unknown error';
            break;
        }

        return newState;
      });

    } catch (error) {
      console.error('[useDeepResearch] Failed to process event:', error);
    }
  }, []);

  const cancelResearch = useCallback(() => {
    if (eventSourceRef.current) {
      eventSourceRef.current.close();
      eventSourceRef.current = null;
    }
    setIsResearching(false);
    setState(prev => ({
      ...prev,
      phase: 'cancelled',
      message: 'Research cancelled'
    }));
  }, []);

  const reset = useCallback(() => {
    setState(initialState);
    setIsResearching(false);
  }, []);

  return {
    state,
    isResearching,
    startResearch,
    cancelResearch,
    reset
  };
}
```

### 2. `src/components/research/DeepResearchDashboard.tsx`

```tsx
/**
 * Main Deep Research Dashboard
 * Shows research progress and results
 */

import React, { useState } from 'react';
import { useDeepResearch, ResearchOptions } from '../../hooks/useDeepResearch';
import { PhaseProgress } from './PhaseProgress';
import { PerspectiveCard } from './PerspectiveCard';
import { SourcesFeed } from './SourcesFeed';
import { FactsList } from './FactsList';
import { ResearchReport } from './ResearchReport';
import './DeepResearch.css';

interface DeepResearchDashboardProps {
  userId: string;
  onClose?: () => void;
}

export const DeepResearchDashboard: React.FC<DeepResearchDashboardProps> = ({
  userId,
  onClose
}) => {
  const { state, isResearching, startResearch, cancelResearch, reset } = useDeepResearch();
  const [query, setQuery] = useState('');
  const [options, setOptions] = useState<ResearchOptions>({
    maxPerspectives: 4,
    includeMemory: true,
    includeDrive: false,
    includeGmail: false
  });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (query.trim() && !isResearching) {
      startResearch(query.trim(), userId, options);
    }
  };

  const handleNewResearch = () => {
    reset();
    setQuery('');
  };

  // Show report if complete
  if (state.isComplete && state.finalReport) {
    return (
      <div className="deep-research-dashboard">
        <div className="research-header">
          <h2>Research Complete</h2>
          <div className="research-actions">
            <button onClick={handleNewResearch} className="research-button secondary">
              New Research
            </button>
            {onClose && (
              <button onClick={onClose} className="research-button">
                Close
              </button>
            )}
          </div>
        </div>
        
        <div className="research-stats">
          <span>{state.sources.length} sources</span>
          <span>•</span>
          <span>{state.findings.length} findings</span>
          <span>•</span>
          <span>{state.perspectives.length} perspectives</span>
          <span>•</span>
          <span>{state.duration.toFixed(1)}s</span>
        </div>
        
        <ResearchReport 
          report={state.finalReport}
          citations={state.citations}
        />
      </div>
    );
  }

  return (
    <div className="deep-research-dashboard">
      {/* Header */}
      <div className="research-header">
        <h2>Deep Research</h2>
        {onClose && !isResearching && (
          <button onClick={onClose} className="research-close-button">×</button>
        )}
      </div>

      {/* Query Input */}
      {!isResearching && state.phase === 'idle' && (
        <form onSubmit={handleSubmit} className="research-form">
          <div className="research-input-container">
            <textarea
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="What would you like to research? Be specific for best results..."
              className="research-input"
              rows={3}
            />
          </div>
          
          <div className="research-options">
            <label className="research-option">
              <input
                type="checkbox"
                checked={options.includeMemory}
                onChange={(e) => setOptions({ ...options, includeMemory: e.target.checked })}
              />
              Include past conversations
            </label>
            <label className="research-option">
              <input
                type="checkbox"
                checked={options.includeDrive}
                onChange={(e) => setOptions({ ...options, includeDrive: e.target.checked })}
              />
              Search Google Drive
            </label>
            <label className="research-option">
              <input
                type="checkbox"
                checked={options.includeGmail}
                onChange={(e) => setOptions({ ...options, includeGmail: e.target.checked })}
              />
              Search Gmail
            </label>
          </div>

          <button 
            type="submit" 
            className="research-submit-button"
            disabled={!query.trim()}
          >
            Start Deep Research
          </button>
        </form>
      )}

      {/* Progress Dashboard */}
      {(isResearching || state.phase !== 'idle') && !state.isComplete && (
        <div className="research-progress-dashboard">
          {/* Phase Progress */}
          <PhaseProgress 
            phase={state.phase}
            progress={state.progress}
            message={state.message}
          />

          {/* Cancel Button */}
          {isResearching && (
            <button onClick={cancelResearch} className="research-cancel-button">
              Cancel Research
            </button>
          )}

          {/* Perspectives Grid */}
          {state.perspectives.length > 0 && (
            <div className="perspectives-section">
              <h3>Research Perspectives</h3>
              <div className="perspectives-grid">
                {state.perspectives.map((perspective) => {
                  const subagent = Array.from(state.subagents.values())
                    .find(s => s.perspective === perspective.name);
                  
                  return (
                    <PerspectiveCard
                      key={perspective.id}
                      perspective={perspective}
                      status={subagent}
                    />
                  );
                })}
              </div>
            </div>
          )}

          {/* Live Feeds */}
          <div className="research-feeds">
            {/* Sources */}
            {state.sources.length > 0 && (
              <div className="feed-section">
                <h3>Sources ({state.sources.length})</h3>
                <SourcesFeed sources={state.sources} />
              </div>
            )}

            {/* Findings */}
            {state.findings.length > 0 && (
              <div className="feed-section">
                <h3>Key Findings ({state.findings.length})</h3>
                <FactsList findings={state.findings} />
              </div>
            )}
          </div>

          {/* Error Display */}
          {state.error && (
            <div className="research-error">
              <p>Error: {state.error}</p>
              <button onClick={handleNewResearch} className="research-button">
                Try Again
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
```

### 3. `src/components/research/PhaseProgress.tsx`

```tsx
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
```

### 4. `src/components/research/PerspectiveCard.tsx`

```tsx
/**
 * Perspective Card
 * Shows a research perspective with its subagent status
 */

import React from 'react';
import { Perspective, SubagentStatus } from '../../hooks/useDeepResearch';

interface PerspectiveCardProps {
  perspective: Perspective;
  status?: SubagentStatus;
}

const STATUS_LABELS: Record<string, string> = {
  pending: 'Waiting...',
  searching: 'Searching...',
  evaluating: 'Evaluating...',
  extracting: 'Extracting...',
  iterating: 'Refining...',
  complete: 'Complete',
  failed: 'Failed'
};

export const PerspectiveCard: React.FC<PerspectiveCardProps> = ({
  perspective,
  status
}) => {
  const statusClass = status?.status || 'pending';
  const coverage = status?.coverage || 0;

  return (
    <div className={`perspective-card ${statusClass}`}>
      <div className="perspective-header">
        <h4>{perspective.name}</h4>
        <span className={`perspective-status ${statusClass}`}>
          {STATUS_LABELS[statusClass]}
        </span>
      </div>

      <p className="perspective-description">{perspective.description}</p>

      {status && status.status !== 'pending' && (
        <div className="perspective-metrics">
          <div className="metric">
            <span className="metric-value">{status.sources_count}</span>
            <span className="metric-label">sources</span>
          </div>
          <div className="metric">
            <span className="metric-value">{status.findings_count}</span>
            <span className="metric-label">findings</span>
          </div>
          <div className="metric">
            <span className="metric-value">{Math.round(coverage * 100)}%</span>
            <span className="metric-label">coverage</span>
          </div>
        </div>
      )}

      {/* Coverage Progress */}
      {status && status.status !== 'pending' && status.status !== 'failed' && (
        <div className="coverage-bar">
          <div 
            className="coverage-fill"
            style={{ width: `${coverage * 100}%` }}
          />
        </div>
      )}

      {/* Key Questions */}
      {perspective.key_questions.length > 0 && (
        <div className="perspective-questions">
          <span className="questions-label">Exploring:</span>
          <ul>
            {perspective.key_questions.slice(0, 2).map((q, i) => (
              <li key={i}>{q}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
};
```

### 5. `src/components/research/SourcesFeed.tsx`

```tsx
/**
 * Sources Feed
 * Live feed of discovered sources
 */

import React from 'react';
import { Source } from '../../hooks/useDeepResearch';

interface SourcesFeedProps {
  sources: Source[];
  maxVisible?: number;
}

export const SourcesFeed: React.FC<SourcesFeedProps> = ({
  sources,
  maxVisible = 10
}) => {
  // Show most recent first
  const visibleSources = sources.slice(-maxVisible).reverse();

  return (
    <div className="sources-feed">
      {visibleSources.map((source, index) => (
        <div 
          key={source.id} 
          className="source-item"
          style={{ animationDelay: `${index * 50}ms` }}
        >
          <div className="source-favicon">
            <img 
              src={`https://www.google.com/s2/favicons?domain=${source.domain}&sz=32`}
              alt=""
              onError={(e) => {
                (e.target as HTMLImageElement).src = '/icons/web.svg';
              }}
            />
          </div>
          <div className="source-content">
            <a 
              href={source.url} 
              target="_blank" 
              rel="noopener noreferrer"
              className="source-title"
            >
              {source.title.length > 60 
                ? source.title.slice(0, 60) + '...' 
                : source.title}
            </a>
            <span className="source-domain">{source.domain}</span>
          </div>
          <div className="source-relevance">
            {Math.round(source.relevance * 100)}%
          </div>
        </div>
      ))}
    </div>
  );
};
```

### 6. `src/components/research/FactsList.tsx`

```tsx
/**
 * Facts List
 * Shows extracted findings
 */

import React from 'react';
import { Finding } from '../../hooks/useDeepResearch';

interface FactsListProps {
  findings: Finding[];
  maxVisible?: number;
}

const CONFIDENCE_COLORS: Record<string, string> = {
  high: '#22c55e',
  medium: '#eab308',
  low: '#f97316',
  unverified: '#6b7280'
};

export const FactsList: React.FC<FactsListProps> = ({
  findings,
  maxVisible = 8
}) => {
  const visibleFindings = findings.slice(-maxVisible).reverse();

  return (
    <div className="facts-list">
      {visibleFindings.map((finding, index) => (
        <div 
          key={finding.id}
          className="fact-item"
          style={{ animationDelay: `${index * 50}ms` }}
        >
          <div 
            className="fact-confidence"
            style={{ backgroundColor: CONFIDENCE_COLORS[finding.confidence] }}
            title={`${finding.confidence} confidence`}
          />
          <p className="fact-content">{finding.content}</p>
          <span className="fact-sources">
            {finding.source_count} source{finding.source_count !== 1 ? 's' : ''}
          </span>
        </div>
      ))}
    </div>
  );
};
```

### 7. `src/components/research/ResearchReport.tsx`

```tsx
/**
 * Research Report
 * Displays the final report with citations
 */

import React, { useState } from 'react';
import ReactMarkdown from 'react-markdown';
import { Citation } from '../../hooks/useDeepResearch';

interface ResearchReportProps {
  report: string;
  citations: Citation[];
}

export const ResearchReport: React.FC<ResearchReportProps> = ({
  report,
  citations
}) => {
  const [showCitations, setShowCitations] = useState(false);

  const copyReport = () => {
    navigator.clipboard.writeText(report);
    // Could add toast notification here
  };

  const downloadReport = () => {
    const blob = new Blob([report], { type: 'text/markdown' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'research-report.md';
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="research-report">
      {/* Actions */}
      <div className="report-actions">
        <button onClick={copyReport} className="report-action-button">
          Copy
        </button>
        <button onClick={downloadReport} className="report-action-button">
          Download
        </button>
        <button 
          onClick={() => setShowCitations(!showCitations)}
          className="report-action-button"
        >
          {showCitations ? 'Hide' : 'Show'} Citations ({citations.length})
        </button>
      </div>

      {/* Citations Panel */}
      {showCitations && (
        <div className="citations-panel">
          <h4>Citations</h4>
          <div className="citations-list">
            {citations.map((citation) => (
              <div 
                key={citation.id}
                className={`citation-item ${citation.verified ? 'verified' : 'unverified'}`}
              >
                <span className="citation-status">
                  {citation.verified ? '✓' : '?'}
                </span>
                <div className="citation-content">
                  <p className="citation-claim">{citation.claim}</p>
                  <span className="citation-source">{citation.source_title}</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Report Content */}
      <div className="report-content">
        <ReactMarkdown>{report}</ReactMarkdown>
      </div>
    </div>
  );
};
```

### 8. `src/components/research/DeepResearch.css`

```css
/* Deep Research Dashboard Styles */

.deep-research-dashboard {
  display: flex;
  flex-direction: column;
  height: 100%;
  max-height: 80vh;
  background: #0a0a0a;
  border: 1px solid #333;
  border-radius: 12px;
  overflow: hidden;
}

.research-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 16px 20px;
  border-bottom: 1px solid #333;
}

.research-header h2 {
  margin: 0;
  font-size: 18px;
  font-weight: 600;
  color: #fff;
}

.research-close-button {
  background: none;
  border: none;
  color: #666;
  font-size: 24px;
  cursor: pointer;
  padding: 4px 8px;
}

.research-close-button:hover {
  color: #fff;
}

/* Form */
.research-form {
  padding: 20px;
}

.research-input-container {
  margin-bottom: 16px;
}

.research-input {
  width: 100%;
  background: #1a1a1a;
  border: 1px solid #333;
  border-radius: 8px;
  padding: 12px 16px;
  color: #fff;
  font-size: 14px;
  resize: none;
}

.research-input:focus {
  outline: none;
  border-color: #666;
}

.research-options {
  display: flex;
  gap: 16px;
  margin-bottom: 16px;
}

.research-option {
  display: flex;
  align-items: center;
  gap: 8px;
  color: #999;
  font-size: 13px;
  cursor: pointer;
}

.research-option input {
  accent-color: #fff;
}

.research-submit-button {
  width: 100%;
  padding: 12px;
  background: #fff;
  color: #000;
  border: none;
  border-radius: 8px;
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
  transition: opacity 0.2s;
}

.research-submit-button:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.research-submit-button:hover:not(:disabled) {
  opacity: 0.9;
}

/* Progress Dashboard */
.research-progress-dashboard {
  padding: 20px;
  overflow-y: auto;
}

/* Phase Progress */
.phase-progress {
  margin-bottom: 24px;
}

.phase-steps {
  display: flex;
  justify-content: space-between;
  margin-bottom: 12px;
}

.phase-step {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
}

.phase-step-dot {
  width: 28px;
  height: 28px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 12px;
  background: #333;
  color: #666;
  transition: all 0.3s;
}

.phase-step.complete .phase-step-dot {
  background: #22c55e;
  color: #fff;
}

.phase-step.active .phase-step-dot {
  background: #fff;
  color: #000;
  animation: pulse 1.5s infinite;
}

.phase-step-label {
  font-size: 11px;
  color: #666;
}

.phase-step.active .phase-step-label,
.phase-step.complete .phase-step-label {
  color: #fff;
}

.progress-bar-container {
  height: 4px;
  background: #333;
  border-radius: 2px;
  overflow: hidden;
}

.progress-bar-fill {
  height: 100%;
  background: linear-gradient(90deg, #22c55e, #3b82f6);
  transition: width 0.3s ease-out;
}

.phase-message {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 12px;
  color: #999;
  font-size: 13px;
}

.phase-spinner {
  animation: spin 1s linear infinite;
}

@keyframes pulse {
  0%, 100% { transform: scale(1); }
  50% { transform: scale(1.1); }
}

@keyframes spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}

/* Perspectives */
.perspectives-section {
  margin-bottom: 24px;
}

.perspectives-section h3 {
  font-size: 14px;
  color: #999;
  margin-bottom: 12px;
}

.perspectives-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 12px;
}

.perspective-card {
  background: #1a1a1a;
  border: 1px solid #333;
  border-radius: 8px;
  padding: 12px;
  transition: all 0.3s;
}

.perspective-card.searching,
.perspective-card.evaluating,
.perspective-card.extracting {
  border-color: #3b82f6;
}

.perspective-card.complete {
  border-color: #22c55e;
}

.perspective-card.failed {
  border-color: #ef4444;
}

.perspective-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  margin-bottom: 8px;
}

.perspective-header h4 {
  margin: 0;
  font-size: 13px;
  font-weight: 600;
  color: #fff;
}

.perspective-status {
  font-size: 11px;
  padding: 2px 6px;
  border-radius: 4px;
  background: #333;
  color: #999;
}

.perspective-status.searching,
.perspective-status.evaluating,
.perspective-status.extracting {
  background: #1e3a5f;
  color: #3b82f6;
}

.perspective-status.complete {
  background: #14532d;
  color: #22c55e;
}

.perspective-description {
  font-size: 12px;
  color: #666;
  margin: 0 0 8px 0;
  line-height: 1.4;
}

.perspective-metrics {
  display: flex;
  gap: 12px;
  margin-bottom: 8px;
}

.metric {
  display: flex;
  flex-direction: column;
}

.metric-value {
  font-size: 16px;
  font-weight: 600;
  color: #fff;
}

.metric-label {
  font-size: 10px;
  color: #666;
}

.coverage-bar {
  height: 3px;
  background: #333;
  border-radius: 2px;
  overflow: hidden;
  margin-bottom: 8px;
}

.coverage-fill {
  height: 100%;
  background: #22c55e;
  transition: width 0.3s;
}

.perspective-questions {
  margin-top: 8px;
}

.questions-label {
  font-size: 11px;
  color: #666;
}

.perspective-questions ul {
  margin: 4px 0 0 0;
  padding-left: 16px;
}

.perspective-questions li {
  font-size: 11px;
  color: #999;
  line-height: 1.4;
}

/* Feeds */
.research-feeds {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
}

.feed-section h3 {
  font-size: 13px;
  color: #999;
  margin-bottom: 8px;
}

/* Sources Feed */
.sources-feed {
  max-height: 200px;
  overflow-y: auto;
}

.source-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px;
  background: #1a1a1a;
  border-radius: 6px;
  margin-bottom: 6px;
  animation: slideIn 0.2s ease-out;
}

.source-favicon {
  width: 20px;
  height: 20px;
  flex-shrink: 0;
}

.source-favicon img {
  width: 100%;
  height: 100%;
  border-radius: 4px;
}

.source-content {
  flex: 1;
  min-width: 0;
}

.source-title {
  display: block;
  font-size: 12px;
  color: #fff;
  text-decoration: none;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.source-title:hover {
  color: #3b82f6;
}

.source-domain {
  font-size: 10px;
  color: #666;
}

.source-relevance {
  font-size: 11px;
  color: #22c55e;
  font-weight: 500;
}

/* Facts List */
.facts-list {
  max-height: 200px;
  overflow-y: auto;
}

.fact-item {
  display: flex;
  gap: 8px;
  padding: 8px;
  background: #1a1a1a;
  border-radius: 6px;
  margin-bottom: 6px;
  animation: slideIn 0.2s ease-out;
}

.fact-confidence {
  width: 4px;
  border-radius: 2px;
  flex-shrink: 0;
}

.fact-content {
  flex: 1;
  margin: 0;
  font-size: 12px;
  color: #ccc;
  line-height: 1.4;
}

.fact-sources {
  font-size: 10px;
  color: #666;
  flex-shrink: 0;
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

/* Report */
.research-report {
  padding: 20px;
  overflow-y: auto;
}

.research-stats {
  display: flex;
  gap: 8px;
  padding: 12px 20px;
  color: #666;
  font-size: 13px;
  border-bottom: 1px solid #333;
}

.report-actions {
  display: flex;
  gap: 8px;
  margin-bottom: 16px;
}

.report-action-button {
  padding: 8px 16px;
  background: #1a1a1a;
  border: 1px solid #333;
  border-radius: 6px;
  color: #fff;
  font-size: 13px;
  cursor: pointer;
  transition: all 0.2s;
}

.report-action-button:hover {
  background: #333;
}

.citations-panel {
  background: #1a1a1a;
  border-radius: 8px;
  padding: 16px;
  margin-bottom: 16px;
}

.citations-panel h4 {
  margin: 0 0 12px 0;
  font-size: 14px;
  color: #fff;
}

.citations-list {
  max-height: 200px;
  overflow-y: auto;
}

.citation-item {
  display: flex;
  gap: 8px;
  padding: 8px;
  border-bottom: 1px solid #333;
}

.citation-item:last-child {
  border-bottom: none;
}

.citation-status {
  width: 20px;
  height: 20px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 12px;
  flex-shrink: 0;
}

.citation-item.verified .citation-status {
  background: #14532d;
  color: #22c55e;
}

.citation-item.unverified .citation-status {
  background: #422006;
  color: #f97316;
}

.citation-content {
  flex: 1;
}

.citation-claim {
  margin: 0;
  font-size: 12px;
  color: #ccc;
}

.citation-source {
  font-size: 11px;
  color: #666;
}

.report-content {
  color: #ccc;
  line-height: 1.6;
}

.report-content h1,
.report-content h2,
.report-content h3 {
  color: #fff;
  margin-top: 24px;
  margin-bottom: 12px;
}

.report-content h1 {
  font-size: 24px;
}

.report-content h2 {
  font-size: 18px;
  border-bottom: 1px solid #333;
  padding-bottom: 8px;
}

.report-content h3 {
  font-size: 15px;
}

.report-content p {
  margin-bottom: 12px;
}

.report-content ul,
.report-content ol {
  margin-bottom: 12px;
  padding-left: 24px;
}

.report-content li {
  margin-bottom: 6px;
}

.report-content a {
  color: #3b82f6;
}

.report-content hr {
  border: none;
  border-top: 1px solid #333;
  margin: 24px 0;
}

/* Error */
.research-error {
  padding: 20px;
  text-align: center;
}

.research-error p {
  color: #ef4444;
  margin-bottom: 12px;
}

/* Cancel Button */
.research-cancel-button {
  display: block;
  margin: 0 auto 20px;
  padding: 8px 24px;
  background: transparent;
  border: 1px solid #666;
  border-radius: 6px;
  color: #999;
  font-size: 13px;
  cursor: pointer;
}

.research-cancel-button:hover {
  border-color: #ef4444;
  color: #ef4444;
}

/* Buttons */
.research-button {
  padding: 8px 16px;
  background: #fff;
  color: #000;
  border: none;
  border-radius: 6px;
  font-size: 13px;
  cursor: pointer;
}

.research-button.secondary {
  background: #333;
  color: #fff;
}

.research-actions {
  display: flex;
  gap: 8px;
}

/* Scrollbar */
.deep-research-dashboard ::-webkit-scrollbar {
  width: 6px;
}

.deep-research-dashboard ::-webkit-scrollbar-track {
  background: transparent;
}

.deep-research-dashboard ::-webkit-scrollbar-thumb {
  background: #333;
  border-radius: 3px;
}

/* Responsive */
@media (max-width: 768px) {
  .research-feeds {
    grid-template-columns: 1fr;
  }
  
  .perspectives-grid {
    grid-template-columns: 1fr;
  }
  
  .phase-steps {
    flex-wrap: wrap;
    gap: 8px;
  }
  
  .phase-step-label {
    display: none;
  }
}
```

## Acceptance Criteria

- [ ] useDeepResearch hook manages all state
- [ ] SSE events properly parsed and state updated
- [ ] Phase progress shows all 7 phases
- [ ] Perspective cards show subagent status
- [ ] Sources feed shows live discoveries
- [ ] Findings list updates in real-time
- [ ] Final report renders markdown properly
- [ ] Citations panel shows verification status
- [ ] Copy and download functionality works
- [ ] Responsive design for mobile
- [ ] Cancel research functionality
- [ ] Error handling and display
- [ ] All animations smooth (60fps)
- [ ] Theme matches Margot's aesthetic

## Notes

- The dashboard is the "wow factor" - make it look impressive
- Real-time updates are key to the user experience
- The final report should be professional and exportable
- Keep animations subtle but visible
- Mobile responsiveness is important
