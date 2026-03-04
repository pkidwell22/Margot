import { API_URL } from '../config/api';
import { getUserId } from '../utils/userManager';

type HttpError = Error & { status?: number };

export type GmailSlot = 'work' | 'personal';

export interface GoogleCloudConnection {
  id: string;
  user_id: string;
  name: string;
  description?: string | null;
  connection_type: string;
  google_email: string;
  is_active: boolean;
  is_default: boolean;
}

interface ReconnectGmailSlotResponse {
  success: boolean;
  slot: GmailSlot;
  connection: GoogleCloudConnection;
  message: string;
}

async function getErrorDetail(response: Response): Promise<string> {
  try {
    const payload = await response.json();
    if (typeof payload?.detail === 'string') {
      return payload.detail;
    }

    if (Array.isArray(payload?.detail)) {
      const validationErrors = payload.detail
        .map((entry: unknown) => {
          if (!entry || typeof entry !== 'object') {
            return null;
          }

          const item = entry as { msg?: unknown; loc?: unknown };
          const msg = typeof item.msg === 'string' ? item.msg : null;
          const loc = Array.isArray(item.loc)
            ? item.loc.filter((part): part is string | number => typeof part === 'string' || typeof part === 'number').join('.')
            : null;

          if (msg && loc) {
            return `${loc}: ${msg}`;
          }
          return msg;
        })
        .filter((line: unknown): line is string => typeof line === 'string' && line.trim().length > 0);

      if (validationErrors.length > 0) {
        return validationErrors.join('; ');
      }
    }
  } catch {
    // Ignore parse errors and fall back to status text.
  }
  return response.statusText || 'Request failed';
}

export async function reconnectGmailSlot(
  slot: GmailSlot,
  signal?: AbortSignal,
): Promise<ReconnectGmailSlotResponse> {
  const userId = getUserId();
  const params = new URLSearchParams({ user_id: userId });

  const response = await fetch(`${API_URL}/google-cloud/connections/oauth/reconnect-productivity?${params}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ slot }),
    signal,
  });

  if (!response.ok) {
    const detail = await getErrorDetail(response);
    const error = new Error(`Failed to reconnect Gmail (${response.status}): ${detail}`) as HttpError;
    error.status = response.status;
    throw error;
  }

  return response.json();
}

export async function cancelGmailSlotOAuthFlow(
  slot: GmailSlot,
  signal?: AbortSignal,
): Promise<void> {
  const userId = getUserId();
  const params = new URLSearchParams({ user_id: userId });

  const response = await fetch(`${API_URL}/google-cloud/connections/oauth/cancel-slot?${params}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ slot }),
    signal,
  });

  if (!response.ok) {
    const detail = await getErrorDetail(response);
    const error = new Error(`Failed to cancel OAuth flow (${response.status}): ${detail}`) as HttpError;
    error.status = response.status;
    throw error;
  }
}
