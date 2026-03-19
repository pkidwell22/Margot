/**
 * ModelPicker — compact dropdown for selecting the coordinator model (Phase 3).
 *
 * Uses the shared session cache in modelCatalogApi.ts.
 * Renders as a button that opens a portal-based dropdown.
 */

import React, { useState, useRef, useEffect, useCallback } from 'react';
import { createPortal } from 'react-dom';
import {
  fetchCoordinatorModels,
  CatalogResponse,
  CoordinatorModelOption,
  getCachedCatalog,
  getCachedExperimentalCatalog,
} from '../services/modelCatalogApi';
import { saveSelectedModel, loadShowExperimental, saveShowExperimental } from '../services/modelSettings';
import { logger } from '../utils/logger';

interface ModelPickerProps {
  selectedModel: string | null;
  onModelChange: (modelId: string | null) => void;
}

export const ModelPicker: React.FC<ModelPickerProps> = ({ selectedModel, onModelChange }) => {
  const [open, setOpen] = useState(false);
  const [catalog, setCatalog] = useState<CatalogResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [showExperimental, setShowExperimental] = useState(() => loadShowExperimental());
  const buttonRef = useRef<HTMLButtonElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);

  const fetchCatalog = useCallback(async (experimental: boolean) => {
    const cached = experimental ? getCachedExperimentalCatalog() : getCachedCatalog();
    if (cached) {
      setCatalog(cached);
      return;
    }

    setLoading(true);
    try {
      const data = await fetchCoordinatorModels(experimental);
      setCatalog(data);
    } catch (error) {
      logger.error('[ModelPicker] Failed to fetch catalog:', error);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (open) {
      // If an experimental model is selected but toggle is off, fetch with experimental
      // so the active selection is always visible in the list
      const cached = getCachedCatalog();
      const selectedMissingFromCatalog = selectedModel != null
        && cached != null
        && !cached.models.some((m) => m.id === selectedModel);
      const needExperimental = showExperimental || selectedMissingFromCatalog;
      fetchCatalog(needExperimental);
    }
  }, [open, showExperimental, selectedModel, fetchCatalog]);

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

  const handleSelect = (model: CoordinatorModelOption | null) => {
    const newId = model?.id ?? null;
    saveSelectedModel(newId);
    onModelChange(newId);
    setOpen(false);
  };

  const handleToggleExperimental = () => {
    const next = !showExperimental;
    setShowExperimental(next);
    saveShowExperimental(next);
  };

  // Determine display label — check both caches so we always show the real name
  const cachedExp = getCachedExperimentalCatalog();
  const cachedStd = getCachedCatalog();
  const currentModel = catalog?.models.find((m) => m.id === selectedModel)
    ?? cachedExp?.models.find((m) => m.id === selectedModel)
    ?? cachedStd?.models.find((m) => m.id === selectedModel);
  const defaultLabel = catalog?.models.find((m) => m.is_default)?.display_name ?? 'Default Model';
  const displayLabel = selectedModel === null ? defaultLabel : (currentModel?.display_name ?? selectedModel.split('/').pop() ?? 'Unknown');

  const menuPosition = buttonRef.current?.getBoundingClientRect();

  return (
    <>
      <button
        ref={buttonRef}
        className="model-picker-button"
        onClick={() => setOpen(!open)}
        title="Select coordinator model"
      >
        <span className="model-picker-label">{displayLabel}</span>
      </button>

      {open && menuPosition && createPortal(
        <div
          ref={menuRef}
          className="model-picker-menu"
          style={{
            position: 'fixed',
            left: menuPosition.left,
            bottom: window.innerHeight - menuPosition.top + 6,
            minWidth: 280,
            maxWidth: 360,
            zIndex: 9999,
          }}
        >
          {loading && <div className="model-picker-loading">Loading models...</div>}

          {catalog && (
            <>
              {/* Default option */}
              <button
                className={`model-picker-item ${selectedModel === null ? 'model-picker-item--active' : ''}`}
                onClick={() => handleSelect(null)}
              >
                <div className="model-picker-item-name">
                  Default
                  <span className="model-picker-badge model-picker-badge--certified">Auto</span>
                </div>
                <div className="model-picker-item-subtitle">Uses backend default coordinator</div>
              </button>

              <div className="model-picker-divider" />

              {catalog.models.map((model) => (
                <button
                  key={model.id}
                  className={`model-picker-item ${selectedModel === model.id ? 'model-picker-item--active' : ''}`}
                  onClick={() => {
                    if (model.selection_policy.requires_confirmation) {
                      if (!window.confirm(`${model.display_name} is experimental and may behave unpredictably. Continue?`)) {
                        return;
                      }
                    }
                    handleSelect(model);
                  }}
                >
                  <div className="model-picker-item-name">
                    {model.display_name}
                    {model.badges.map((badge) => (
                      <span
                        key={badge}
                        className={`model-picker-badge model-picker-badge--${badge.toLowerCase()}`}
                      >
                        {badge}
                      </span>
                    ))}
                  </div>
                  <div className="model-picker-item-subtitle">
                    {model.subtitle}
                    {model.latency_class && (
                      <span className="model-picker-meta"> · {model.latency_class} · {model.cost_class} cost</span>
                    )}
                  </div>
                  {model.warnings.length > 0 && (
                    <div className="model-picker-warning">{model.warnings[0]}</div>
                  )}
                </button>
              ))}

              <div className="model-picker-divider" />

              <label className="model-picker-toggle">
                <input
                  type="checkbox"
                  checked={showExperimental}
                  onChange={handleToggleExperimental}
                />
                <span>Show experimental models</span>
              </label>
            </>
          )}
        </div>,
        document.body,
      )}
    </>
  );
};
