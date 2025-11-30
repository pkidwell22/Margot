/**
 * Hook for managing specialized deep research (Part 2)
 * Uses four specialized agents: Explorer, Analyst, Synthesizer, Specialist
 */

import { useState, useCallback, useRef, useEffect } from 'react';

// Types for Part 2 architecture
export type SpecializedAgentType = 'explorer' | 'analyst' | 'synthesizer' | 'specialist';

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

export interface ResearchProgress {
  state: ResearchState;
  progress_percent: number;
  current_agent?: SpecializedAgentType;
  message: string;
  sources_found: number;
  facts_extracted: number;
}

export interface SpecializedSource {
  url: string;
  title: string;
  domain: string;
  type: string;
  credibility: 'high' | 'medium' | 'low';
  date?: string;
  snippet?: string;
}

export interface SpecializedFact {
  id: string;
  claim: string;
  confidence: number;
  sources: string[];
  date?: string;
  entities: string[];
}

export interface SpecializedEntity {
  name: string;
  type: string;
  description: string;
  mentions: number;
}

export interface AgentStatus {
  agent: SpecializedAgentType;
  state: 'pending' | 'running' | 'complete' | 'error';
  sources_count: number;
  facts_count: number;
  execution_time?: number;
  error?: string;
}

export interface ReportSection {
  title: string;
  content: string;
  key_facts?: string[];
}

export interface SubagentOutput {
  agent: SpecializedAgentType;
  summary: string;
  facts: SpecializedFact[];
  sources: SpecializedSource[];
  entities: SpecializedEntity[];
  gaps: string[];
  contradictions: string[];
  tool_calls_made: number;
  execution_time_seconds: number;
}

export interface SpecializedResearchReport {
  id: string;
  query: string;
  summary: string;
  sections: ReportSection[];
  sources: SpecializedSource[];
  facts: SpecializedFact[];
  entities: SpecializedEntity[];
  contradictions: string[];
  gaps: string[];
  created_at: string;
  execution_time_seconds: number;
  agent_outputs?: Record<SpecializedAgentType, SubagentOutput>;
}

export interface KnowledgeGraph {
  nodes: Array<{
    name: string;
    type: string;
    description: string;
    mentions: number;
  }>;
  edges: Array<{
    source: string;
    target: string;
    relationship: string;
    weight: number;
  }>;
  stats: {
    node_count: number;
    edge_count: number;
  };
}

export interface ResearchResult {
  research_id: string;
  sources_count: number;
  facts_count: number;
  entities_count: number;
  sections_count: number;
  total_time: number;
  report_ready: boolean;
}

interface UseSpecializedResearchOptions {
  onSource?: (source: SpecializedSource) => void;
  onFact?: (fact: SpecializedFact) => void;
  onAgentComplete?: (status: AgentStatus) => void;
  onProgress?: (progress: ResearchProgress) => void;
}

const INITIAL_AGENT_STATUSES: Record<SpecializedAgentType, AgentStatus> = {
  explorer: { agent: 'explorer', state: 'pending', sources_count: 0, facts_count: 0 },
  analyst: { agent: 'analyst', state: 'pending', sources_count: 0, facts_count: 0 },
  synthesizer: { agent: 'synthesizer', state: 'pending', sources_count: 0, facts_count: 0 },
  specialist: { agent: 'specialist', state: 'pending', sources_count: 0, facts_count: 0 },
};

