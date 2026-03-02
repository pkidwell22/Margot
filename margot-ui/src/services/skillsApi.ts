/**
 * Skills API Client
 *
 * Functions for interacting with the skills API endpoints.
 */

import { API_URL } from '../config/api';

const API_BASE_URL = API_URL;

export interface SkillSummary {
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
}

export interface RefreshResponse {
  success: boolean;
  skills_count: number;
  skill_names: string[];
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

  async createSkill(name: string, description: string, content = ''): Promise<void> {
    const response = await fetch(`${API_BASE_URL}/skills`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name, description, content })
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
  }
};
