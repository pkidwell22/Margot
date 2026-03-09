/**
 * Skills Management Panel
 *
 * Displays available skills and provides management actions.
 */

import { useState, useEffect, useCallback } from 'react';
import {
  Pencil,
  Send,
  Trash2,
  RefreshCw,
  Plus,
  Code,
  FileText,
  AlertCircle,
  Loader2,
  Search,
} from 'lucide-react';
import { skillsApi, SkillSummary, type DebugPartitionResponse, type PartitionedSkillDebug } from '../../services/skillsApi';
import { SkillEditor } from './SkillEditor';
import { SkillCreateModal } from './SkillCreateModal';

function getArchetypeLabel(archetype?: SkillSummary['archetype']) {
  switch (archetype) {
    case 'browser':
      return 'Browser';
    case 'marketing':
      return 'Marketing';
    case 'email_labels':
      return 'Email Labels';
    case 'regular':
      return 'Regular';
    default:
      return 'General';
  }
}

function getInjectionBadges(skill: SkillSummary) {
  const badges: string[] = [];
  if (skill.force_inject) badges.push('Force');
  if (skill.force_inject_phrases?.length) badges.push('Phrase');
  if (skill.slash_commands?.length) badges.push('Slash');
  if (skill.available_only) badges.push('Available');
  if (!skill.force_inject && !skill.available_only) badges.push('Auto');
  return badges;
}

interface SkillsPanelProps {
  onSkillsChange?: () => void;
  onUseInChat?: (skill: SkillSummary) => void;
}

