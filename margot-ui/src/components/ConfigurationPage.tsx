import { Fragment, useEffect, useMemo, useRef, useState } from 'react';
import { invoke } from '@tauri-apps/api/core';
import {
  cancelGmailSlotOAuthFlow,
  reconnectGmailSlot,
  type GmailSlot,
} from '../services/googleCloudConnectionsApi';
import {
  fetchCoordinatorModels,
  type CatalogResponse,
} from '../services/modelCatalogApi';
import { logger } from '../utils/logger';

type EnvEntry = {
  key: string;
  placeholder: string;
};

type EnvGroup = {
  title: string;
  entries: EnvEntry[];
};

type ConfigSection = {
  id: string;
  title: string;
  kind: 'env' | 'email' | 'directories' | 'models';
  entries?: EnvEntry[];
};

type DirectoryAccessMode = 'read' | 'read-write';

type DirectoryAccessEntry = {
  path: string;
  access: DirectoryAccessMode;
};

const PINNED_SECTIONS_STORAGE_KEY = 'margot.configuration.pinnedSections';
const DIRECTORY_ACCESS_STORAGE_KEY = 'margot.configuration.allowedDirectories';

type EmailConnectionUiState = {
  isConnecting: boolean;
  successMessage: string | null;
  errorMessage: string | null;
};

const INITIAL_EMAIL_CONNECTION_STATE: Record<GmailSlot, EmailConnectionUiState> = {
  work: { isConnecting: false, successMessage: null, errorMessage: null },
  personal: { isConnecting: false, successMessage: null, errorMessage: null },
};

function normalizeDirectoryAccessList(value: unknown): DirectoryAccessEntry[] {
  if (!Array.isArray(value)) {
    return [];
  }

  const normalized: DirectoryAccessEntry[] = [];
  const seen = new Set<string>();

  for (const entry of value) {
    const rawPath = typeof entry === 'string'
      ? entry
      : entry && typeof entry === 'object' && 'path' in entry
        ? entry.path
        : '';
    const path = typeof rawPath === 'string' ? rawPath.trim() : '';

    if (!path || seen.has(path)) {
      continue;
    }

    const rawAccess = entry && typeof entry === 'object' && 'access' in entry ? entry.access : undefined;
    const access: DirectoryAccessMode = rawAccess === 'read-write' ? 'read-write' : 'read';

    seen.add(path);
    normalized.push({ path, access });
  }

  return normalized;
}

function directoryAccessListsEqual(left: DirectoryAccessEntry[], right: DirectoryAccessEntry[]): boolean {
  if (left.length !== right.length) {
    return false;
  }

  return left.every((value, index) => value.path === right[index]?.path && value.access === right[index]?.access);
}

function directoryLabel(path: string): string {
  const parts = path.split(/[\\/]/).filter(Boolean);
  return parts[parts.length - 1] || path;
}

function loadAllowedDirectories(): DirectoryAccessEntry[] {
  try {
    const raw = window.localStorage.getItem(DIRECTORY_ACCESS_STORAGE_KEY);
    return normalizeDirectoryAccessList(raw ? JSON.parse(raw) : []);
  } catch (error) {
    logger.warn('[Configuration] Failed to load saved directory access settings:', error);
    return [];
  }
}

function persistAllowedDirectories(entries: DirectoryAccessEntry[]): void {
  try {
    window.localStorage.setItem(DIRECTORY_ACCESS_STORAGE_KEY, JSON.stringify(entries));
  } catch (error) {
    logger.warn('[Configuration] Failed to persist directory access settings:', error);
  }
}

async function loadNativeAllowedDirectories(): Promise<DirectoryAccessEntry[] | null> {
  try {
    const cfg = await invoke<{ allowedDirectories?: DirectoryAccessEntry[] | string[] }>('get_desktop_config');
    return normalizeDirectoryAccessList(cfg?.allowedDirectories ?? []);
  } catch {
    return null;
  }
}

async function persistNativeAllowedDirectories(entries: DirectoryAccessEntry[]): Promise<DirectoryAccessEntry[] | null> {
  try {
    const cfg = await invoke<{ allowedDirectories?: DirectoryAccessEntry[] | string[] }>('set_allowed_directories', {
      allowedDirectories: entries,
    });
    return normalizeDirectoryAccessList(cfg?.allowedDirectories ?? []);
  } catch (error) {
    logger.warn('[Configuration] Failed to persist native directory access settings:', error);
    return null;
  }
}

