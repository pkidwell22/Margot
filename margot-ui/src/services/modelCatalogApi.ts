/**
 * Model catalog API client for coordinator model selection (Phase 3).
 *
 * Provides session-level caching so the catalog is fetched once and
 * shared across ModelPicker, ThinkingLevelPicker, and any other consumer.
 */

import { API_BASE_URL } from '../config/api';

export interface CoordinatorModelOption {
  id: string;
  display_name: string;
  subtitle?: string;
  provider: string;
  tier: 'certified' | 'fallback-assisted' | 'experimental';
  badges: string[];
  warnings: string[];
  latency_class: string;
  cost_class: string;
  is_default: boolean;
  selection_policy: { allowed: boolean; requires_confirmation: boolean };
  recommended_for: string[];
  reasoning?: {
    supported: boolean;
    levels_supported: boolean;
  };
}

export interface CatalogResponse {
  default_model: string;
  recommended_model: string;
  catalog_version: string;
  models: CoordinatorModelOption[];
}

// --- Session-level cache (shared across all consumers) ---

let cachedCatalog: CatalogResponse | null = null;
let cachedExperimental: CatalogResponse | null = null;

/**
 * Fetch available coordinator models from the backend catalog.
 * Populates the shared session cache.
 */
export async function fetchCoordinatorModels(
  includeExperimental: boolean = false,
): Promise<CatalogResponse> {
  // Return from cache if available
  const cached = includeExperimental ? cachedExperimental : cachedCatalog;
  if (cached) return cached;

  const params = new URLSearchParams();
  if (includeExperimental) {
    params.set('include_experimental', 'true');
  }

  const url = `${API_BASE_URL}/api/models/coordinator?${params.toString()}`;
  const response = await fetch(url);

  if (!response.ok) {
    throw new Error(`Failed to fetch coordinator models: ${response.status}`);
  }

  const data: CatalogResponse = await response.json();

  // Populate cache
  if (includeExperimental) {
    cachedExperimental = data;
  } else {
    cachedCatalog = data;
  }

  return data;
}

/** Return the cached standard catalog (null if not yet fetched). */
export function getCachedCatalog(): CatalogResponse | null {
  return cachedCatalog;
}

/** Return the cached experimental catalog (null if not yet fetched). */
export function getCachedExperimentalCatalog(): CatalogResponse | null {
  return cachedExperimental;
}

/** Look up a model's catalog entry from the session cache. */
export function getCachedModelEntry(modelId: string | null): CoordinatorModelOption | undefined {
  if (!modelId) {
    return cachedCatalog?.models.find((m) => m.is_default)
      ?? cachedExperimental?.models.find((m) => m.is_default);
  }
  return cachedCatalog?.models.find((m) => m.id === modelId)
    ?? cachedExperimental?.models.find((m) => m.id === modelId);
}
