/**
 * Skill Create Modal Component
 *
 * Modal dialog for creating new skills.
 */

import { useState, useEffect, useRef } from 'react';
import {
  X,
  Plus,
  AlertCircle,
  Loader2
} from 'lucide-react';
import { skillsApi } from '../../services/skillsApi';

interface SkillCreateModalProps {
  isOpen: boolean;
  onClose: () => void;
  onComplete: () => void;
}

export function SkillCreateModal({ isOpen, onClose, onComplete }: SkillCreateModalProps) {
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const nameInputRef = useRef<HTMLInputElement>(null);

  // Reset form when modal opens
  useEffect(() => {
    if (isOpen) {
      setName('');
      setDescription('');
      setError(null);
      setCreating(false);
      // Focus name input after modal opens
      setTimeout(() => nameInputRef.current?.focus(), 100);
    }
  }, [isOpen]);

  // Handle escape key
  useEffect(() => {
    if (!isOpen) return;

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        onClose();
      }
    };

    document.addEventListener('keydown', handleKeyDown);
    return () => document.removeEventListener('keydown', handleKeyDown);
  }, [isOpen, onClose]);

  const validateName = (value: string): string | null => {
    if (!value.trim()) {
      return 'Name is required';
    }
    if (!/^[a-z][a-z0-9-]*$/.test(value)) {
      return 'Name must be lowercase, start with a letter, and contain only letters, numbers, and hyphens';
    }
    return null;
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    const nameError = validateName(name);
    if (nameError) {
      setError(nameError);
      return;
    }

    if (!description.trim()) {
      setError('Description is required');
      return;
    }

    setCreating(true);

    try {
      await skillsApi.createSkill(name.trim(), description.trim());
      onComplete();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to create skill');
    } finally {
      setCreating(false);
    }
  };

  // Format name as user types (lowercase, replace spaces with hyphens)
  const handleNameChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const value = e.target.value
      .toLowerCase()
      .replace(/\s+/g, '-')
      .replace(/[^a-z0-9-]/g, '');
    setName(value);
  };

  if (!isOpen) return null;

  return (
    <div className="skills-modal-overlay" onClick={onClose}>
      <div className="skills-modal" onClick={(e) => e.stopPropagation()}>
        {/* Header */}
        <div className="skills-modal-header">
          <h3 className="skills-modal-title">Create New Skill</h3>
          <button
            className="skills-button skills-button-icon"
            onClick={onClose}
            title="Close"
          >
            <X size={18} />
          </button>
        </div>

        {/* Error */}
        {error && (
          <div className="skills-alert skills-alert-error">
            <AlertCircle size={16} />
            <span>{error}</span>
            <button onClick={() => setError(null)} className="skills-alert-close">
              &times;
            </button>
          </div>
        )}

        {/* Form */}
        <form onSubmit={handleSubmit} className="skills-modal-form">
          <div className="skills-form-group">
            <label htmlFor="skill-name" className="skills-label">
              Name
            </label>
            <input
              ref={nameInputRef}
              id="skill-name"
              type="text"
              className="skills-input"
              value={name}
              onChange={handleNameChange}
              placeholder="my-skill-name"
              disabled={creating}
            />
            <p className="skills-help-text">
              Lowercase letters, numbers, and hyphens only. Must start with a letter.
            </p>
          </div>

          <div className="skills-form-group">
            <label htmlFor="skill-description" className="skills-label">
              Description
            </label>
            <textarea
              id="skill-description"
              className="skills-textarea"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Brief description of what this skill does..."
              rows={3}
              disabled={creating}
            />
          </div>

          {/* Actions */}
          <div className="skills-modal-actions">
            <button
              type="button"
              className="skills-button"
              onClick={onClose}
              disabled={creating}
            >
              Cancel
            </button>
            <button
              type="submit"
              className="skills-button skills-button-primary"
              disabled={creating || !name.trim() || !description.trim()}
            >
              {creating ? (
                <>
                  <Loader2 size={16} className="animate-spin" />
                  <span>Creating...</span>
                </>
              ) : (
                <>
                  <Plus size={16} />
                  <span>Create Skill</span>
                </>
              )}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