const FRONTEND_ENV_GROUPS: EnvGroup[] = [
  {
    title: 'Core API Keys',
    entries: [
      { key: 'OPENROUTER_API_KEY', placeholder: 'your_openrouter_api_key_here' },
      { key: 'OPENROUTER_SITE_URL', placeholder: 'https://margot.app' },
      { key: 'OPENROUTER_APP_NAME', placeholder: 'Margot AI Assistant' },
      { key: 'FIRECRAWL_API_KEY', placeholder: 'your_firecrawl_api_key_here' },
      { key: 'GITHUB_TOKEN', placeholder: 'your_github_token_here' },
      { key: 'OPENAI_API_KEY', placeholder: 'your_openai_api_key_here' },
      { key: 'EMBEDDING_MODEL', placeholder: 'text-embedding-3-small' },
      { key: 'EMBEDDING_DIMENSIONS', placeholder: '1536' },
    ],
  },
  {
    title: 'Model Defaults',
    entries: [
      { key: 'COORDINATOR_MODEL', placeholder: 'x-ai/grok-4.1-fast' },
      { key: 'WRITER_MODEL', placeholder: 'gpt-oss-120b' },
      { key: 'FAST_MODEL', placeholder: 'gpt-4o-mini' },
      { key: 'BROWSER_MODEL', placeholder: 'google/gemini-3-flash-preview' },
      { key: 'BROWSER_MODEL_FALLBACK', placeholder: 'google/gemini-2.5-flash' },
      { key: 'BROWSER_VISION_MODEL', placeholder: 'anthropic/claude-sonnet-4-20250514' },
      { key: 'DEFAULT_TEMPERATURE', placeholder: '0.3' },
      { key: 'DEFAULT_MAX_TOKENS', placeholder: '4096' },
    ],
  },
  {
    title: 'Image / Video',
    entries: [
      { key: 'GOOGLE_AI_STUDIO_API_KEY', placeholder: 'your_google_ai_studio_api_key_here' },
      { key: 'IMAGE_MODEL', placeholder: 'gemini-3-pro-image-preview' },
      { key: 'IMAGE_DEFAULT_RESOLUTION', placeholder: '2K' },
      { key: 'IMAGE_ENABLE_SEARCH_GROUNDING', placeholder: 'true' },
    ],
  },
  {
    title: 'Voice',
    entries: [
      { key: 'ELEVENLABS_API_KEY', placeholder: 'your_elevenlabs_api_key_here' },
      { key: 'ELEVENLABS_VOICE_ID', placeholder: '(empty)' },
      { key: 'ELEVENLABS_MODEL', placeholder: 'eleven_turbo_v2_5' },
      { key: 'ELEVENLABS_API_URL', placeholder: 'https://api.elevenlabs.io/v1' },
    ],
  },
  {
    title: 'Database',
    entries: [
      { key: 'POSTGRES_HOST', placeholder: 'localhost' },
      { key: 'POSTGRES_PORT', placeholder: '5432' },
      { key: 'POSTGRES_DB', placeholder: 'margot' },
      { key: 'POSTGRES_USER', placeholder: 'margot' },
      { key: 'POSTGRES_PASSWORD', placeholder: 'margot_dev_password' },
    ],
  },
  {
    title: 'Server',
    entries: [
      { key: 'ENVIRONMENT', placeholder: 'development' },
      { key: 'DEBUG', placeholder: 'false' },
      { key: 'DEBUG_VERBOSE', placeholder: 'false' },
      { key: 'API_HOST', placeholder: '127.0.0.1' },
      { key: 'API_PORT', placeholder: '8000' },
      { key: 'ADMIN_API_KEY', placeholder: '(empty)' },
    ],
  },
  {
    title: 'Google Cloud Multi-Connection',
    entries: [
      { key: 'GOOGLE_CLIENT_SECRET_PATH', placeholder: '/absolute/path/to/marketing-client-secret.json' },
      { key: 'GOOGLE_CLIENT_SECRET_PATH_2', placeholder: '/absolute/path/to/productivity-client-secret.json' },
      { key: 'ENCRYPTION_KEY', placeholder: 'generate_fernet_key_here' },
      { key: 'DEFAULT_USER_ID', placeholder: 'default-user' },
    ],
  },
  {
    title: 'Research Source Keys',
    entries: [
      { key: 'PUBMED_API_KEY', placeholder: 'your_pubmed_api_key_here' },
    ],
  },
  {
    title: 'Anthropic (Browser/Mac control paths)',
    entries: [{ key: 'ANTHROPIC_API_KEY', placeholder: 'your_anthropic_api_key_here' }],
  },
  {
    title: 'APNS + Notification Orchestrator',
    entries: [
      { key: 'WORKER_MODE', placeholder: 'off' },
      { key: 'WORKER_BATCH_SIZE', placeholder: '100' },
      { key: 'WORKER_LEASE_SECONDS', placeholder: '30' },
      { key: 'APNS_ENABLED', placeholder: 'false' },
      { key: 'APNS_KEY_ID', placeholder: '(empty)' },
      { key: 'APNS_TEAM_ID', placeholder: '(empty)' },
      { key: 'APNS_BUNDLE_ID', placeholder: 'com.mountainmeadowsystems.margot' },
      { key: 'APNS_PRIVATE_KEY_PATH', placeholder: '(empty)' },
      { key: 'APNS_ENVIRONMENT', placeholder: 'sandbox' },
      { key: 'NOTIFICATION_ORCHESTRATOR_ENABLED', placeholder: 'false' },
      { key: 'DUAL_SEND_CRITICAL_ENABLED', placeholder: 'false' },
    ],
  },
  {
    title: 'Generated Skills + Skills V2',
    entries: [
      { key: 'ENABLE_GENERATED_SKILLS', placeholder: 'false' },
      { key: 'ENABLE_SKILLS_V2', placeholder: 'false' },
      { key: 'SKILLS_DIR', placeholder: 'skills' },
      { key: 'SKILL_COORDINATOR_HIGH_THRESHOLD', placeholder: '120' },
      { key: 'SKILL_COORDINATOR_LOW_THRESHOLD', placeholder: '60' },
      { key: 'SKILL_INJECT_BUDGET_TOKENS', placeholder: '3000' },
    ],
  },
  {
    title: 'User Profile (Browser Agent)',
    entries: [
      { key: 'USER_PROFILE_PATH', placeholder: 'config/user_profile.json' },
      { key: 'USER_PROFILE_NAME', placeholder: '(optional override)' },
      { key: 'USER_PROFILE_EMAIL', placeholder: '(optional override)' },
      { key: 'USER_PROFILE_PHONE', placeholder: '(optional override)' },
      { key: 'USER_PROFILE_LOCATION', placeholder: '(optional override)' },
      { key: 'USER_PROFILE_GOOGLE_ACCOUNT', placeholder: '(optional override)' },
      { key: 'USER_PROFILE_RESUME_PATH', placeholder: '(optional override)' },
    ],
  },
  {
    title: 'Digest Service',
    entries: [
      { key: 'DIGEST_USER_ID', placeholder: 'your-user-uuid-here' },
      { key: 'DIGEST_RECIPIENT_EMAIL', placeholder: '(empty)' },
      { key: 'DIGEST_GMAIL_CONNECTION_NAME', placeholder: 'Mountain Meadow Gmail' },
    ],
  },
  {
    title: 'Maintenance',
    entries: [
      { key: 'ENABLE_PERIODIC_MAINTENANCE', placeholder: 'false' },
      { key: 'PERIODIC_MAINTENANCE_INTERVAL_SECONDS', placeholder: '600' },
    ],
  },
];

