/**
 * Skills API Client
 *
 * Functions for interacting with the skills API endpoints.
 */

import { API_URL } from '../config/api';

const API_BASE_URL = API_URL;

export type SkillArchetype = 'regular' | 'browser' | 'marketing' | 'email_labels';

export interface SkillUiMetadata {
  icon?: string;
  color?: string;
  summary?: string;
}

export interface SkillSummaryBase {
  homepage?: string | null;
  primary_env?: string | null;
  requires?: Record<string, string[]> | null;
  install?: Array<Record<string, unknown>> | null;
  required_context?: string[] | null;
  success_criteria?: string | null;
  agent_types?: string[] | null;
  triggers?: string[] | null;
  domains?: string[] | null;
  url_patterns?: string[] | null;
  tags?: string[] | null;
  max_context_tokens?: number | null;
  allowed_tools?: string[] | null;
  archetype?: SkillArchetype | null;
  force_inject_phrases?: string[] | null;
  slash_commands?: string[] | null;
  ui?: SkillUiMetadata | null;
  force_inject?: boolean;
  available_only?: boolean;
}

export interface SkillSummary extends SkillSummaryBase {
  name: string;
  description: string;
  path: string;
  last_modified: string | null;
  has_scripts: boolean;
  has_references: boolean;
}

export interface SkillDetail extends SkillSummary {
  content: string;
  scripts: Record<string, string>;
  references: Record<string, string>;
  license?: string | null;
  metadata?: Record<string, unknown>;
}

export interface CreateSkillRequest extends SkillSummaryBase {
  name: string;
  description: string;
  content?: string;
}

export interface RefreshResponse {
  success: boolean;
  skills_count: number;
  skill_names: string[];
}

export interface SkillMatchReason {
  kind: string;
  weight: number;
  detail: string;
}

export interface PartitionedSkillDebug {
  name: string;
  score: number;
  tier: 'inject' | 'available' | 'ignored';
  reasons: SkillMatchReason[];
  force_inject: boolean;
  available_only: boolean;
}

export interface DebugPartitionResponse {
  task: string;
  url?: string | null;
  agent_type: string;
  high_threshold: number;
  low_threshold: number;
  inject_budget: number;
  inject_tokens_used: number;
  inject_skills: PartitionedSkillDebug[];
  available_skills: PartitionedSkillDebug[];
  ignored_skills: PartitionedSkillDebug[];
  total_candidates: number;
  context_preview?: string | null;
}

async function handleResponse<T>(response: Response): Promise<T> {
  if (!response.ok) {
    const error = await response.json().catch(() => ({ detail: 'Unknown error' }));
    throw new Error(error.detail || `HTTP ${response.status}`);
  }
  return response.json();
}

export const skillsApi = {
  async listSkills(agentType?: string): Promise<SkillSummary[]> {
    const url = agentType
      ? `${API_BASE_URL}/skills?agent_type=${encodeURIComponent(agentType)}`
      : `${API_BASE_URL}/skills`;
    const response = await fetch(url);
    return handleResponse(response);
  },

  async getSkill(name: string, includeResources = false): Promise<SkillDetail> {
    const url = `${API_BASE_URL}/skills/${name}?include_resources=${includeResources}`;
    const response = await fetch(url);
    return handleResponse(response);
  },

  async getSkillRaw(name: string): Promise<{ content: string }> {
    const response = await fetch(`${API_BASE_URL}/skills/${name}/raw`);
    return handleResponse(response);
  },

  async updateSkill(name: string, content: string): Promise<void> {
    const response = await fetch(`${API_BASE_URL}/skills/${name}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ content })
    });
    return handleResponse(response);
  },

  async createSkill(request: CreateSkillRequest): Promise<void> {
    const response = await fetch(`${API_BASE_URL}/skills`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(request)
    });
    return handleResponse(response);
  },

  async deleteSkill(name: string): Promise<void> {
    const response = await fetch(`${API_BASE_URL}/skills/${name}`, {
      method: 'DELETE'
    });
    return handleResponse(response);
  },

  async refreshSkills(): Promise<RefreshResponse> {
    const response = await fetch(`${API_BASE_URL}/skills/refresh`, {
      method: 'POST'
    });
    return handleResponse(response);
  },

  async debugPartition(task: string, agentType: string, url?: string): Promise<DebugPartitionResponse> {
    const params = new URLSearchParams({ task, agent_type: agentType });
    if (url) params.set('url', url);

    const response = await fetch(`${API_BASE_URL}/skills/debug-partition?${params.toString()}`, {
      method: 'POST'
    });
    return handleResponse(response);
  }
};