export function useSpecializedResearch(options: UseSpecializedResearchOptions = {}) {
  const [researchId, setResearchId] = useState<string | null>(null);
  const [isResearching, setIsResearching] = useState(false);
  const [progress, setProgress] = useState<ResearchProgress | null>(null);
  const [sources, setSources] = useState<SpecializedSource[]>([]);
  const [facts, setFacts] = useState<SpecializedFact[]>([]);
  const [entities, setEntities] = useState<SpecializedEntity[]>([]);
  const [agentStatuses, setAgentStatuses] = useState<Record<SpecializedAgentType, AgentStatus>>({
    ...INITIAL_AGENT_STATUSES
  });
  const [result, setResult] = useState<ResearchResult | null>(null);
  const [report, setReport] = useState<SpecializedResearchReport | null>(null);
  const [knowledgeGraph, setKnowledgeGraph] = useState<KnowledgeGraph | null>(null);
  const [error, setError] = useState<string | null>(null);

  const eventSourceRef = useRef<EventSource | null>(null);
  const { onSource, onFact, onAgentComplete, onProgress } = options;

  // Reset state for new research
  const resetState = useCallback(() => {
    setSources([]);
    setFacts([]);
    setEntities([]);
    setAgentStatuses({ ...INITIAL_AGENT_STATUSES });
    setProgress(null);
    setResult(null);
    setReport(null);
    setKnowledgeGraph(null);
    setError(null);
    setResearchId(null);
  }, []);

  // Start specialized research
  const startResearch = useCallback(async (query: string, userId: string, connectionId?: string) => {
    resetState();
    setIsResearching(true);

    try {
      const response = await fetch('/api/specialized-research/start', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          query,
          user_id: userId,
          connection_id: connectionId,
        }),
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

      // Connected event
      eventSource.addEventListener('connected', (e) => {
        console.log('[SPECIALIZED RESEARCH] Connected:', JSON.parse(e.data));
      });

      // Progress updates
      eventSource.addEventListener('progress', (e) => {
        const data = JSON.parse(e.data) as ResearchProgress;
        setProgress(data);
        onProgress?.(data);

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

      // Research progress event (from orchestrator)
      eventSource.addEventListener('research_progress', (e) => {
        const data = JSON.parse(e.data);
        setProgress({
          state: data.state,
          progress_percent: data.progress_percent,
          current_agent: data.current_agent,
          message: data.message,
          sources_found: data.sources_found,
          facts_extracted: data.facts_extracted,
        });
      });

      // New source discovered
      eventSource.addEventListener('source', (e) => {
        const data = JSON.parse(e.data) as SpecializedSource;
        setSources(prev => [...prev, data]);
        onSource?.(data);
      });

      // New fact extracted
      eventSource.addEventListener('fact', (e) => {
        const data = JSON.parse(e.data);
        const fact: SpecializedFact = {
          ...data,
          id: `fact-${Date.now()}-${Math.random().toString(36).slice(2, 9)}`,
        };
        setFacts(prev => [...prev, fact]);
        onFact?.(fact);
      });

      // Agent completed
      eventSource.addEventListener('agent_complete', (e) => {
        const data = JSON.parse(e.data);
        const status: AgentStatus = {
          agent: data.agent as SpecializedAgentType,
          state: data.success !== false ? 'complete' : 'error',
          sources_count: data.sources_count || 0,
          facts_count: data.facts_count || 0,
          execution_time: data.execution_time,
          error: data.error,
        };
        setAgentStatuses(prev => ({
          ...prev,
          [data.agent]: status
        }));
        onAgentComplete?.(status);
      });

      // Orchestration complete
      eventSource.addEventListener('orchestration_complete', (e) => {
        const data = JSON.parse(e.data);
        console.log('[SPECIALIZED RESEARCH] Orchestration complete:', data);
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
          fetchKnowledgeGraph(research_id);
        }
      });

      // Error occurred
      eventSource.addEventListener('error', (e: Event) => {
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
  }, [resetState, onSource, onFact, onAgentComplete, onProgress]);

  // Fetch full report
  const fetchReport = useCallback(async (id: string) => {
    try {
      const response = await fetch(`/api/specialized-research/${id}/report`);
      if (response.ok) {
        const reportData = await response.json();
        setReport(reportData);
        // Also extract entities from report
        if (reportData.entities) {
          setEntities(reportData.entities);
        }
      }
    } catch (err) {
      console.error('Failed to fetch report:', err);
    }
  }, []);

  // Fetch knowledge graph
  const fetchKnowledgeGraph = useCallback(async (id: string) => {
    try {
      const response = await fetch(`/api/specialized-research/${id}/knowledge-graph`);
      if (response.ok) {
        const kgData = await response.json();
        setKnowledgeGraph(kgData);
      }
    } catch (err) {
      console.error('Failed to fetch knowledge graph:', err);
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
        await fetch(`/api/specialized-research/${researchId}`, { method: 'DELETE' });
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
    resetState,
    fetchReport,
    fetchKnowledgeGraph,

    // State
    researchId,
    isResearching,
    progress,
    sources,
    facts,
    entities,
    agentStatuses,
    result,
    report,
    knowledgeGraph,
    error,
  };
}
