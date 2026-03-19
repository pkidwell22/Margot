/**
 * ThinkingLevelPicker — compact dropdown for selecting reasoning/thinking level.
 *
 * Model-aware: only renders when the selected model supports reasoning levels.
 * For boolean-only models, the brain toggle remains the sole reasoning control.
 */

import React, { useState, useRef, useEffect } from 'react';
import { createPortal } from 'react-dom';

export type ThinkingLevel = 'default' | 'none' | 'minimal' | 'low' | 'medium' | 'high' | 'xhigh';

interface ThinkingLevelOption {
  id: ThinkingLevel;
  display_name: string;
  subtitle: string;
}

const THINKING_LEVELS: ThinkingLevelOption[] = [
  {
    id: 'none',
    display_name: 'Off',
    subtitle: 'Reasoning disabled entirely',
  },
  {
    id: 'default',
    display_name: 'Default',
    subtitle: 'Uses the model\'s default reasoning depth',
  },
  {
    id: 'minimal',
    display_name: 'Minimal',
    subtitle: 'Lightest reasoning — ~10% of token budget',
  },
  {
    id: 'low',
    display_name: 'Low',
    subtitle: 'Light reasoning — ~20% of token budget',
  },
  {
    id: 'medium',
    display_name: 'Medium',
    subtitle: 'Balanced reasoning and speed',
  },
  {
    id: 'high',
    display_name: 'High',
    subtitle: 'Deeper reasoning for complex tasks',
  },
  {
    id: 'xhigh',
    display_name: 'Extra High',
    subtitle: 'Maximum reasoning depth — slowest',
  },
];

const STORAGE_KEY = 'margot_selected_thinking_level';

export function loadThinkingLevel(): ThinkingLevel {
  try {
    const stored = localStorage.getItem(STORAGE_KEY);
    if (stored && THINKING_LEVELS.some((l) => l.id === stored)) {
      return stored as ThinkingLevel;
    }
    return 'default';
  } catch {
    return 'default';
  }
}

export function saveThinkingLevel(level: ThinkingLevel) {
  try {
    localStorage.setItem(STORAGE_KEY, level);
  } catch {
    // ignore
  }
}

interface ThinkingLevelPickerProps {
  selectedLevel: ThinkingLevel;
  onLevelChange: (level: ThinkingLevel) => void;
  levelsSupported: boolean;
}

export const ThinkingLevelPicker: React.FC<ThinkingLevelPickerProps> = ({
  selectedLevel,
  onLevelChange,
  levelsSupported,
}) => {
  const [open, setOpen] = useState(false);
  const buttonRef = useRef<HTMLButtonElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);

  // Close on click outside (hook must run unconditionally)
  useEffect(() => {
    if (!open) return;
    const handleClickOutside = (e: MouseEvent) => {
      const target = e.target as Node;
      if (!menuRef.current?.contains(target) && !buttonRef.current?.contains(target)) {
        setOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, [open]);

  // Hide picker entirely when model doesn't support reasoning levels
  if (!levelsSupported) {
    return null;
  }

  const current = THINKING_LEVELS.find((l) => l.id === selectedLevel) || THINKING_LEVELS[0];
  const menuPosition = buttonRef.current?.getBoundingClientRect();

  return (
    <>
      <button
        ref={buttonRef}
        className="model-picker-button"
        onClick={() => setOpen(!open)}
        title="Select thinking level"
      >
        <span className="model-picker-label">{current.display_name}</span>
      </button>

      {open && menuPosition && createPortal(
        <div
          ref={menuRef}
          className="model-picker-menu"
          style={{
            position: 'fixed',
            left: menuPosition.left,
            bottom: window.innerHeight - menuPosition.top + 6,
            minWidth: 220,
            maxWidth: 300,
            zIndex: 9999,
          }}
        >
          {THINKING_LEVELS.map((level) => (
            <button
              key={level.id}
              className={`model-picker-item ${selectedLevel === level.id ? 'model-picker-item--active' : ''}`}
              onClick={() => {
                saveThinkingLevel(level.id);
                onLevelChange(level.id);
                setOpen(false);
              }}
            >
              <div className="model-picker-item-name">
                {level.display_name}
              </div>
              <div className="model-picker-item-subtitle">
                {level.subtitle}
              </div>
            </button>
          ))}
        </div>,
        document.body,
      )}
    </>
  );
};
