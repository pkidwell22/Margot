import {
  forwardRef,
  useEffect,
  useImperativeHandle,
  useRef,
  useState,
} from 'react';
import { skillsApi, SkillSummary } from '../services/skillsApi';

export interface ChatLibraryHeaderProps {
  query: string;
  onSearch: (query: string) => void;
  isSearching: boolean;
  pinnedOnly: boolean;
  onPinnedToggle: () => void;
  isSelectMode: boolean;
  onSelectModeToggle: () => void;
  onScheduledTasks: () => void;
  onContacts: () => void;
  onSkills: () => void;
  onTeachMargotStart: (skillName: string) => void;
  adsEnabled: boolean;
  onAdsToggle: () => void;
}

export interface ChatLibraryHeaderHandle {
  openSearch: () => void;
  focusSearch: () => void;
  closeSearch: () => boolean;
}

export const ChatLibraryHeader = forwardRef<ChatLibraryHeaderHandle, ChatLibraryHeaderProps>(function ChatLibraryHeader({
  query,
  onSearch,
  isSearching,
  pinnedOnly,
  onPinnedToggle,
  isSelectMode,
  onSelectModeToggle,
  onScheduledTasks,
  onContacts,
  onSkills,
  onTeachMargotStart,
  adsEnabled,
  onAdsToggle
}: ChatLibraryHeaderProps, ref) {
  const [isMenuOpen, setIsMenuOpen] = useState(false);
  const [isSearchOpen, setIsSearchOpen] = useState(false);
  const [isTeachOpen, setIsTeachOpen] = useState(false);
  const [teachSkills, setTeachSkills] = useState<SkillSummary[]>([]);
  const [teachLoading, setTeachLoading] = useState(false);
  const [teachError, setTeachError] = useState<string | null>(null);
  const menuRef = useRef<HTMLDivElement>(null);
  const searchInputRef = useRef<HTMLInputElement>(null);
  const searchBubbleRef = useRef<HTMLDivElement>(null);

  // Focus input when search opens
  useEffect(() => {
    if (isSearchOpen && searchInputRef.current) {
      searchInputRef.current.focus();
    }
  }, [isSearchOpen]);

  // Close menu when clicking outside
  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(event.target as Node)) {
        setIsMenuOpen(false);
        setIsTeachOpen(false);
      }
    };

    if (isMenuOpen) {
      document.addEventListener('mousedown', handleClickOutside);
      return () => document.removeEventListener('mousedown', handleClickOutside);
    }
  }, [isMenuOpen]);

  // Close search bubble when clicking outside
  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (
        searchBubbleRef.current &&
        !searchBubbleRef.current.contains(event.target as Node)
      ) {
        if (!query) {
          setIsSearchOpen(false);
        }
      }
    };

    if (isSearchOpen) {
      document.addEventListener('mousedown', handleClickOutside);
      return () => document.removeEventListener('mousedown', handleClickOutside);
    }
  }, [isSearchOpen, query]);

  // Close on Escape key
  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        if (isSearchOpen) {
          onSearch('');
          setIsSearchOpen(false);
        }
        if (isMenuOpen) {
          setIsMenuOpen(false);
        }
        if (isTeachOpen) {
          setIsTeachOpen(false);
        }
      }
    };

    document.addEventListener('keydown', handleKeyDown);
    return () => document.removeEventListener('keydown', handleKeyDown);
  }, [isSearchOpen, isMenuOpen, isTeachOpen, onSearch]);

  const handleClear = () => {
    onSearch('');
    searchInputRef.current?.focus();
  };

  const handleSearchClick = () => {
    setIsMenuOpen(false);
    setIsSearchOpen(true);
  };

  useImperativeHandle(
    ref,
    () => ({
      openSearch: () => {
        setIsMenuOpen(false);
        setIsSearchOpen(true);
        window.setTimeout(() => {
          searchInputRef.current?.focus();
        }, 0);
      },
      focusSearch: () => {
        setIsSearchOpen(true);
        window.setTimeout(() => {
          searchInputRef.current?.focus();
        }, 0);
      },
      closeSearch: () => {
        const wasOpen = isSearchOpen;
        onSearch('');
        setIsSearchOpen(false);
        setIsMenuOpen(false);
        setIsTeachOpen(false);
        return wasOpen;
      },
    }),
    [isSearchOpen, onSearch]
  );

  const handleTeachClick = () => {
    setIsTeachOpen((prev) => !prev);
    setIsMenuOpen(true);
  };

  useEffect(() => {
    if (!isTeachOpen || teachSkills.length > 0 || teachLoading) {
      return;
    }
    setTeachLoading(true);
    setTeachError(null);
    skillsApi.listSkills('browser')
      .then((skills) => {
        setTeachSkills(skills);
      })
      .catch((err: Error) => {
        setTeachError(err.message || 'Failed to load skills');
      })
      .finally(() => {
        setTeachLoading(false);
      });
  }, [isTeachOpen, teachSkills.length, teachLoading]);

  useEffect(() => {
    if (!isMenuOpen && isTeachOpen) {
      setIsTeachOpen(false);
    }
  }, [isMenuOpen, isTeachOpen]);

  const handleTeachStart = (skillName: string) => {
    onTeachMargotStart(skillName);
    setIsTeachOpen(false);
    setIsMenuOpen(false);
  };

  const handlePinnedClick = () => {
    onPinnedToggle();
    setIsMenuOpen(false);
  };

  const handleSelectModeClick = () => {
    onSelectModeToggle();
    setIsMenuOpen(false);
  };

  return (
    <div className="chat-library-header">
      <span className="chat-library-title">Chat Library</span>

      <div className="chat-library-header-actions">
      <div className="chat-library-menu-container" ref={menuRef}>
        <button
          className={`chat-library-menu-toggle ${isMenuOpen ? 'active' : ''}`}
          onClick={() => setIsMenuOpen(!isMenuOpen)}
          title="Options"
          aria-label="Options"
        >
          <svg
            width="16"
            height="16"
            viewBox="0 0 16 16"
            fill="none"
            xmlns="http://www.w3.org/2000/svg"
          >
            <circle cx="8" cy="3" r="1.5" fill="currentColor" />
            <circle cx="8" cy="8" r="1.5" fill="currentColor" />
            <circle cx="8" cy="13" r="1.5" fill="currentColor" />
          </svg>
        </button>

        {isMenuOpen && (
          <div className="chat-library-menu">
            <button
              className="chat-library-menu-item"
              onClick={handleSearchClick}
            >
              <svg
                width="14"
                height="14"
                viewBox="0 0 16 16"
                fill="none"
                xmlns="http://www.w3.org/2000/svg"
              >
                <path
                  d="M7 12C9.76142 12 12 9.76142 12 7C12 4.23858 9.76142 2 7 2C4.23858 2 2 4.23858 2 7C2 9.76142 4.23858 12 7 12Z"
                  stroke="currentColor"
                  strokeWidth="1.5"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
                <path
                  d="M14 14L10.5 10.5"
                  stroke="currentColor"
                  strokeWidth="1.5"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
              <span>Search</span>
            </button>

            <button
              className={`chat-library-menu-item ${pinnedOnly ? 'active' : ''}`}
              onClick={handlePinnedClick}
            >
              <svg
                width="14"
                height="14"
                viewBox="0 0 16 16"
                fill="none"
                xmlns="http://www.w3.org/2000/svg"
              >
                <path
                  d="M9.5 2L13 5.5L10.5 8L11 12L7.5 8.5L4 12V11L7.5 7.5L4 4L8 4.5L9.5 2Z"
                  stroke="currentColor"
                  strokeWidth="1.5"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
              <span>Pinned Only</span>
              {pinnedOnly && (
                <svg
                  className="chat-library-menu-check"
                  width="14"
                  height="14"
                  viewBox="0 0 16 16"
                  fill="none"
                  xmlns="http://www.w3.org/2000/svg"
                >
                  <path
                    d="M13 4L6 11L3 8"
                    stroke="currentColor"
                    strokeWidth="2"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                </svg>
              )}
            </button>

            <button
              className={`chat-library-menu-item ${isSelectMode ? 'active' : ''}`}
              onClick={handleSelectModeClick}
            >
              <svg
                width="14"
                height="14"
                viewBox="0 0 16 16"
                fill="none"
                xmlns="http://www.w3.org/2000/svg"
              >
                <rect
                  x="2"
                  y="2"
                  width="12"
                  height="12"
                  rx="2"
                  stroke="currentColor"
                  strokeWidth="1.5"
                />
                <path
                  d="M5 8L7 10L11 6"
                  stroke="currentColor"
                  strokeWidth="1.5"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
              <span>Select Mode</span>
              {isSelectMode && (
                <svg
                  className="chat-library-menu-check"
                  width="14"
                  height="14"
                  viewBox="0 0 16 16"
                  fill="none"
                  xmlns="http://www.w3.org/2000/svg"
                >
                  <path
                    d="M13 4L6 11L3 8"
                    stroke="currentColor"
                    strokeWidth="2"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                </svg>
              )}
            </button>

            <button
              className="chat-library-menu-item"
              onClick={() => {
                setIsMenuOpen(false);
                onScheduledTasks();
              }}
            >
              <svg
                width="14"
                height="14"
                viewBox="0 0 16 16"
                fill="none"
                xmlns="http://www.w3.org/2000/svg"
              >
                <circle
                  cx="8"
                  cy="8"
                  r="6"
                  stroke="currentColor"
                  strokeWidth="1.5"
                />
                <path
                  d="M8 5v3l2 2"
                  stroke="currentColor"
                  strokeWidth="1.5"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
              <span>Tasks</span>
            </button>

            <button
              className="chat-library-menu-item"
              onClick={() => {
                setIsMenuOpen(false);
                onContacts();
              }}
            >
              <svg
                width="14"
                height="14"
                viewBox="0 0 16 16"
                fill="none"
                xmlns="http://www.w3.org/2000/svg"
              >
                <circle
                  cx="8"
                  cy="5"
                  r="3"
                  stroke="currentColor"
                  strokeWidth="1.5"
                />
                <path
                  d="M2 14c0-2.5 2.5-4.5 6-4.5s6 2 6 4.5"
                  stroke="currentColor"
                  strokeWidth="1.5"
                  strokeLinecap="round"
                />
              </svg>
              <span>Contacts</span>
            </button>

            <button
              className="chat-library-menu-item"
              onClick={() => {
                setIsMenuOpen(false);
                onSkills();
              }}
            >
              <svg
                width="14"
                height="14"
                viewBox="0 0 16 16"
                fill="none"
                xmlns="http://www.w3.org/2000/svg"
              >
                <rect x="2" y="2" width="5" height="5" rx="1" stroke="currentColor" strokeWidth="1.5" />
                <rect x="9" y="2" width="5" height="5" rx="1" stroke="currentColor" strokeWidth="1.5" />
                <rect x="2" y="9" width="5" height="5" rx="1" stroke="currentColor" strokeWidth="1.5" />
                <rect x="9" y="9" width="5" height="5" rx="1" stroke="currentColor" strokeWidth="1.5" />
              </svg>
              <span>Skills</span>
            </button>

            <button
              className="chat-library-menu-item"
              onClick={handleTeachClick}
            >
              <svg
                width="14"
                height="14"
                viewBox="0 0 16 16"
                fill="none"
                xmlns="http://www.w3.org/2000/svg"
              >
                <path
                  d="M2 3h12v8H2z"
                  stroke="currentColor"
                  strokeWidth="1.5"
                />
                <path
                  d="M4 12h8"
                  stroke="currentColor"
                  strokeWidth="1.5"
                  strokeLinecap="round"
                />
              </svg>
              <span>Teach Margot</span>
            </button>

            {isTeachOpen && (
              <div className="chat-library-teach-menu">
                {teachLoading && (
                  <div className="chat-library-teach-item">Loading…</div>
                )}
                {!teachLoading && teachError && (
                  <div className="chat-library-teach-item">Error: {teachError}</div>
                )}
                {!teachLoading && !teachError && teachSkills.length === 0 && (
                  <div className="chat-library-teach-item">No browser skills found</div>
                )}
                {!teachLoading && !teachError && teachSkills.map((skill) => (
                  <button
                    key={skill.name}
                    className="chat-library-teach-button"
                    onClick={() => handleTeachStart(skill.name)}
                  >
                    <span className="chat-library-teach-name">{skill.name}</span>
                    {skill.description && (
                      <span className="chat-library-teach-desc">{skill.description}</span>
                    )}
                  </button>
                ))}
              </div>
            )}

            <div className="chat-library-menu-divider" />

            <button
              className="chat-library-menu-item"
              onClick={() => {
                setIsMenuOpen(false);
                alert('Canvas Mode coming soon!');
              }}
            >
              <svg
                width="14"
                height="14"
                viewBox="0 0 16 16"
                fill="none"
                xmlns="http://www.w3.org/2000/svg"
              >
                <rect
                  x="2"
                  y="2"
                  width="12"
                  height="12"
                  rx="2"
                  stroke="currentColor"
                  strokeWidth="1.5"
                />
                <path
                  d="M2 6h12"
                  stroke="currentColor"
                  strokeWidth="1.5"
                />
                <path
                  d="M6 14V6"
                  stroke="currentColor"
                  strokeWidth="1.5"
                />
              </svg>
              <span>Canvas Mode</span>
            </button>

            <button
              className={`chat-library-menu-item ${adsEnabled ? 'active' : ''}`}
              onClick={() => {
                onAdsToggle();
                setIsMenuOpen(false);
              }}
            >
              <svg
                width="14"
                height="14"
                viewBox="0 0 16 16"
                fill="none"
                xmlns="http://www.w3.org/2000/svg"
              >
                <rect
                  x="1"
                  y="4"
                  width="14"
                  height="8"
                  rx="1"
                  stroke="currentColor"
                  strokeWidth="1.5"
                />
                <path
                  d="M4 7v2M6 6v4M8 7v2"
                  stroke="currentColor"
                  strokeWidth="1.5"
                  strokeLinecap="round"
                />
              </svg>
              <span>Ads</span>
              {adsEnabled && (
                <svg
                  className="chat-library-menu-check"
                  width="14"
                  height="14"
                  viewBox="0 0 16 16"
                  fill="none"
                  xmlns="http://www.w3.org/2000/svg"
                >
                  <path
                    d="M13 4L6 11L3 8"
                    stroke="currentColor"
                    strokeWidth="2"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                </svg>
              )}
            </button>
          </div>
        )}
      </div>
      </div>

      {/* Search Bubble - separate from menu */}
      {isSearchOpen && (
        <div className="chat-library-search-bubble" ref={searchBubbleRef}>
          <svg
            width="14"
            height="14"
            viewBox="0 0 16 16"
            fill="none"
            xmlns="http://www.w3.org/2000/svg"
            className="chat-library-search-icon"
          >
            <path
              d="M7 12C9.76142 12 12 9.76142 12 7C12 4.23858 9.76142 2 7 2C4.23858 2 2 4.23858 2 7C2 9.76142 4.23858 12 7 12Z"
              stroke="currentColor"
              strokeWidth="1.5"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
            <path
              d="M14 14L10.5 10.5"
              stroke="currentColor"
              strokeWidth="1.5"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>

          <input
            ref={searchInputRef}
            type="text"
            className="chat-library-search-input"
            value={query}
            onChange={(e) => onSearch(e.target.value)}
            placeholder="Search chats..."
          />

          {isSearching && (
            <div className="chat-library-search-loading">
              <svg
                className="chat-library-search-spinner"
                width="14"
                height="14"
                viewBox="0 0 16 16"
                fill="none"
                xmlns="http://www.w3.org/2000/svg"
              >
                <circle
                  cx="8"
                  cy="8"
                  r="6"
                  stroke="currentColor"
                  strokeWidth="2"
                  strokeLinecap="round"
                  strokeDasharray="10 20"
                />
              </svg>
            </div>
          )}

          {!isSearching && query && (
            <button
              className="chat-library-search-clear"
              onClick={handleClear}
              title="Clear search"
              aria-label="Clear search"
            >
              <svg
                width="12"
                height="12"
                viewBox="0 0 12 12"
                fill="none"
                xmlns="http://www.w3.org/2000/svg"
              >
                <path
                  d="M9 3L3 9M3 3L9 9"
                  stroke="currentColor"
                  strokeWidth="1.5"
                  strokeLinecap="round"
                />
              </svg>
            </button>
          )}
        </div>
      )}
    </div>
  );
});

ChatLibraryHeader.displayName = 'ChatLibraryHeader';
