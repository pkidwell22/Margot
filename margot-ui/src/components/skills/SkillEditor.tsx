/**
 * Skill Editor Component
 *
 * Text editor for editing SKILL.md content.
 */

import { useState, useEffect, useCallback } from 'react';
import {
  Save,
  X,
  RotateCcw,
  AlertCircle,
  CheckCircle,
  Loader2
} from 'lucide-react';
import { skillsApi } from '../../services/skillsApi';

interface SkillEditorProps {
  skillName: string;
  onClose: () => void;
}

export function SkillEditor({ skillName, onClose }: SkillEditorProps) {
  const [content, setContent] = useState<string>('');
  const [originalContent, setOriginalContent] = useState<string>('');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const loadContent = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await skillsApi.getSkillRaw(skillName);
      setContent(data.content);
      setOriginalContent(data.content);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load skill');
    } finally {
      setLoading(false);
    }
  }, [skillName]);

  useEffect(() => {
    loadContent();
  }, [loadContent]);

  // Keyboard shortcuts
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key === 's') {
        e.preventDefault();
        if (hasChanges && !saving) {
          handleSave();
        }
      }
      if (e.key === 'Escape') {
        e.preventDefault();
        onClose();
      }
    };

    document.addEventListener('keydown', handleKeyDown);
    return () => document.removeEventListener('keydown', handleKeyDown);
  }, [content, originalContent, saving]);

  const handleSave = async () => {
    setSaving(true);
    setError(null);
    setSuccess(null);

    try {
      await skillsApi.updateSkill(skillName, content);
      setOriginalContent(content);
      setSuccess('Skill saved successfully');
      setTimeout(() => setSuccess(null), 3000);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to save skill');
    } finally {
      setSaving(false);
    }
  };

  const handleReset = () => {
    setContent(originalContent);
    setError(null);
    setSuccess(null);
  };

  const hasChanges = content !== originalContent;

  return (
    <div className="skill-editor">
      {/* Header */}
      <div className="skill-editor-header">
        <div className="skill-editor-title-row">
          <h2 className="skill-editor-title">
            Edit: <span className="skill-editor-name">{skillName}</span>
          </h2>
          {hasChanges && (
            <span className="skill-editor-unsaved">unsaved changes</span>
          )}
        </div>
        <div className="skill-editor-actions">
          <button
            className="skills-button"
            onClick={handleReset}
            disabled={!hasChanges || saving}
            title="Reset changes"
          >
            <RotateCcw size={16} />
            <span>Reset</span>
          </button>
          <button
            className="skills-button skills-button-primary"
            onClick={handleSave}
            disabled={!hasChanges || saving}
            title="Save (Cmd/Ctrl+S)"
          >
            {saving ? (
              <Loader2 size={16} className="animate-spin" />
            ) : (
              <Save size={16} />
            )}
            <span>Save</span>
          </button>
          <button
            className="skills-button skills-button-icon"
            onClick={onClose}
            title="Close (Escape)"
          >
            <X size={18} />
          </button>
        </div>
      </div>

      {/* Alerts */}
      {error && (
        <div className="skills-alert skills-alert-error">
          <AlertCircle size={16} />
          <span>{error}</span>
          <button onClick={() => setError(null)} className="skills-alert-close">
            &times;
          </button>
        </div>
      )}
      {success && (
        <div className="skills-alert skills-alert-success">
          <CheckCircle size={16} />
          <span>{success}</span>
        </div>
      )}

      {/* Editor */}
      <div className="skill-editor-content">
        {loading ? (
          <div className="skills-loading">
            <Loader2 size={24} className="animate-spin" />
            <span>Loading skill...</span>
          </div>
        ) : (
          <textarea
            className="skill-editor-textarea"
            value={content}
            onChange={(e) => setContent(e.target.value)}
            spellCheck={false}
            placeholder="Enter skill content..."
          />
        )}
      </div>

      {/* Footer hints */}
      <div className="skill-editor-footer">
        <span>
          SKILL.md format: YAML frontmatter (name, description) followed by markdown instructions.
          The frontmatter name must match "{skillName}".
        </span>
        <span className="skill-editor-shortcuts">
          Cmd/Ctrl+S to save | Escape to close
        </span>
      </div>
    </div>
  );
}
