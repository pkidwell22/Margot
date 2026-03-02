/**
 * Centralized API configuration.
 *
 * Every frontend file that talks to the backend MUST import from here
 * rather than hardcoding URLs.  This is the single source of truth for
 * the backend base URL and all derived endpoint URLs.
 */

/** Root URL of the backend server (no trailing slash). */
export const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000';

/** Alias for backward compatibility. */
export const API_BASE = API_BASE_URL;

/** Base path for REST API endpoints. */
export const API_URL = `${API_BASE_URL}/api`;

/** Chat completions endpoint (Coordinator / Grok). */
export const API_CHAT_URL = `${API_URL}/chat/completions`;

/** Coding agent endpoint (Freya). */
export const API_CODING_URL = `${API_URL}/chat/coding`;
