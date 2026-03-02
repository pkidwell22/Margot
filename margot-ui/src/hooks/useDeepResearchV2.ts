/**
 * Deep Research V2 Hook
 * Manages state for the enhanced 4-agent research system
 */

import { useState, useCallback, useRef, useEffect } from 'react';
import {
  DeepResearchV2State,
  AngleAssignment,
  ResearchReport,
  SynthesisResult,
  DeepResearchV2Event,
} from '../components/research/v2/types';
import { API_BASE } from '../config/api';
import { logger } from '../utils/logger';

// Initial state
const initialState: DeepResearchV2State = {
  researchId: null,
  phase: 'idle',
  progress: 0,
  message: '',
  originalQuery: '',
  clarificationQuestions: [],
  clarificationResponses: {},
  angles: [],
  anglesReasoning: '',
  agents: {},
  reports: [],
  synthesis: null,
  totalSources: 0,
  totalFindings: 0,
  elapsedSeconds: 0,
  isComplete: false,
  error: null,
};

export function useDeepResearchV2() {
  const [state, setState] = useState<DeepResearchV2State>(initialState);
  const [isResearching, setIsResearching] = useState(false);
  const eventSourceRef = useRef<EventSource | null>(null);
  const startTimeRef = useRef<number | null>(null);
  const timerRef = useRef<number | null>(null);

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      if (eventSourceRef.current) {
        eventSourceRef.current.close();
      }
      if (timerRef.current) {
        window.clearInterval(timerRef.current);
      }
    };
  }, []);

  // Start research
  const startResearch = useCallback(async (
    query: string,
    userId: string,
    skipClarification: boolean = false
  ) => {
    setIsResearching(true);
    startTimeRef.current = Date.now();

    setState({
      ...initialState,
      originalQuery: query,
      phase: 'qualifying',
      message: 'Analyzing your research query...',
    });

    // Start elapsed time timer
    timerRef.current = window.setInterval(() => {
      if (startTimeRef.current) {
        const elapsed = (Date.now() - startTimeRef.current) / 1000;
        setState(prev => ({ ...prev, elapsedSeconds: elapsed }));
      }
    }, 1000);

    try {
      // Start research via API
      const response = await fetch(`${API_BASE}/api/deep-research-v2/start`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          query,
          user_id: userId,
          skip_clarification: skipClarification,
        }),
      });

      if (!response.ok) {
        throw new Error(`Failed to start research: ${response.statusText}`);
      }

      const result = await response.json();

      if (result.status === 'qualifying') {
        // Need clarification
        setState(prev => ({
          ...prev,
          researchId: result.research_id,
          phase: 'qualifying',
          clarificationQuestions: result.questions || [],
          message: result.message || 'Please answer the following questions:',
        }));
        setIsResearching(false);
        return;
      }

      if (result.status === 'started') {
        // Research started, connect to SSE
        setState(prev => ({
          ...prev,
          researchId: result.research_id,
          angles: result.angles?.map(mapAngle) || [],
          anglesReasoning: result.reasoning || '',
          phase: 'angle_generation',
          message: result.message || 'Research angles generated',
        }));

        connectToSSE(result.research_id);
      }

    } catch (error) {
      logger.error('Error starting research:', error);
      setState(prev => ({
        ...prev,
        phase: 'error',
        error: error instanceof Error ? error.message : 'Unknown error',
      }));
      setIsResearching(false);
      if (timerRef.current) {
        window.clearInterval(timerRef.current);
      }
    }
  }, []);

  // Continue research after answering clarification questions
  const continueResearch = useCallback(async (userResponse: string) => {
    if (!state.researchId) return;

    setIsResearching(true);
    setState(prev => ({
      ...prev,
      clarificationResponses: { ...prev.clarificationResponses, user_response: userResponse },
      message: 'Processing your response...',
    }));

    try {
      const response = await fetch(`${API_BASE}/api/deep-research-v2/continue`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          research_id: state.researchId,
          user_response: userResponse,
        }),
      });

      if (!response.ok) {
        throw new Error(`Failed to continue research: ${response.statusText}`);
      }

      const result = await response.json();

      if (result.status === 'qualifying') {
        // Still need more clarification
        setState(prev => ({
          ...prev,
          clarificationQuestions: result.questions || [],
          message: result.message || 'Please answer additional questions:',
        }));
        setIsResearching(false);
        return;
      }

      if (result.status === 'started') {
        setState(prev => ({
          ...prev,
          angles: result.angles?.map(mapAngle) || [],
          phase: 'angle_generation',
          message: result.message || 'Research angles generated',
        }));

        connectToSSE(state.researchId);
      }

    } catch (error) {
      logger.error('Error continuing research:', error);
      setState(prev => ({
        ...prev,
        phase: 'error',
        error: error instanceof Error ? error.message : 'Unknown error',
      }));
      setIsResearching(false);
    }
  }, [state.researchId]);

  // Connect to SSE stream
  const connectToSSE = useCallback((researchId: string) => {
    if (eventSourceRef.current) {
      eventSourceRef.current.close();
    }

    const eventSource = new EventSource(
      `${API_BASE}/api/deep-research-v2/stream/${researchId}`
    );
    eventSourceRef.current = eventSource;

    eventSource.onmessage = (event) => {
      try {
        const data: DeepResearchV2Event = JSON.parse(event.data);
        handleSSEEvent(data);
      } catch (error) {
        logger.error('Error parsing SSE event:', error);
      }
    };

    eventSource.onerror = (error) => {
      logger.error('SSE error:', error);
      eventSource.close();
      eventSourceRef.current = null;
    };
  }, []);

  // Handle SSE events
  const handleSSEEvent = useCallback((event: DeepResearchV2Event) => {
    switch (event.type) {
      case 'deep_v2_round1_started':
        setState(prev => ({
          ...prev,
          phase: 'round_1',
          message: `Starting Round 1: ${event.agent_count} researchers`,
          progress: 10,
        }));
        break;

      case 'deep_v2_agent_started':
        setState(prev => ({
          ...prev,
          agents: {
            ...prev.agents,
            [`agent_${event.agent_id}`]: {
              agentId: `agent_${event.agent_id}`,
              model: event.model as string || '',
              angleTitle: event.angle_title as string || '',
              status: 'running',
              searchesCompleted: 0,
              sourcesFound: 0,
              factsExtracted: 0,
              reportWordCount: 0,
            },
          },
          message: `Agent ${event.agent_id} researching: ${event.angle_title}`,
        }));
        break;

      case 'deep_v2_agent_search':
        setState(prev => ({
          ...prev,
          agents: {
            ...prev.agents,
            [`agent_${event.agent_id}`]: {
              ...prev.agents[`agent_${event.agent_id}`],
              searchesCompleted: (prev.agents[`agent_${event.agent_id}`]?.searchesCompleted || 0) + 1,
            },
          },
        }));
        break;

      case 'deep_v2_agent_source':
        setState(prev => ({
          ...prev,
          agents: {
            ...prev.agents,
            [`agent_${event.agent_id}`]: {
              ...prev.agents[`agent_${event.agent_id}`],
              sourcesFound: (prev.agents[`agent_${event.agent_id}`]?.sourcesFound || 0) + 1,
            },
          },
          totalSources: prev.totalSources + 1,
        }));
        break;

      case 'deep_v2_agent_finding':
        setState(prev => ({
          ...prev,
          agents: {
            ...prev.agents,
            [`agent_${event.agent_id}`]: {
              ...prev.agents[`agent_${event.agent_id}`],
              factsExtracted: (prev.agents[`agent_${event.agent_id}`]?.factsExtracted || 0) + 1,
            },
          },
          totalFindings: prev.totalFindings + 1,
        }));
        break;

      case 'deep_v2_agent_complete':
        setState(prev => ({
          ...prev,
          agents: {
            ...prev.agents,
            [`agent_${event.agent_id}`]: {
              ...prev.agents[`agent_${event.agent_id}`],
              status: 'complete',
              searchesCompleted: event.searches as number || 0,
              sourcesFound: event.sources as number || 0,
              factsExtracted: event.findings as number || 0,
              reportWordCount: event.word_count as number || 0,
            },
          },
          message: `Agent ${event.agent_id} complete`,
        }));
        break;

      case 'deep_v2_round1_complete':
        setState(prev => ({
          ...prev,
          phase: 'summary_extraction',
          progress: 50,
          message: 'Round 1 complete. Extracting summaries...',
        }));
        break;

      case 'deep_v2_round2_started':
        setState(prev => ({
          ...prev,
          phase: 'round_2',
          progress: 60,
          message: 'Starting Round 2: Cross-pollination',
        }));
        break;

      case 'deep_v2_round2_complete':
        setState(prev => ({
          ...prev,
          progress: 80,
          message: `Round 2 complete. ${event.total_connections} connections found.`,
        }));
        break;

      case 'deep_v2_synthesizing':
        setState(prev => ({
          ...prev,
          phase: 'synthesis',
          progress: 85,
          message: 'Generating final synthesis...',
        }));
        break;

      case 'deep_v2_complete':
        if (timerRef.current) {
          window.clearInterval(timerRef.current);
        }
        setState(prev => ({
          ...prev,
          phase: 'complete',
          progress: 100,
          isComplete: true,
          message: 'Research complete!',
          elapsedSeconds: event.total_time_seconds as number || prev.elapsedSeconds,
          totalSources: event.total_sources as number || prev.totalSources,
          totalFindings: event.total_findings as number || prev.totalFindings,
        }));
        setIsResearching(false);
        fetchFinalReport(event.researchId || '');
        break;

      case 'deep_v2_error':
        if (timerRef.current) {
          window.clearInterval(timerRef.current);
        }
        setState(prev => ({
          ...prev,
          phase: 'error',
          error: event.error as string || 'Unknown error',
          message: `Error: ${event.error}`,
        }));
        setIsResearching(false);
        break;
    }
  }, []);

  // Fetch final report
  const fetchFinalReport = useCallback(async (researchId: string) => {
    try {
      const response = await fetch(`${API_BASE}/api/deep-research-v2/report/${researchId}`);
      if (!response.ok) return;

      const result = await response.json();

      setState(prev => ({
        ...prev,
        reports: result.agents ? Object.values(result.agents).map((agent) => mapReport(agent as Record<string, unknown>)) : [],
        synthesis: result.synthesis ? mapSynthesis(result) : null,
      }));
    } catch (error) {
      logger.error('Error fetching final report:', error);
    }
  }, []);

  // Cancel research
  const cancelResearch = useCallback(() => {
    if (eventSourceRef.current) {
      eventSourceRef.current.close();
      eventSourceRef.current = null;
    }
    if (timerRef.current) {
      window.clearInterval(timerRef.current);
    }
    setIsResearching(false);
    setState(prev => ({
      ...prev,
      phase: 'idle',
      message: 'Research cancelled',
    }));
  }, []);

  // Reset state
  const reset = useCallback(() => {
    if (eventSourceRef.current) {
      eventSourceRef.current.close();
      eventSourceRef.current = null;
    }
    if (timerRef.current) {
      window.clearInterval(timerRef.current);
    }
    setIsResearching(false);
    setState(initialState);
  }, []);

  return {
    state,
    isResearching,
    startResearch,
    continueResearch,
    cancelResearch,
    reset,
  };
}

