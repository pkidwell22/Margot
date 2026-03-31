import { useState, useRef, useEffect } from 'react';

function MenuIcon({ children }: { children: React.ReactNode }) {
  return <span className="conversation-menu-item-icon">{children}</span>;
}

export interface ConversationMenuProps {
  isPinned: boolean;
  onPin: () => void;
  onEdit: () => void;
  onExport?: () => void;
  canMoveUp?: boolean;
  canMoveDown?: boolean;
  onMoveUp?: () => void;
  onMoveDown?: () => void;
  onDelete: () => void;
}

export function ConversationMenu({
  isPinned,
  onPin,
  onEdit,
  onExport,
  canMoveUp = false,
  canMoveDown = false,
  onMoveUp,
  onMoveDown,
  onDelete,
}: ConversationMenuProps) {
  const [isOpen, setIsOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);

  // Close menu when clicking outside
  useEffect(() => {
    if (!isOpen) return;

    const handleClickOutside = (event: MouseEvent) => {
      if (
        menuRef.current &&
        !menuRef.current.contains(event.target as Node) &&
        triggerRef.current &&
        !triggerRef.current.contains(event.target as Node)
      ) {
        setIsOpen(false);
      }
    };

    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, [isOpen]);

  // Close menu on Escape key
  useEffect(() => {
    if (!isOpen) return;

    const handleEscape = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setIsOpen(false);
        triggerRef.current?.focus();
      }
    };

    document.addEventListener('keydown', handleEscape);
    return () => document.removeEventListener('keydown', handleEscape);
  }, [isOpen]);

  const handleTriggerClick = (e: React.MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setIsOpen(!isOpen);
  };

  const handleTriggerKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      e.stopPropagation();
      setIsOpen(!isOpen);
    }
  };

  const handleAction = (action: () => void) => (e: React.MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();
    action();
    setIsOpen(false);
  };

  return (
    <div className={`conversation-menu ${isOpen ? 'conversation-menu-open' : ''}`}>
      <button
        ref={triggerRef}
        className={`conversation-menu-trigger ${isOpen ? 'active' : ''}`}
        onMouseDown={(e) => {
          e.preventDefault();
          e.stopPropagation();
        }}
        onPointerDown={(e) => {
          e.preventDefault();
          e.stopPropagation();
        }}
        onClick={handleTriggerClick}
        onKeyDown={handleTriggerKeyDown}
        aria-label="Conversation actions"
        aria-haspopup="true"
        aria-expanded={isOpen}
      >
        <svg
          width="16"
          height="16"
          viewBox="0 0 16 16"
          fill="none"
          xmlns="http://www.w3.org/2000/svg"
          aria-hidden="true"
        >
          <circle cx="8" cy="3" r="1.5" fill="currentColor" />
          <circle cx="8" cy="8" r="1.5" fill="currentColor" />
          <circle cx="8" cy="13" r="1.5" fill="currentColor" />
        </svg>
      </button>

      {isOpen && (
        <div
          ref={menuRef}
          className="conversation-menu-dropdown"
          role="menu"
          aria-label="Conversation actions menu"
          onPointerDownCapture={(e) => {
            e.preventDefault();
            e.stopPropagation();
          }}
          onMouseDown={(e) => {
            e.preventDefault();
            e.stopPropagation();
          }}
          onClick={(e) => {
            e.preventDefault();
            e.stopPropagation();
          }}
        >
          <button
            className="conversation-menu-item"
            onPointerDown={(e) => {
              e.preventDefault();
              e.stopPropagation();
            }}
            onMouseDown={(e) => {
              e.preventDefault();
              e.stopPropagation();
            }}
            onClick={handleAction(onPin)}
            role="menuitem"
          >
            <MenuIcon>
              <svg width="14" height="14" viewBox="0 0 16 16" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
                <path
                  d="M9.5 2L13 5.5L10.5 8L11 12L7.5 8.5L4 12V11L7.5 7.5L4 4L8 4.5L9.5 2Z"
                  stroke="currentColor"
                  strokeWidth="1.5"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
            </MenuIcon>
            <span>{isPinned ? 'Unpin' : 'Pin'}</span>
          </button>

          <button
            className="conversation-menu-item"
            onPointerDown={(e) => {
              e.preventDefault();
              e.stopPropagation();
            }}
            onMouseDown={(e) => {
              e.preventDefault();
              e.stopPropagation();
            }}
            onClick={handleAction(onEdit)}
            role="menuitem"
          >
            <MenuIcon>
              <svg width="14" height="14" viewBox="0 0 16 16" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
                <path d="M3 11.75L3.5 9.5L9.75 3.25L12.75 6.25L6.5 12.5L4.25 13L3 11.75Z" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" />
                <path d="M8.75 4.25L11.75 7.25" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
              </svg>
            </MenuIcon>
            <span>Rename</span>
          </button>

          {onExport && (
            <button
              className="conversation-menu-item"
              onPointerDown={(e) => {
                e.preventDefault();
                e.stopPropagation();
              }}
              onMouseDown={(e) => {
                e.preventDefault();
                e.stopPropagation();
              }}
              onClick={handleAction(onExport)}
              role="menuitem"
            >
            <MenuIcon>
              <svg width="14" height="14" viewBox="0 0 16 16" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
                <path d="M8 2.75V10.5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
                <path d="M5.25 7.75L8 10.5L10.75 7.75" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
                <path d="M3 13.25H13" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
                </svg>
              </MenuIcon>
              <span>Export</span>
            </button>
          )}

          {isPinned && onMoveUp && (
            <button
              className="conversation-menu-item"
              onPointerDown={(e) => {
                e.preventDefault();
                e.stopPropagation();
              }}
              onMouseDown={(e) => {
                e.preventDefault();
                e.stopPropagation();
              }}
              onClick={handleAction(onMoveUp)}
              role="menuitem"
              disabled={!canMoveUp}
            >
              <MenuIcon>
                <svg width="14" height="14" viewBox="0 0 16 16" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
                  <path d="M8 13.25V5.5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
                  <path d="M10.75 8.25L8 5.5L5.25 8.25" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
              </MenuIcon>
              <span>Move Up</span>
            </button>
          )}

          {isPinned && onMoveDown && (
            <button
              className="conversation-menu-item"
              onPointerDown={(e) => {
                e.preventDefault();
                e.stopPropagation();
              }}
              onMouseDown={(e) => {
                e.preventDefault();
                e.stopPropagation();
              }}
              onClick={handleAction(onMoveDown)}
              role="menuitem"
              disabled={!canMoveDown}
            >
              <MenuIcon>
                <svg width="14" height="14" viewBox="0 0 16 16" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
                  <path d="M8 2.75V10.5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
                  <path d="M5.25 7.75L8 10.5L10.75 7.75" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
              </MenuIcon>
              <span>Move Down</span>
            </button>
          )}

          <div className="conversation-menu-divider" role="separator" />

          <button
            className="conversation-menu-item conversation-menu-item-danger"
            onPointerDown={(e) => {
              e.preventDefault();
              e.stopPropagation();
            }}
            onMouseDown={(e) => {
              e.preventDefault();
              e.stopPropagation();
            }}
            onClick={handleAction(onDelete)}
            role="menuitem"
          >
            <MenuIcon>
              <svg width="14" height="14" viewBox="0 0 16 16" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
                <path d="M5 5L11 11" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
                <path d="M11 5L5 11" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
              </svg>
            </MenuIcon>
            <span>Delete</span>
          </button>
        </div>
      )}
    </div>
  );
}