function isSecretKey(key: string): boolean {
  return /(KEY|TOKEN|PASSWORD|SECRET|PRIVATE_KEY|CLIENT_SECRET|ENCRYPTION_KEY)/.test(key);
}

export function ConfigurationPage() {
  const menuRef = useRef<HTMLDivElement | null>(null);
  const oauthAbortControllersRef = useRef<Partial<Record<GmailSlot, AbortController>>>({});
  const directoryInputRef = useRef<HTMLInputElement | null>(null);

  const sections = useMemo<ConfigSection[]>(
    () => [
      {
        id: 'openrouter-models',
        title: 'OpenRouter Models',
        kind: 'models' as const,
      },
      ...FRONTEND_ENV_GROUPS.map((group) => ({
        id: `env-${group.title.toLowerCase().replace(/[^a-z0-9]+/g, '-')}`,
        title: group.title,
        kind: 'env' as const,
        entries: group.entries,
      })),
      {
        id: 'directory-access',
        title: 'Desktop Directory Access',
        kind: 'directories' as const,
      },
      {
        id: 'email-connections',
        title: 'Email Connections',
        kind: 'email' as const,
      },
    ],
    []
  );

  const [menuOpen, setMenuOpen] = useState(false);
  const [activeSectionId, setActiveSectionId] = useState<string>(sections[0]?.id ?? 'email-connections');
  const [pinnedSectionIds, setPinnedSectionIds] = useState<string[]>(() => {
    try {
      const raw = window.localStorage.getItem(PINNED_SECTIONS_STORAGE_KEY);
      if (!raw) {
        return [];
      }

      const parsed = JSON.parse(raw);
      if (!Array.isArray(parsed)) {
        return [];
      }

      return Array.from(new Set(parsed.filter((id): id is string => typeof id === 'string')));
    } catch {
      return [];
    }
  });
  const [sectionDraftValues, setSectionDraftValues] = useState<Record<string, string>>({});
  const [savedSectionValues, setSavedSectionValues] = useState<Record<string, string>>({});
  const [savedDirectoryEntries, setSavedDirectoryEntries] = useState<DirectoryAccessEntry[]>(() => loadAllowedDirectories());
  const [directoryDraftEntries, setDirectoryDraftEntries] = useState<DirectoryAccessEntry[]>(() => loadAllowedDirectories());
  const [emailConnectionState, setEmailConnectionState] = useState<Record<GmailSlot, EmailConnectionUiState>>(
    INITIAL_EMAIL_CONNECTION_STATE,
  );
  const [modelCatalog, setModelCatalog] = useState<CatalogResponse | null>(null);
  const [modelCatalogLoading, setModelCatalogLoading] = useState(false);
  const [modelCatalogError, setModelCatalogError] = useState<string | null>(null);

  const activeSection = sections.find((section) => section.id === activeSectionId) || sections[0];
  const pinnedSectionSet = useMemo(() => new Set(pinnedSectionIds), [pinnedSectionIds]);
  const orderedSections = useMemo(() => {
    const pinned = sections.filter((section) => pinnedSectionSet.has(section.id));
    const unpinned = sections.filter((section) => !pinnedSectionSet.has(section.id));
    return [...pinned, ...unpinned];
  }, [sections, pinnedSectionSet]);
  const pinnedCount = orderedSections.filter((section) => pinnedSectionSet.has(section.id)).length;
  const activeEntryKeys = activeSection?.entries?.map((entry) => entry.key) ?? [];
  const activeSectionDirty = activeSection?.kind === 'directories'
    ? !directoryAccessListsEqual(directoryDraftEntries, savedDirectoryEntries)
    : activeEntryKeys.some((key) => (sectionDraftValues[key] ?? '') !== (savedSectionValues[key] ?? ''));
  const isAnyEmailConnecting = emailConnectionState.work.isConnecting || emailConnectionState.personal.isConnecting;
  const readWriteDirectoryCount = directoryDraftEntries.filter((entry) => entry.access === 'read-write').length;

  const setDraftValue = (key: string, value: string) => {
    setSectionDraftValues((prev) => ({ ...prev, [key]: value }));
  };

  const saveActiveSectionDrafts = () => {
    if (activeSection?.kind === 'directories') {
      persistAllowedDirectories(directoryDraftEntries);
      setSavedDirectoryEntries(directoryDraftEntries);
      void persistNativeAllowedDirectories(directoryDraftEntries);
      return;
    }

    if (!activeSection?.entries?.length) {
      return;
    }

    setSavedSectionValues((prev) => {
      const next = { ...prev };
      for (const entry of activeSection.entries || []) {
        next[entry.key] = sectionDraftValues[entry.key] ?? '';
      }
      return next;
    });
  };

  const clearActiveSectionDrafts = () => {
    if (activeSection?.kind === 'directories') {
      persistAllowedDirectories([]);
      setSavedDirectoryEntries([]);
      setDirectoryDraftEntries([]);
      void persistNativeAllowedDirectories([]);
      return;
    }

    if (!activeSection?.entries?.length) {
      return;
    }

    setSectionDraftValues((prev) => {
      const next = { ...prev };
      for (const entry of activeSection.entries || []) {
        delete next[entry.key];
      }
      return next;
    });
  };

  const toggleSectionPin = (sectionId: string) => {
    setPinnedSectionIds((prev) =>
      prev.includes(sectionId) ? prev.filter((id) => id !== sectionId) : [...prev, sectionId]
    );
  };

  const addAllowedDirectory = () => {
    void (async () => {
      try {
        const selected = await invoke<string | null>('pick_directory');
        if (!selected) {
          return;
        }

        updateAllowedDirectories((prev) => (
          prev.some((entry) => entry.path === selected)
            ? prev
            : [...prev, { path: selected, access: 'read' }]
        ));
      } catch {
        directoryInputRef.current?.click();
      }
    })();
  };

  const updateAllowedDirectories = (updater: (prev: DirectoryAccessEntry[]) => DirectoryAccessEntry[]) => {
    setDirectoryDraftEntries((prev) => {
      const next = normalizeDirectoryAccessList(updater(prev));
      persistAllowedDirectories(next);
      setSavedDirectoryEntries(next);
      void persistNativeAllowedDirectories(next);
      return next;
    });
  };

  const handleDirectorySelected = (event: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(event.target.files || []);
    if (files.length === 0) {
      return;
    }

    const first = files[0] as File & { path?: string; webkitRelativePath?: string };
    const filePath = first.path;
    const relativePath = first.webkitRelativePath || '';
    const folderName = relativePath.split('/')[0] || '';

    let normalizedPath = '';

    if (filePath && folderName) {
      const suffix = `/${folderName}`;
      const normalizedFilePath = filePath.replace(/\\/g, '/');
      const matchIndex = normalizedFilePath.lastIndexOf(suffix);
      normalizedPath = matchIndex >= 0 ? normalizedFilePath.slice(0, matchIndex + suffix.length) : normalizedFilePath;
    } else if (folderName) {
      normalizedPath = folderName;
    }

    if (normalizedPath) {
      updateAllowedDirectories((prev) => (
        prev.some((entry) => entry.path === normalizedPath)
          ? prev
          : [...prev, { path: normalizedPath, access: 'read' }]
      ));
    } else {
      logger.warn('[Configuration] Directory picker did not provide a usable folder path');
    }

    event.target.value = '';
  };

  const removeAllowedDirectory = (path: string) => {
    updateAllowedDirectories((prev) => prev.filter((entry) => entry.path !== path));
  };

  const setAllowedDirectoryAccess = (path: string, access: DirectoryAccessMode) => {
    updateAllowedDirectories((prev) => prev.map((entry) => (entry.path === path ? { ...entry, access } : entry)));
  };

  const setEmailSlotState = (slot: GmailSlot, patch: Partial<EmailConnectionUiState>) => {
    setEmailConnectionState((prev) => ({
      ...prev,
      [slot]: {
        ...prev[slot],
        ...patch,
      },
    }));
  };

  const toUserFacingOAuthError = (error: unknown): string => {
    if (error instanceof Error) {
      if (error.name === 'AbortError') {
        return 'Connection cancelled. Select the correct browser and try again.';
      }

      const raw = error.message || '';
      const lowered = raw.toLowerCase();
      if (lowered.includes('cancelled') || lowered.includes('canceled') || lowered.includes('timed out')) {
        return 'OAuth was cancelled or timed out. Select the correct browser and try again.';
      }

      const cleaned = raw.replace(/^Failed to reconnect Gmail \(\d+\):\s*/i, '').trim();
      if (cleaned.length > 0) {
        return cleaned;
      }
    }

    return 'Unable to connect Gmail right now. Please try again.';
  };

  const connectGmailSlot = async (slot: GmailSlot) => {
    if (isAnyEmailConnecting) {
      return;
    }

    const controller = new AbortController();
    oauthAbortControllersRef.current[slot] = controller;

    setEmailSlotState(slot, {
      isConnecting: true,
      successMessage: null,
      errorMessage: null,
    });

    try {
      const result = await reconnectGmailSlot(slot, controller.signal);
      setEmailSlotState(slot, {
        isConnecting: false,
        successMessage: `Connected as ${result.connection.google_email}`,
        errorMessage: null,
      });
    } catch (error) {
      setEmailSlotState(slot, {
        isConnecting: false,
        successMessage: null,
        errorMessage: toUserFacingOAuthError(error),
      });
    } finally {
      delete oauthAbortControllersRef.current[slot];
    }
  };

  const cancelGmailSlotConnect = async (slot: GmailSlot) => {
    const controller = oauthAbortControllersRef.current[slot];
    if (controller) {
      controller.abort();
    }

    try {
      await cancelGmailSlotOAuthFlow(slot);
    } catch (error) {
      logger.warn('[Configuration] Failed to cancel OAuth flow cleanly:', error);
    }

    setEmailSlotState(slot, {
      isConnecting: false,
      successMessage: null,
      errorMessage: 'Connection cancelled. Select the correct browser and try again.',
    });
  };

  useEffect(() => {
    const validIds = new Set(sections.map((section) => section.id));
    setPinnedSectionIds((prev) => {
      const normalized = Array.from(new Set(prev.filter((id) => validIds.has(id))));
      if (normalized.length === prev.length && normalized.every((id, index) => id === prev[index])) {
        return prev;
      }
      return normalized;
    });
  }, [sections]);

  useEffect(() => {
    try {
      window.localStorage.setItem(PINNED_SECTIONS_STORAGE_KEY, JSON.stringify(pinnedSectionIds));
    } catch {
      // Ignore localStorage write errors.
    }
  }, [pinnedSectionIds]);

  useEffect(() => {
    const persisted = loadAllowedDirectories();
    setSavedDirectoryEntries((prev) => (directoryAccessListsEqual(prev, persisted) ? prev : persisted));
    setDirectoryDraftEntries((prev) => (directoryAccessListsEqual(prev, persisted) ? prev : persisted));

    void (async () => {
      const native = await loadNativeAllowedDirectories();
      if (native == null) {
        await persistNativeAllowedDirectories(persisted);
        return;
      }

      persistAllowedDirectories(native);
      setSavedDirectoryEntries((prev) => (directoryAccessListsEqual(prev, native) ? prev : native));
      setDirectoryDraftEntries((prev) => (directoryAccessListsEqual(prev, native) ? prev : native));
    })();
  }, []);

  useEffect(() => {
    if (!menuOpen) {
      return;
    }

    const handleOutsideClick = (event: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(event.target as Node)) {
        setMenuOpen(false);
      }
    };

    document.addEventListener('mousedown', handleOutsideClick);
    return () => document.removeEventListener('mousedown', handleOutsideClick);
  }, [menuOpen]);

  useEffect(() => {
    if (activeSectionId !== 'openrouter-models' || modelCatalog) {
      return;
    }

    let cancelled = false;
    setModelCatalogLoading(true);
    setModelCatalogError(null);

    fetchCoordinatorModels(true)
      .then((data) => {
        if (!cancelled) {
          setModelCatalog(data);
        }
      })
      .catch((error) => {
        if (!cancelled) {
          setModelCatalogError(error instanceof Error ? error.message : 'Failed to load models');
        }
      })
      .finally(() => {
        if (!cancelled) {
          setModelCatalogLoading(false);
        }
      });

    return () => { cancelled = true; };
  }, [activeSectionId, modelCatalog]);

  useEffect(() => {
    return () => {
      const controllers = oauthAbortControllersRef.current;
      (Object.keys(controllers) as GmailSlot[]).forEach((slot) => {
        controllers[slot]?.abort();
      });
    };
  }, []);

  return (
    <div className="scheduled-tasks-page configuration-page">
      <input
        ref={directoryInputRef}
        type="file"
        className="cp-directory-input"
        onChange={handleDirectorySelected}
        {...({ webkitdirectory: '', directory: '' } as Record<string, string>)}
      />
      <div className="st-header">
        <div className="st-header-left">
          <h1 className="st-title">Configuration</h1>
          <p className="st-subtitle">Review desktop environment templates, allowed folders, and connection placeholders</p>
        </div>
      </div>

      <div className="st-divider" />

      <section className="cp-section">
        <h2 className="cp-section-title">Configuration Sections</h2>
        <p className="cp-section-subtitle">Use the menu to focus one section at a time.</p>

        <div className="cp-menu-row" ref={menuRef}>
          <button
            type="button"
            className={`cp-section-select-btn ${menuOpen ? 'active' : ''}`}
            onClick={() => setMenuOpen((open) => !open)}
            aria-haspopup="menu"
            aria-expanded={menuOpen}
            aria-label="Open configuration sections menu"
          >
            <span>{activeSection?.title || 'Select section'}</span>
            <svg
              className={`cp-section-select-chevron ${menuOpen ? 'open' : ''}`}
              width="14"
              height="14"
              viewBox="0 0 16 16"
              fill="none"
              aria-hidden="true"
            >
              <path d="M4 6.5L8 10.5L12 6.5" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </button>

          {menuOpen && (
            <div className="cp-section-menu" role="menu" aria-label="Configuration sections">
              {orderedSections.map((section, index) => {
                const isActive = section.id === activeSection?.id;
                const isPinned = pinnedSectionSet.has(section.id);
                const showDivider = pinnedCount > 0 && index === pinnedCount;

                return (
                  <Fragment key={section.id}>
                    {showDivider && <div className="cp-section-menu-divider" />}
                    <div className="cp-section-menu-row">
                      <button
                        type="button"
                        role="menuitem"
                        className={`cp-section-menu-item ${isActive ? 'active' : ''}`}
                        onClick={() => {
                          setActiveSectionId(section.id);
                          setMenuOpen(false);
                        }}
                      >
                        <span className="cp-section-menu-label">{section.title}</span>
                      </button>

                      <button
                        type="button"
                        className={`cp-section-pin-btn ${isPinned ? 'active' : ''}`}
                        aria-label={isPinned ? `Unpin ${section.title}` : `Pin ${section.title}`}
                        title={isPinned ? 'Unpin section' : 'Pin section'}
                        onClick={(event) => {
                          event.stopPropagation();
                          toggleSectionPin(section.id);
                        }}
                      >
                        <svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                          <circle cx="8" cy="4.75" r="2.25" stroke="currentColor" strokeWidth="1.5" />
                          <path d="M8 7.5V12.75" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
                          <path d="M6.5 11.25L8 12.75L9.5 11.25" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
                        </svg>
                      </button>
                    </div>
                  </Fragment>
                );
              })}
            </div>
          )}
        </div>

        {activeSection?.kind === 'env' && activeSection.entries && (
          <div className="cp-active-panel">
            <div className="cp-env-group-card cp-env-group-card-single">
              <div className="cp-panel-subsection-header">
                <div>
                  <h3 className="cp-env-group-title">{activeSection.title}</h3>
                  <p className="cp-panel-subsection-note">
                    Local draft only for now (UI placeholder, not wired to backend/env writes).
                  </p>
                </div>
                <div className="cp-panel-actions">
                  {activeSectionDirty && (
                    <button type="button" className="cp-save-btn" onClick={saveActiveSectionDrafts}>
                      Save
                    </button>
                  )}
                  <button type="button" className="cp-clear-drafts-btn" onClick={clearActiveSectionDrafts}>
                    Clear section
                  </button>
                </div>
              </div>

              <div className="cp-user-values-rows">
                {activeSection.entries.map((entry) => {
                  const secret = isSecretKey(entry.key);
                  return (
                    <div key={`${entry.key}-draft`} className="cp-user-values-row">
                      <label className="cp-user-values-key" htmlFor={`draft-${entry.key}`}>
                        {entry.key}
                      </label>
                      <div className="cp-user-values-input-wrap">
                        <input
                          id={`draft-${entry.key}`}
                          className="cp-user-values-input"
                          type={secret ? 'password' : 'text'}
                          value={sectionDraftValues[entry.key] ?? ''}
                          placeholder={entry.placeholder}
                          onChange={(event) => setDraftValue(entry.key, event.target.value)}
                          autoComplete="off"
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          </div>
        )}

        {activeSection?.kind === 'directories' && (
          <div className="cp-active-panel">
            <div className="cp-env-group-card cp-env-group-card-single">
              <div className="cp-panel-subsection-header">
                <div>
                  <h3 className="cp-env-group-title">Desktop Directory Access</h3>
                  <p className="cp-panel-subsection-note">
                    Choose which folders Margot can access on this machine. Each folder includes its subdirectories and can be set to read only or read and write.
                  </p>
                </div>
                <div className="cp-panel-actions">
                  <button type="button" className="cp-clear-drafts-btn" onClick={addAllowedDirectory}>
                    Add directory
                  </button>
                  <button type="button" className="cp-clear-drafts-btn" onClick={clearActiveSectionDrafts}>
                    Clear section
                  </button>
                </div>
              </div>

              <div className="cp-directory-summary-row">
                <span className="cp-directory-summary-chip">
                  {directoryDraftEntries.length} director{directoryDraftEntries.length === 1 ? 'y' : 'ies'} allowed
                </span>
                <span className="cp-directory-summary-copy">
                  {readWriteDirectoryCount} with read/write access. Saved locally on this device, similar to Claude Desktop folder grants.
                </span>
              </div>

              {directoryDraftEntries.length === 0 ? (
                <div className="cp-directory-empty-state">
                  <div className="cp-directory-empty-title">No folders added yet</div>
                  <div className="cp-directory-empty-copy">Click Add directory to choose folders Margot can browse, read, or edit.</div>
                </div>
              ) : (
                <div className="cp-directory-list">
                  {directoryDraftEntries.map((entry) => (
                    <div key={entry.path} className="cp-directory-row">
                      <div className="cp-directory-meta">
                        <div className="cp-directory-label">{directoryLabel(entry.path)}</div>
                        <div className="cp-directory-path">{entry.path}</div>
                      </div>
                      <div className="cp-directory-controls">
                        <label className="cp-directory-access-wrap">
                          <span className="cp-directory-access-label">Access</span>
                          <select
                            className="cp-directory-access-select"
                            value={entry.access}
                            onChange={(event) => setAllowedDirectoryAccess(entry.path, event.target.value as DirectoryAccessMode)}
                            aria-label={`Set access for ${entry.path}`}
                          >
                            <option value="read">Read only</option>
                            <option value="read-write">Read &amp; write</option>
                          </select>
                        </label>
                        <button
                          type="button"
                          className="cp-directory-remove-btn"
                          onClick={() => removeAllowedDirectory(entry.path)}
                          aria-label={`Remove ${entry.path}`}
                        >
                          Remove
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}

        {activeSection?.kind === 'models' && (
          <div className="cp-active-panel">
            <div className="cp-env-group-card cp-env-group-card-single">
              <div className="cp-panel-subsection-header">
                <div>
                  <h3 className="cp-env-group-title">OpenRouter Models</h3>
                  <p className="cp-panel-subsection-note">
                    All coordinator models routed through OpenRouter. Tier, latency, and cost reflect certification results.
                  </p>
                </div>
                {modelCatalog && (
                  <div className="cp-panel-actions">
                    <span className="cp-models-count">{modelCatalog.models.length} models</span>
                  </div>
                )}
              </div>

              {modelCatalogLoading && (
                <div className="cp-models-loading">Loading model catalog...</div>
              )}

              {modelCatalogError && (
                <div className="cp-models-error">{modelCatalogError}</div>
              )}

              {modelCatalog && (
                <div className="cp-models-list">
                  {modelCatalog.models.map((model) => (
                    <div key={model.id} className="cp-model-row">
                      <div className="cp-model-info">
                        <div className="cp-model-name-row">
                          <span className="cp-model-name">{model.display_name}</span>
                          {model.badges.map((badge) => (
                            <span
                              key={badge}
                              className={`cp-model-badge ${badge.toLowerCase()}`}
                            >
                              {badge.toLowerCase()}
                            </span>
                          ))}
                          {model.is_default && (
                            <span className="cp-model-badge default">default</span>
                          )}
                        </div>
                        {model.subtitle && (
                          <div className="cp-model-subtitle">{model.subtitle}</div>
                        )}
                        <div className="cp-model-meta">
                          <span className="cp-model-id">{model.id}</span>
                          <span className="cp-model-chip">{model.latency_class}</span>
                          <span className="cp-model-chip">{model.cost_class} cost</span>
                          <span className="cp-model-chip">{model.tier}</span>
                        </div>
                      </div>
                      {model.warnings.length > 0 && (
                        <div className="cp-model-warnings">
                          {model.warnings.map((w, i) => (
                            <span key={i} className="cp-model-warning">{w}</span>
                          ))}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}

        {activeSection?.kind === 'email' && (
          <div className="cp-active-panel">
            <div className="cp-email-grid">
              <article className="cp-email-card">
                <div className="cp-email-content">
                  <h3 className="cp-email-title">Work email</h3>
                  <p className="cp-email-copy">Use for client updates, scheduled reports, and team workflows.</p>
                  <div className="cp-email-actions">
                    <button
                      className="cp-connect-button"
                      type="button"
                      onClick={() => connectGmailSlot('work')}
                      disabled={isAnyEmailConnecting}
                    >
                      {emailConnectionState.work.isConnecting ? 'Connecting...' : 'Connect to Gmail'}
                    </button>
                    {emailConnectionState.work.isConnecting && (
                      <button
                        className="cp-connect-cancel-btn"
                        type="button"
                        onClick={() => cancelGmailSlotConnect('work')}
                      >
                        Cancel
                      </button>
                    )}
                  </div>
                  {emailConnectionState.work.successMessage && (
                    <p className="cp-email-status cp-email-status-success">{emailConnectionState.work.successMessage}</p>
                  )}
                  {emailConnectionState.work.errorMessage && (
                    <p className="cp-email-status cp-email-status-error">{emailConnectionState.work.errorMessage}</p>
                  )}
                </div>
              </article>

              <article className="cp-email-card">
                <div className="cp-email-content">
                  <h3 className="cp-email-title">Personal email</h3>
                  <p className="cp-email-copy">Use for personal alerts, reminders, and lower-priority digests.</p>
                  <div className="cp-email-actions">
                    <button
                      className="cp-connect-button"
                      type="button"
                      onClick={() => connectGmailSlot('personal')}
                      disabled={isAnyEmailConnecting}
                    >
                      {emailConnectionState.personal.isConnecting ? 'Connecting...' : 'Connect to Gmail'}
                    </button>
                    {emailConnectionState.personal.isConnecting && (
                      <button
                        className="cp-connect-cancel-btn"
                        type="button"
                        onClick={() => cancelGmailSlotConnect('personal')}
                      >
                        Cancel
                      </button>
                    )}
                  </div>
                  {emailConnectionState.personal.successMessage && (
                    <p className="cp-email-status cp-email-status-success">
                      {emailConnectionState.personal.successMessage}
                    </p>
                  )}
                  {emailConnectionState.personal.errorMessage && (
                    <p className="cp-email-status cp-email-status-error">{emailConnectionState.personal.errorMessage}</p>
                  )}
                </div>
              </article>
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