export function SkillsPanel({ onSkillsChange, onUseInChat }: SkillsPanelProps) {
  const [skills, setSkills] = useState<SkillSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [editingSkill, setEditingSkill] = useState<string | null>(null);
  const [createModalOpen, setCreateModalOpen] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [archetypeFilter, setArchetypeFilter] = useState<'all' | 'regular' | 'browser' | 'marketing' | 'email_labels'>('all');
  const [injectionFilter, setInjectionFilter] = useState<'all' | 'auto' | 'force' | 'phrase' | 'slash' | 'available'>('all');
  const [debugTask, setDebugTask] = useState('');
  const [debugUrl, setDebugUrl] = useState('');
  const [debugAgentType, setDebugAgentType] = useState<'coordinator' | 'browser' | 'desktop' | 'research'>('coordinator');
  const [debugLoading, setDebugLoading] = useState(false);
  const [debugResult, setDebugResult] = useState<DebugPartitionResponse | null>(null);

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

  const handleRunDebug = async () => {
    if (!debugTask.trim()) {
      setError('Add a sample task to inspect skill injection.');
      return;
    }

    setDebugLoading(true);
    setError(null);
    try {
      const result = await skillsApi.debugPartition(debugTask.trim(), debugAgentType, debugUrl.trim() || undefined);
      setDebugResult(result);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to debug skill injection');
    } finally {
      setDebugLoading(false);
    }
  };

  const prefillDebugForSkill = useCallback(async (skill: SkillSummary) => {
    const sampleTask = skill.slash_commands?.[0]
      ? `/${skill.slash_commands[0]} help me with ${skill.name}`
      : skill.force_inject_phrases?.[0]
        ? skill.force_inject_phrases[0]
        : skill.triggers?.[0]
          ? skill.triggers[0]
          : `Use ${skill.name} for this task`;

    const inferredAgentType = (() => {
      const primaryAgent = skill.agent_types?.[0];
      if (primaryAgent === 'browser' || primaryAgent === 'desktop' || primaryAgent === 'research') {
        return primaryAgent;
      }
      return 'coordinator';
    })();

    setDebugTask(sampleTask);
    setDebugUrl(skill.domains?.[0] ? `https://${skill.domains[0]}` : '');
    setDebugAgentType(inferredAgentType);
    setDebugResult(null);
    setEditingSkill(null);

    setDebugLoading(true);
    setError(null);
    try {
      const result = await skillsApi.debugPartition(
        sampleTask,
        inferredAgentType,
        skill.domains?.[0] ? `https://${skill.domains[0]}` : undefined,
      );
      setDebugResult(result);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to debug skill injection');
    } finally {
      setDebugLoading(false);
    }
  }, []);

  const filteredSkills = skills.filter((skill) => {
    const matchesArchetype = archetypeFilter === 'all' || skill.archetype === archetypeFilter;
    const matchesInjection = (() => {
      switch (injectionFilter) {
        case 'auto':
          return !skill.force_inject && !skill.available_only;
        case 'force':
          return Boolean(skill.force_inject);
        case 'phrase':
          return Boolean(skill.force_inject_phrases?.length);
        case 'slash':
          return Boolean(skill.slash_commands?.length);
        case 'available':
          return Boolean(skill.available_only);
        default:
          return true;
      }
    })();

    return matchesArchetype && matchesInjection;
  });

  if (editingSkill) {
      return (
        <SkillEditor
          skillName={editingSkill}
          onClose={handleEditorClose}
          onUseInChat={onUseInChat}
          onDebugSkill={prefillDebugForSkill}
        />
      );
  }

  const renderDebugTier = (title: string, skillsForTier: PartitionedSkillDebug[], tone: 'inject' | 'available' | 'ignored') => (
    <div className={`skills-debug-tier skills-debug-tier-${tone}`}>
      <div className="skills-debug-tier-header">
        <span className="skills-debug-tier-title">{title}</span>
        <span className="skills-debug-tier-count">{skillsForTier.length}</span>
      </div>
      {skillsForTier.length === 0 ? (
        <p className="skills-debug-empty">No skills in this tier for the current sample.</p>
      ) : (
        <div className="skills-debug-skill-list">
          {skillsForTier.map((skill) => (
            <div key={`${tone}-${skill.name}`} className="skills-debug-skill-card">
              <div className="skills-debug-skill-row">
                <span className="skills-debug-skill-name">{skill.name}</span>
                <span className="skills-debug-skill-score">{skill.score}</span>
              </div>
              <div className="skill-item-chip-list">
                {skill.reasons.map((reason) => (
                  <span key={`${skill.name}-${reason.kind}-${reason.detail}`} className="skill-item-chip">
                    {reason.kind}
                  </span>
                ))}
              </div>
              <div className="skills-debug-reason-list">
                {skill.reasons.map((reason) => (
                  <div key={`${skill.name}-${reason.detail}`} className="skills-debug-reason-row">
                    <span className="skills-debug-reason-weight">+{reason.weight}</span>
                    <span className="skills-debug-reason-detail">{reason.detail}</span>
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );

  return (
      <div className="skills-panel">
      <div className="skills-panel-header">
        <div className="skills-panel-copy">
          <p className="skills-panel-eyebrow">Skill Library</p>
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
        <>
          <div className="skills-filter-bar">
            <div className="skills-filter-group">
              <span className="skills-filter-label">Archetype</span>
              {[
                ['all', 'All'],
                ['regular', 'Regular'],
                ['browser', 'Browser'],
                ['marketing', 'Marketing'],
                ['email_labels', 'Email Labels'],
              ].map(([value, label]) => (
                <button
                  key={value}
                  type="button"
                  className={`skills-filter-chip ${archetypeFilter === value ? 'skills-filter-chip-active' : ''}`}
                  onClick={() => setArchetypeFilter(value as typeof archetypeFilter)}
                >
                  {label}
                </button>
              ))}
            </div>
            <div className="skills-filter-group">
              <span className="skills-filter-label">Injection</span>
              {[
                ['all', 'All'],
                ['auto', 'Auto'],
                ['force', 'Force'],
                ['phrase', 'Phrase'],
                ['slash', 'Slash'],
                ['available', 'Available'],
              ].map(([value, label]) => (
                <button
                  key={value}
                  type="button"
                  className={`skills-filter-chip ${injectionFilter === value ? 'skills-filter-chip-active' : ''}`}
                  onClick={() => setInjectionFilter(value as typeof injectionFilter)}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>

          <section className="skills-debug-panel">
            <div className="skills-debug-panel-header">
              <div>
                <p className="skills-panel-eyebrow">Injection Debugger</p>
                <p className="skills-panel-description skills-debug-panel-description">
                  Paste a sample user request to see which skills inject, which stay available, and the exact reasons why.
                </p>
              </div>
              <button className="skills-button" type="button" onClick={handleRunDebug} disabled={debugLoading}>
                {debugLoading ? <Loader2 size={15} className="animate-spin" /> : <Search size={15} />}
                <span>Analyze</span>
              </button>
            </div>

            <div className="skills-debug-input-grid">
              <div className="skills-form-group">
                <label className="skills-label">Sample Task</label>
                <textarea
                  className="skills-textarea skills-textarea-compact"
                  rows={3}
                  value={debugTask}
                  onChange={(e) => setDebugTask(e.target.value)}
                  placeholder="Example: /marketing-audit review lightexports.com"
                />
              </div>
              <div className="skills-debug-side-fields">
                <div className="skills-form-group">
                  <label className="skills-label">Agent Type</label>
                  <select
                    className="skills-input"
                    value={debugAgentType}
                    onChange={(e) => setDebugAgentType(e.target.value as typeof debugAgentType)}
                  >
                    <option value="coordinator">Coordinator</option>
                    <option value="browser">Browser</option>
                    <option value="desktop">Desktop</option>
                    <option value="research">Research</option>
                  </select>
                </div>
                <div className="skills-form-group">
                  <label className="skills-label">Optional URL</label>
                  <input
                    className="skills-input"
                    value={debugUrl}
                    onChange={(e) => setDebugUrl(e.target.value)}
                    placeholder="https://linkedin.com/jobs"
                  />
                </div>
              </div>
            </div>

            {debugResult ? (
              <div className="skills-debug-results">
                <div className="skills-debug-summary-row">
                  <span className="skill-item-chip">High {debugResult.high_threshold}</span>
                  <span className="skill-item-chip">Low {debugResult.low_threshold}</span>
                  <span className="skill-item-chip">Budget {debugResult.inject_tokens_used}/{debugResult.inject_budget}</span>
                  <span className="skill-item-chip">Candidates {debugResult.total_candidates}</span>
                </div>
                <div className="skills-debug-tier-grid">
                  {renderDebugTier('Inject', debugResult.inject_skills, 'inject')}
                  {renderDebugTier('Available', debugResult.available_skills, 'available')}
                  {renderDebugTier('Ignored', debugResult.ignored_skills, 'ignored')}
                </div>
              </div>
            ) : null}
          </section>

          {filteredSkills.length === 0 ? (
            <div className="skills-empty skills-empty-filtered">
              <FileText size={28} className="opacity-50" />
              <p>No skills match the current filters.</p>
            </div>
          ) : (
        <div className="skills-list">
          {filteredSkills.map((skill) => (
            <div key={skill.name} className="skill-item">
              <div className="skill-item-content">
                <div className="skill-item-header">
                  <span className="skill-item-name">{skill.name}</span>
                  <span className="skill-item-archetype">{getArchetypeLabel(skill.archetype)}</span>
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
                <div className="skill-item-meta-row">
                  <div className="skill-item-chip-list">
                    {getInjectionBadges(skill).map((badge) => (
                      <span key={`${skill.name}-${badge}`} className="skill-item-chip">
                        {badge}
                      </span>
                    ))}
                    {skill.agent_types?.slice(0, 2).map((agentType) => (
                      <span key={`${skill.name}-${agentType}`} className="skill-item-chip skill-item-chip-muted">
                        {agentType}
                      </span>
                    ))}
                  </div>
                  <div className="skill-item-stat-row">
                    {skill.triggers?.length ? <span>{skill.triggers.length} triggers</span> : null}
                    {skill.domains?.length ? <span>{skill.domains.length} domains</span> : null}
                    {skill.slash_commands?.length ? <span>{skill.slash_commands.length} slash</span> : null}
                  </div>
                </div>
              </div>
              <div className="skill-item-actions">
                {onUseInChat ? (
                  <button
                    className="skills-button"
                    onClick={() => onUseInChat(skill)}
                    title="Queue skill for next chat message"
                  >
                    <Send size={15} />
                    <span>Use In Chat</span>
                  </button>
                ) : null}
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
        </>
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
