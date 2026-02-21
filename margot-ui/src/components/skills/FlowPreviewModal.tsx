/**
 * Flow Preview Modal (TEACH-005 + TEACH-006)
 *
 * Displayed after stopping a recording. Shows the captured steps, anchors,
 * and auto-inferred checkpoints. Lets the user edit them before saving.
 */

import { useState, useEffect, useCallback } from 'react';
import { RecordingStep, RecordingStopResponse, recordingApi } from '../../services/recordingApi';

interface Checkpoint {
  after_step: number;
  name: string;
  reason: string;
  enabled: boolean;
}

interface FlowPreviewModalProps {
  isOpen: boolean;
  stopResult: RecordingStopResponse | null;
  onSaved: (flowName: string, version: number) => void;
  onDiscard: () => void;
}

export function FlowPreviewModal({ isOpen, stopResult, onSaved, onDiscard }: FlowPreviewModalProps) {
  const [steps, setSteps] = useState<RecordingStep[]>([]);
  const [anchors, setAnchors] = useState<string[]>([]);
  const [checkpoints, setCheckpoints] = useState<Checkpoint[]>([]);
  const [scope, setScope] = useState<string>('page');
  const [flowName, setFlowName] = useState('');
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Populate from stop result when modal opens
  useEffect(() => {
    if (isOpen && stopResult) {
      setSteps(stopResult.steps || []);
      setAnchors(stopResult.anchors || []);
      setFlowName(stopResult.flow_name || 'recorded_flow');
      setScope('page');
      setError(null);

      // Auto-checkpoints come pre-enabled
      const autoCps = (stopResult.auto_checkpoints || []).map(cp => ({
        ...cp,
        enabled: true,
      }));
      setCheckpoints(autoCps);
    }
  }, [isOpen, stopResult]);

  // Keyboard shortcuts
  useEffect(() => {
    if (!isOpen) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        onDiscard();
      }
    };
    document.addEventListener('keydown', handleKeyDown);
    return () => document.removeEventListener('keydown', handleKeyDown);
  }, [isOpen, onDiscard]);

  const handleStepChange = useCallback((index: number, field: string, value: string) => {
    setSteps(prev => {
      const updated = [...prev];
      updated[index] = { ...updated[index], [field]: value };
      return updated;
    });
  }, []);

  const handleRemoveStep = useCallback((index: number) => {
    setSteps(prev => prev.filter((_, i) => i !== index));
    // Adjust checkpoint step indices
    setCheckpoints(prev => prev
      .filter(cp => cp.after_step !== index)
      .map(cp => ({
        ...cp,
        after_step: cp.after_step > index ? cp.after_step - 1 : cp.after_step,
      }))
    );
  }, []);

  const handleAnchorChange = useCallback((index: number, value: string) => {
    setAnchors(prev => {
      const updated = [...prev];
      updated[index] = value;
      return updated;
    });
  }, []);

  const handleRemoveAnchor = useCallback((index: number) => {
    setAnchors(prev => prev.filter((_, i) => i !== index));
  }, []);

  const handleAddAnchor = useCallback(() => {
    setAnchors(prev => [...prev, '']);
  }, []);

  const handleToggleCheckpoint = useCallback((index: number) => {
    setCheckpoints(prev => {
      const updated = [...prev];
      updated[index] = { ...updated[index], enabled: !updated[index].enabled };
      return updated;
    });
  }, []);

  const handleSave = useCallback(async () => {
    if (steps.length === 0) {
      setError('At least one step is required.');
      return;
    }

    setIsSaving(true);
    setError(null);

    // Build checkpoint list from enabled checkpoints
    const enabledCheckpoints = checkpoints
      .filter(cp => cp.enabled)
      .map(({ after_step, name }) => ({
        after_step,
        name,
        expect: {},
        retry_budget: 2,
      }));

    try {
      const result = await recordingApi.save({
        sessionId: stopResult?.session_id,
        steps,
        anchors: anchors.filter(a => a.trim() !== ''),
        flowName: flowName || undefined,
        skillName: stopResult?.skill_name || undefined,
        scope,
        checkpoints: enabledCheckpoints.length > 0 ? enabledCheckpoints : undefined,
      });

      if (result.success) {
        onSaved(result.flow_name || flowName, result.version || 1);
      } else {
        setError(result.error || result.message || 'Save failed');
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Save failed');
    } finally {
      setIsSaving(false);
    }
  }, [steps, anchors, checkpoints, flowName, scope, stopResult, onSaved]);

  if (!isOpen || !stopResult) return null;

  const placeholders = stopResult.placeholders_detected || [];
  const metadata = stopResult.metadata || {};
  const enabledCpCount = checkpoints.filter(c => c.enabled).length;

  // Build a set of step indices that have checkpoints for visual markers
  const checkpointStepIndices = new Set(
    checkpoints.filter(c => c.enabled).map(c => c.after_step)
  );

  return (
    <>
      <div className="modal-backdrop" onClick={onDiscard} />
      <div className="modal flow-preview-modal">
        <div className="modal-header">
          <h2 className="modal-title">Review Recording</h2>
          <button
            className="modal-close"
            onClick={onDiscard}
            aria-label="Close"
            disabled={isSaving}
          >
            &times;
          </button>
        </div>

        <div className="modal-body flow-preview-body">
          {/* Summary bar */}
          <div className="flow-preview-summary">
            <span>{steps.length} step{steps.length !== 1 ? 's' : ''}</span>
            <span>{stopResult.raw_event_count || 0} raw events</span>
            {metadata.duration_seconds != null && (
              <span>{Math.round(metadata.duration_seconds)}s duration</span>
            )}
            {placeholders.length > 0 && (
              <span className="flow-preview-placeholders">
                {placeholders.length} placeholder{placeholders.length !== 1 ? 's' : ''}
              </span>
            )}
            {checkpoints.length > 0 && (
              <span>
                {enabledCpCount}/{checkpoints.length} checkpoint{checkpoints.length !== 1 ? 's' : ''}
              </span>
            )}
          </div>

          {/* Flow name */}
          <div className="flow-preview-field">
            <label className="flow-preview-label">Flow Name</label>
            <input
              type="text"
              className="modal-input"
              value={flowName}
              onChange={e => setFlowName(e.target.value)}
              disabled={isSaving}
            />
          </div>

          {/* Scope */}
          <div className="flow-preview-field">
            <label className="flow-preview-label">Scope</label>
            <select
              className="modal-input flow-preview-select"
              value={scope}
              onChange={e => setScope(e.target.value)}
              disabled={isSaving}
            >
              <option value="page">Page (always eligible)</option>
              <option value="modal">Modal (requires modal_open)</option>
            </select>
          </div>

          {/* Anchors */}
          <div className="flow-preview-field">
            <label className="flow-preview-label">
              Anchors
              <button
                type="button"
                className="flow-preview-add-btn"
                onClick={handleAddAnchor}
                disabled={isSaving}
              >
                +
              </button>
            </label>
            {anchors.length === 0 ? (
              <div className="flow-preview-empty">No anchors detected</div>
            ) : (
              <div className="flow-preview-anchors">
                {anchors.map((anchor, i) => (
                  <div key={i} className="flow-preview-anchor-row">
                    <input
                      type="text"
                      className="modal-input"
                      value={anchor}
                      onChange={e => handleAnchorChange(i, e.target.value)}
                      placeholder="Anchor text..."
                      disabled={isSaving}
                    />
                    <button
                      type="button"
                      className="flow-preview-remove-btn"
                      onClick={() => handleRemoveAnchor(i)}
                      disabled={isSaving}
                    >
                      &times;
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Steps with checkpoint markers */}
          <div className="flow-preview-field">
            <label className="flow-preview-label">Steps</label>
            <div className="flow-preview-steps">
              {steps.map((step, i) => (
                <div key={i} className={`flow-preview-step ${checkpointStepIndices.has(i) ? 'flow-preview-step-checkpoint' : ''}`}>
                  <div className="flow-preview-step-header">
                    <span className="flow-preview-step-num">{i + 1}</span>
                    <span className="flow-preview-step-action">{step.action}</span>
                    {checkpointStepIndices.has(i) && (
                      <span className="flow-preview-checkpoint-badge" title="Checkpoint after this step">CP</span>
                    )}
                    <button
                      type="button"
                      className="flow-preview-remove-btn"
                      onClick={() => handleRemoveStep(i)}
                      disabled={isSaving}
                    >
                      &times;
                    </button>
                  </div>
                  {step.selector && (
                    <div className="flow-preview-step-detail">
                      <span className="flow-preview-step-key">selector</span>
                      <input
                        type="text"
                        className="flow-preview-step-input"
                        value={typeof step.selector === 'string' ? step.selector : JSON.stringify(step.selector)}
                        onChange={e => handleStepChange(i, 'selector', e.target.value)}
                        disabled={isSaving}
                      />
                    </div>
                  )}
                  {step.value !== undefined && (
                    <div className="flow-preview-step-detail">
                      <span className="flow-preview-step-key">value</span>
                      <input
                        type="text"
                        className="flow-preview-step-input"
                        value={step.value}
                        onChange={e => handleStepChange(i, 'value', e.target.value)}
                        disabled={isSaving}
                      />
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>

          {/* Checkpoints toggle list */}
          {checkpoints.length > 0 && (
            <div className="flow-preview-field">
              <label className="flow-preview-label">Auto-Detected Checkpoints</label>
              <div className="flow-preview-checkpoints">
                {checkpoints.map((cp, i) => (
                  <label key={i} className="flow-preview-checkpoint-row">
                    <input
                      type="checkbox"
                      checked={cp.enabled}
                      onChange={() => handleToggleCheckpoint(i)}
                      disabled={isSaving}
                    />
                    <span className="flow-preview-checkpoint-name">{cp.name}</span>
                    <span className="flow-preview-checkpoint-meta">
                      after step {cp.after_step + 1} &middot; {cp.reason.replace('_', ' ')}
                    </span>
                  </label>
                ))}
              </div>
            </div>
          )}

          {error && (
            <div className="flow-preview-error">{error}</div>
          )}
        </div>

        <div className="modal-footer">
          <button
            className="modal-button modal-button-secondary"
            onClick={onDiscard}
            disabled={isSaving}
          >
            Discard
          </button>
          <button
            className="modal-button modal-button-primary"
            onClick={handleSave}
            disabled={isSaving || steps.length === 0}
          >
            {isSaving ? 'Saving...' : 'Save Flow'}
          </button>
        </div>
      </div>
    </>
  );
}
