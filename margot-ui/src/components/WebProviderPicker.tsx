/**
 * WebProviderPicker — compact dropdown for selecting the web search provider.
 *
 * Dummy for now (no backend wiring). Mirrors the ModelPicker pattern.
 */

import React, { useState, useRef, useEffect } from 'react';
import { createPortal } from 'react-dom';

export interface WebProvider {
  id: string;
  display_name: string;
  subtitle: string;
}

const WEB_PROVIDERS: WebProvider[] = [
  {
    id: 'firecrawl',
    display_name: 'Firecrawl',
    subtitle: 'Deep scraping and structured extraction',
  },
  {
    id: 'brave',
    display_name: 'Brave Search',
    subtitle: 'Privacy-focused web search API',
  },
];

const STORAGE_KEY = 'margot_selected_web_provider';

function loadProvider(): string {
  try {
    return localStorage.getItem(STORAGE_KEY) || 'firecrawl';
  } catch {
    return 'firecrawl';
  }
}

function saveProvider(id: string) {
  try {
    localStorage.setItem(STORAGE_KEY, id);
  } catch {
    // ignore
  }
}

interface WebProviderPickerProps {
  selectedProvider: string;
  onProviderChange: (id: string) => void;
}

export const WebProviderPicker: React.FC<WebProviderPickerProps> = ({
  selectedProvider,
  onProviderChange,
}) => {
  const [open, setOpen] = useState(false);
  const buttonRef = useRef<HTMLButtonElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);

  // Close on click outside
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

  const current = WEB_PROVIDERS.find((p) => p.id === selectedProvider) || WEB_PROVIDERS[0];
  const menuPosition = buttonRef.current?.getBoundingClientRect();

  return (
    <>
      <button
        ref={buttonRef}
        className="model-picker-button"
        onClick={() => setOpen(!open)}
        title="Select web search provider"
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
            minWidth: 240,
            maxWidth: 320,
            zIndex: 9999,
          }}
        >
          {WEB_PROVIDERS.map((provider) => (
            <button
              key={provider.id}
              className={`model-picker-item ${selectedProvider === provider.id ? 'model-picker-item--active' : ''}`}
              onClick={() => {
                saveProvider(provider.id);
                onProviderChange(provider.id);
                setOpen(false);
              }}
            >
              <div className="model-picker-item-name">
                {provider.display_name}
              </div>
              <div className="model-picker-item-subtitle">
                {provider.subtitle}
              </div>
            </button>
          ))}
        </div>,
        document.body,
      )}
    </>
  );
};

export { loadProvider, saveProvider };