// Helper functions to map API responses to frontend types
function mapAngle(angle: Record<string, unknown>): AngleAssignment {
  return {
    angleId: angle.angle_id as number,
    title: angle.title as string,
    description: angle.description as string,
    keyQuestions: (angle.key_questions as string[]) || [],
    assignedAgent: angle.assigned_agent as string || '',
  };
}

function mapReport(agent: Record<string, unknown>): ResearchReport {
  return {
    agentId: agent.agent_id as number || 0,
    agentModel: agent.agent_model as string || '',
    angleTitle: agent.angle_title as string || '',
    angleDescription: agent.angle_description as string || '',
    title: agent.title as string || '',
    executiveSummary: agent.executive_summary as string || '',
    keyQuestions: (agent.key_questions as string[]) || [],
    findings: ((agent.findings as Record<string, unknown>[]) || []).map(f => ({
      claim: f.claim as string || '',
      evidence: f.evidence as string || '',
      confidence: f.confidence as 'high' | 'medium' | 'low' | 'unverified' || 'medium',
      implications: f.implications as string,
      sourceUrls: f.source_urls as string[],
    })),
    contradictions: (agent.contradictions as string[]) || [],
    informationGaps: (agent.information_gaps as string[]) || [],
    novelInsights: (agent.novel_insights as string[]) || [],
    sources: ((agent.sources as Record<string, unknown>[]) || []).map(s => ({
      url: s.url as string || '',
      title: s.title as string || '',
      credibilityTier: s.credibility_tier as number || 3,
      snippet: s.snippet as string,
    })),
    crossReferences: ((agent.cross_references as Record<string, unknown>[]) || []).map(cr => ({
      otherAgentId: cr.other_agent_id as number || 0,
      otherAngleTitle: cr.other_angle_title as string || '',
      connectionType: cr.connection_type as 'supports' | 'contradicts' | 'extends' | 'questions' || 'supports',
      description: cr.description as string || '',
      additionalEvidence: cr.additional_evidence as string,
      searchQuery: cr.search_query as string,
    })),
    wordCount: agent.word_count as number || 0,
    searchesPerformed: agent.searches_performed as number || 0,
    criticismSearchCompleted: agent.criticism_search_completed as boolean || false,
    executionTimeSeconds: agent.execution_time_seconds as number || 0,
    rawReport: agent.raw_report as string || '',
    round2Additions: agent.round_2_additions as string,
  };
}

function mapSynthesis(result: Record<string, unknown>): SynthesisResult {
  return {
    synthesisText: result.synthesis as string || '',
    executiveSummary: '',
    consensusFindings: (result.consensus_points as string[] || []).map(s => ({
      statement: s,
      confidence: 'moderate',
    })),
    disagreements: (result.disagreements as string[] || []).map(s => ({
      topic: s,
    })),
    crossCuttingInsights: result.key_insights as string[] || [],
    remainingQuestions: [],
    actionableConclusions: [],
    wordCount: 0,
    generationTime: 0,
  };
}
