import { useState, useRef, useEffect } from 'react';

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
    e.stopPropagation();
    action();
    setIsOpen(false);
  };

  return (
    <div className={`conversation-menu ${isOpen ? 'conversation-menu-open' : ''}`}>
      <button
        ref={triggerRef}
        className="conversation-menu-trigger"
        onClick={handleTriggerClick}
        onKeyDown={handleTriggerKeyDown}
        aria-label="Conversation actions"
        aria-haspopup="true"
        aria-expanded={isOpen}
      >
        <span className="conversation-menu-dots">&#x22ef;</span>
      </button>

      {isOpen && (
        <div
          ref={menuRef}
          className="conversation-menu-dropdown"
          role="menu"
          aria-label="Conversation actions menu"
        >
          <button
            className="conversation-menu-item"
            onClick={handleAction(onPin)}
            role="menuitem"
          >
            <span className="conversation-menu-item-icon">
              {isPinned ? '●' : '○'}
            </span>
            <span>{isPinned ? 'Unpin' : 'Pin'}</span>
          </button>

          <button
            className="conversation-menu-item"
            onClick={handleAction(onEdit)}
            role="menuitem"
          >
            <span className="conversation-menu-item-icon">✎</span>
            <span>Rename</span>
          </button>

          {onExport && (
            <button
              className="conversation-menu-item"
              onClick={handleAction(onExport)}
              role="menuitem"
            >
              <span className="conversation-menu-item-icon">↓</span>
              <span>Export</span>
            </button>
          )}

          {isPinned && onMoveUp && (
            <button
              className="conversation-menu-item"
              onClick={handleAction(onMoveUp)}
              role="menuitem"
              disabled={!canMoveUp}
            >
              <span className="conversation-menu-item-icon">↑</span>
              <span>Move Up</span>
            </button>
          )}

          {isPinned && onMoveDown && (
            <button
              className="conversation-menu-item"
              onClick={handleAction(onMoveDown)}
              role="menuitem"
              disabled={!canMoveDown}
            >
              <span className="conversation-menu-item-icon">↓</span>
              <span>Move Down</span>
            </button>
          )}

          <div className="conversation-menu-divider" role="separator" />

          <button
            className="conversation-menu-item conversation-menu-item-danger"
            onClick={handleAction(onDelete)}
            role="menuitem"
          >
            <span className="conversation-menu-item-icon">×</span>
            <span>Delete</span>
          </button>
        </div>
      )}
    </div>
  );
}
