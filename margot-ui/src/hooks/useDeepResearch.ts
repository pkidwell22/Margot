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
  const abortControllerRef = useRef<AbortController | null>(null);
  const startTimeRef = useRef<number>(0);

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

  const startResearch = useCallback(async (
    query: string,
    userId: string,
    options: ResearchOptions = {}
  ) => {
    // Reset state
    setState(initialState);
    setIsResearching(true);
    startTimeRef.current = Date.now();

    // Cancel any existing request
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
    }
    abortControllerRef.current = new AbortController();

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
        }),
        signal: abortControllerRef.current.signal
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
      if ((error as Error).name === 'AbortError') {
        // Request was cancelled, don't update state
        return;
      }
      setState(prev => ({
        ...prev,
        error: error instanceof Error ? error.message : 'Unknown error',
        phase: 'failed'
      }));
    } finally {
      setIsResearching(false);
    }
  }, [processEvent]);

  const cancelResearch = useCallback(() => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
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
