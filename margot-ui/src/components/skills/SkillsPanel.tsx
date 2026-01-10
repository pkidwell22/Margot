/**
 * Skills Management Panel
 *
 * Displays available skills and provides management actions.
 */

import { useState, useEffect, useCallback } from 'react';
import {
  Pencil,
  Trash2,
  RefreshCw,
  Plus,
  Code,
  FileText,
  AlertCircle,
  Loader2
} from 'lucide-react';
import { skillsApi, SkillSummary } from '../../services/skillsApi';
import { SkillEditor } from './SkillEditor';
import { SkillCreateModal } from './SkillCreateModal';

interface SkillsPanelProps {
  onSkillsChange?: () => void;
}

export function SkillsPanel({ onSkillsChange }: SkillsPanelProps) {
  const [skills, setSkills] = useState<SkillSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [editingSkill, setEditingSkill] = useState<string | null>(null);
  const [createModalOpen, setCreateModalOpen] = useState(false);
  const [refreshing, setRefreshing] = useState(false);

  const loadSkills = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await skillsApi.listSkills();
      setSkills(data);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load skills');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadSkills();
  }, [loadSkills]);

  const handleRefresh = async () => {
    setRefreshing(true);
    try {
      await skillsApi.refreshSkills();
      await loadSkills();
      onSkillsChange?.();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to refresh skills');
    } finally {
      setRefreshing(false);
    }
  };

  const handleDelete = async (skillName: string) => {
    if (!window.confirm(`Delete skill "${skillName}"? This cannot be undone.`)) {
      return;
    }

    try {
      await skillsApi.deleteSkill(skillName);
      await loadSkills();
      onSkillsChange?.();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to delete skill');
    }
  };

  const handleEditorClose = async () => {
    setEditingSkill(null);
    await loadSkills();
    onSkillsChange?.();
  };

  const handleCreateComplete = async () => {
    setCreateModalOpen(false);
    await loadSkills();
    onSkillsChange?.();
  };

  if (editingSkill) {
    return (
      <SkillEditor
        skillName={editingSkill}
        onClose={handleEditorClose}
      />
    );
  }

  return (
    <div className="skills-panel">
      {/* Header */}
      <div className="skills-panel-header">
        <div>
          <h2 className="skills-panel-title">Agent Skills</h2>
          <p className="skills-panel-description">
            Skills are modular instruction packages that extend the coordinator's capabilities.
            Edit skills to make surgical changes to agent behavior without code modifications.
          </p>
        </div>
        <div className="skills-panel-actions">
          <button
            className="skills-button skills-button-icon"
            onClick={() => setCreateModalOpen(true)}
            title="Create new skill"
          >
            <Plus size={18} />
          </button>
          <button
            className="skills-button skills-button-icon"
            onClick={handleRefresh}
            disabled={refreshing}
            title="Refresh skills"
          >
            <RefreshCw size={18} className={refreshing ? 'animate-spin' : ''} />
          </button>
        </div>
      </div>

      {/* Error Alert */}
      {error && (
        <div className="skills-alert skills-alert-error">
          <AlertCircle size={16} />
          <span>{error}</span>
          <button onClick={() => setError(null)} className="skills-alert-close">
            &times;
          </button>
        </div>
      )}

      {/* Content */}
      {loading ? (
        <div className="skills-loading">
          <Loader2 size={24} className="animate-spin" />
          <span>Loading skills...</span>
        </div>
      ) : skills.length === 0 ? (
        <div className="skills-empty">
          <FileText size={32} className="opacity-50" />
          <p>No skills found. Create a new skill to get started.</p>
        </div>
      ) : (
        <div className="skills-list">
          {skills.map((skill) => (
            <div key={skill.name} className="skill-item">
              <div className="skill-item-content">
                <div className="skill-item-header">
                  <span className="skill-item-name">{skill.name}</span>
                  {skill.has_scripts && (
                    <span className="skill-item-badge" title="Has scripts">
                      <Code size={12} />
                    </span>
                  )}
                  {skill.has_references && (
                    <span className="skill-item-badge" title="Has references">
                      <FileText size={12} />
                    </span>
                  )}
                </div>
                <p className="skill-item-description">{skill.description}</p>
              </div>
              <div className="skill-item-actions">
                <button
                  className="skills-button skills-button-icon"
                  onClick={() => setEditingSkill(skill.name)}
                  title="Edit skill"
                >
                  <Pencil size={16} />
                </button>
                <button
                  className="skills-button skills-button-icon skills-button-danger"
                  onClick={() => handleDelete(skill.name)}
                  title="Delete skill"
                >
                  <Trash2 size={16} />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Create Modal */}
      <SkillCreateModal
        isOpen={createModalOpen}
        onClose={() => setCreateModalOpen(false)}
        onComplete={handleCreateComplete}
      />
    </div>
  );
}
