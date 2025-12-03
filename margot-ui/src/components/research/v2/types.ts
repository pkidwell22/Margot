/**
 * Deep Research V2 Types
 * Types for the enhanced 4-agent research system with cross-pollination
 */

// Research phases
export type ResearchPhase =
  | 'idle'
  | 'qualifying'
  | 'angle_generation'
  | 'round_1'
  | 'summary_extraction'
  | 'round_2'
  | 'synthesis'
  | 'complete'
  | 'error';

// Agent status
export type AgentStatus = 'pending' | 'running' | 'complete' | 'error';

// Confidence levels
export type ConfidenceLevel = 'high' | 'medium' | 'low' | 'unverified';

// Connection types for cross-references
export type ConnectionType = 'supports' | 'contradicts' | 'extends' | 'questions';

// Research angle assignment
export interface AngleAssignment {
  angleId: number;
  title: string;
  description: string;
  keyQuestions: string[];
  assignedAgent: string;
}

// Source from research
export interface ResearchSource {
  url: string;
  title: string;
  credibilityTier: number;
  snippet?: string;
}

// Finding from research
export interface ResearchFinding {
  claim: string;
  evidence: string;
  confidence: ConfidenceLevel;
  implications?: string;
  sourceUrls?: string[];
}

// Cross-reference between agents
export interface CrossReference {
  otherAgentId: number;
  otherAngleTitle: string;
  connectionType: ConnectionType;
  description: string;
  additionalEvidence?: string;
  searchQuery?: string;
}

// Agent progress tracking
export interface AgentProgress {
  agentId: string;
  model: string;
  angleTitle: string;
  status: AgentStatus;
  searchesCompleted: number;
  sourcesFound: number;
  factsExtracted: number;
  reportWordCount: number;
  error?: string;
}

// Complete research report from an agent
export interface ResearchReport {
  agentId: number;
  agentModel: string;
  angleTitle: string;
  angleDescription: string;
  title: string;
  executiveSummary: string;
  keyQuestions: string[];
  findings: ResearchFinding[];
  contradictions: string[];
  informationGaps: string[];
  novelInsights: string[];
  sources: ResearchSource[];
  crossReferences: CrossReference[];
  wordCount: number;
  searchesPerformed: number;
  criticismSearchCompleted: boolean;
  executionTimeSeconds: number;
  rawReport: string;
  round2Additions?: string;
}

// Synthesis result
export interface SynthesisResult {
  synthesisText: string;
  executiveSummary: string;
  consensusFindings: {
    statement: string;
    confidence: string;
    supportingEvidence?: string;
  }[];
  disagreements: {
    topic: string;
    position1?: string;
    assessment?: string;
  }[];
  crossCuttingInsights: string[];
  remainingQuestions: string[];
  actionableConclusions: string[];
  wordCount: number;
  generationTime: number;
}

// Full research state
export interface DeepResearchV2State {
  researchId: string | null;
  phase: ResearchPhase;
  progress: number;
  message: string;

  // Query and clarifications
  originalQuery: string;
  clarificationQuestions: string[];
  clarificationResponses: Record<string, string>;

  // Angles
  angles: AngleAssignment[];
  anglesReasoning: string;

  // Agent progress
  agents: Record<string, AgentProgress>;

  // Reports
  reports: ResearchReport[];

  // Synthesis
  synthesis: SynthesisResult | null;

  // Totals
  totalSources: number;
  totalFindings: number;
  elapsedSeconds: number;

  // Status
  isComplete: boolean;
  error: string | null;
}

// SSE event types
export type DeepResearchV2EventType =
  | 'deep_v2_qualifying'
  | 'deep_v2_clarification'
  | 'deep_v2_angles_generated'
  | 'deep_v2_round1_started'
  | 'deep_v2_agent_started'
  | 'deep_v2_agent_search'
  | 'deep_v2_agent_source'
  | 'deep_v2_agent_finding'
  | 'deep_v2_agent_complete'
  | 'deep_v2_round1_complete'
  | 'deep_v2_summaries_extracted'
  | 'deep_v2_round2_started'
  | 'deep_v2_round2_agent_started'
  | 'deep_v2_round2_agent_complete'
  | 'deep_v2_round2_complete'
  | 'deep_v2_synthesizing'
  | 'deep_v2_synthesis_complete'
  | 'deep_v2_complete'
  | 'deep_v2_error';

// SSE event
export interface DeepResearchV2Event {
  type: DeepResearchV2EventType;
  researchId?: string;
  [key: string]: unknown;
}

// Model display names
export const MODEL_DISPLAY_NAMES: Record<string, string> = {
  'google/gemini-2.5-flash': 'Gemini 2.5 Flash',
  'minimax/minimax-m2': 'MiniMax M2',
  'zhipu-ai/glm-4.6': 'GLM-4.6',
  'deepseek/deepseek-v3.2-exp': 'DeepSeek V3.2',
  'deepseek/deepseek-v3.2-speciale': 'DeepSeek V3.2 Speciale',
  'x-ai/grok-4.1-fast': 'Grok 4.1 Fast',
  'x-ai/grok-4.1-fast:free': 'Grok 4.1 Fast',
};

// Get display name for a model
export function getModelDisplayName(model: string): string {
  return MODEL_DISPLAY_NAMES[model] || model.split('/').pop() || model;
}

// Connection type colors
export const CONNECTION_TYPE_COLORS: Record<ConnectionType, string> = {
  supports: '#22c55e',     // green
  contradicts: '#ef4444',  // red
  extends: '#3b82f6',      // blue
  questions: '#f97316',    // orange
};
