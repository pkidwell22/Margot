import { useEffect, useRef, useState } from 'react';
import { skillsApi, SkillSummary } from '../services/skillsApi';

interface HeaderToolsMenuProps {
  onContacts: () => void;
  onSkills: () => void;
  onTeachMargotStart: (skillName: string) => void;
}

export function HeaderToolsMenu({
  onContacts,
  onSkills,
  onTeachMargotStart,
}: HeaderToolsMenuProps) {
  const [isMenuOpen, setIsMenuOpen] = useState(false);
  const [isTeachOpen, setIsTeachOpen] = useState(false);
  const [teachSkills, setTeachSkills] = useState<SkillSummary[]>([]);
  const [teachLoading, setTeachLoading] = useState(false);
  const [teachError, setTeachError] = useState<string | null>(null);
  const menuRef = useRef<HTMLDivElement>(null);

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

  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setIsMenuOpen(false);
        setIsTeachOpen(false);
      }
    };

    document.addEventListener('keydown', handleKeyDown);
    return () => document.removeEventListener('keydown', handleKeyDown);
  }, []);

  useEffect(() => {
    if (!isTeachOpen || teachSkills.length > 0 || teachLoading) {
      return;
    }

    setTeachLoading(true);
    setTeachError(null);
    skillsApi
      .listSkills('browser')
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

  const handleTeachClick = () => {
    setIsTeachOpen((prev) => !prev);
    setIsMenuOpen(true);
  };

  const handleTeachStart = (skillName: string) => {
    onTeachMargotStart(skillName);
    setIsTeachOpen(false);
    setIsMenuOpen(false);
  };

  return (
    <div className="header-tools-menu-container" ref={menuRef}>
      <button
        className={`header-menu-button ${isMenuOpen ? 'active' : ''}`}
        onClick={() => setIsMenuOpen((prev) => !prev)}
        title="Tools"
        aria-label="Tools"
      >
        <svg width="16" height="16" viewBox="0 0 16 16" fill="none" xmlns="http://www.w3.org/2000/svg">
          <circle cx="8" cy="3" r="1.5" fill="currentColor" />
          <circle cx="8" cy="8" r="1.5" fill="currentColor" />
          <circle cx="8" cy="13" r="1.5" fill="currentColor" />
        </svg>
      </button>

      {isMenuOpen && (
        <div className="header-menu-dropdown header-tools-menu">
          <button
            className="header-menu-item"
            onClick={() => {
              setIsMenuOpen(false);
              onContacts();
            }}
          >
            <svg width="14" height="14" viewBox="0 0 16 16" fill="none" xmlns="http://www.w3.org/2000/svg">
              <circle cx="8" cy="5" r="3" stroke="currentColor" strokeWidth="1.5" />
              <path d="M2 14c0-2.5 2.5-4.5 6-4.5s6 2 6 4.5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
            </svg>
            <span>Contacts</span>
          </button>

          <button
            className="header-menu-item"
            onClick={() => {
              setIsMenuOpen(false);
              onSkills();
            }}
          >
            <svg width="14" height="14" viewBox="0 0 16 16" fill="none" xmlns="http://www.w3.org/2000/svg">
              <rect x="2" y="2" width="5" height="5" rx="1" stroke="currentColor" strokeWidth="1.5" />
              <rect x="9" y="2" width="5" height="5" rx="1" stroke="currentColor" strokeWidth="1.5" />
              <rect x="2" y="9" width="5" height="5" rx="1" stroke="currentColor" strokeWidth="1.5" />
              <rect x="9" y="9" width="5" height="5" rx="1" stroke="currentColor" strokeWidth="1.5" />
            </svg>
            <span>Skills</span>
          </button>

          <button className="header-menu-item" onClick={handleTeachClick}>
            <svg width="14" height="14" viewBox="0 0 16 16" fill="none" xmlns="http://www.w3.org/2000/svg">
              <path d="M2 3h12v8H2z" stroke="currentColor" strokeWidth="1.5" />
              <path d="M4 12h8" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
            </svg>
            <span>Teach Margot</span>
          </button>

          {isTeachOpen && (
            <div className="chat-library-teach-menu">
              {teachLoading && <div className="chat-library-teach-item">Loading…</div>}
              {!teachLoading && teachError && <div className="chat-library-teach-item">Error: {teachError}</div>}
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
        </div>
      )}
    </div>
  );
}
