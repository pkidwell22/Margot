import { useCallback, useEffect, useMemo, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import {
  AlertCircle,
  CheckCircle,
  Search,
  Eye,
  FileCode2,
  LayoutTemplate,
  Loader2,
  RotateCcw,
  Save,
  Send,
  X,
} from 'lucide-react';
import { skillsApi, type SkillArchetype, type SkillDetail, type SkillSummary } from '../../services/skillsApi';
import {
  ARCHETYPE_ORDER,
  ARCHETYPE_PRESETS,
  buildFrontmatterPreview,
  buildSkillSourceFromForm,
  createInitialSkillFormState,
  createSkillFormFromDetail,
  type SkillFormState,
} from './skillForm';

interface SkillEditorProps {
  skillName: string;
  onClose: () => void;
  onUseInChat?: (skill: SkillSummary) => void;
  onDebugSkill?: (skill: SkillSummary) => void;
}

type EditorMode = 'read' | 'details' | 'source';

const ARCHETYPE_LABELS: Record<SkillArchetype, string> = {
  regular: 'Regular Skill',
  browser: 'Browser Skill',
  marketing: 'Marketing Skill',
  email_labels: 'Email Labels Skill',
};

interface MultiValueFieldProps {
  label: string;
  value: string;
  onChange: (value: string) => void;
  placeholder: string;
  helpText?: string;
  rows?: number;
}

function MultiValueField({ label, value, onChange, placeholder, helpText, rows = 3 }: MultiValueFieldProps) {
  return (
    <div className="skills-form-group">
      <label className="skills-label">{label}</label>
      <textarea
        className="skills-textarea skills-textarea-compact"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        rows={rows}
      />
      {helpText ? <p className="skills-help-text">{helpText}</p> : null}
    </div>
  );
}

function getArchetypeLabel(archetype?: SkillDetail['archetype']) {
  return archetype ? ARCHETYPE_LABELS[archetype] : 'General Skill';
}

function getInjectionMode(skill: SkillDetail) {
  if (skill.force_inject) return 'Always inject when matched';
  if (skill.available_only) return 'Available on demand only';
  return 'Auto inject when strongly matched';
}

function shouldApplyPresetField(currentValue: string, previousValue: string, nextValue: string) {
  const normalizedCurrent = currentValue.trim();
  if (!normalizedCurrent) return true;
  if (normalizedCurrent === previousValue.trim()) return true;
  return normalizedCurrent === nextValue.trim();
}

export function SkillEditor({ skillName, onClose, onUseInChat, onDebugSkill }: SkillEditorProps) {
  const [rawContent, setRawContent] = useState('');
  const [originalRawContent, setOriginalRawContent] = useState('');
  const [skill, setSkill] = useState<SkillDetail | null>(null);
  const [form, setForm] = useState<SkillFormState | null>(null);
  const [originalForm, setOriginalForm] = useState<SkillFormState | null>(null);
  const [mode, setMode] = useState<EditorMode>('read');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const loadContent = useCallback(async () => {
    setLoading(true);
    setError(null);

    try {
      const [rawData, detailData] = await Promise.all([
        skillsApi.getSkillRaw(skillName),
        skillsApi.getSkill(skillName, true),
      ]);

      const nextForm = createSkillFormFromDetail(detailData);

      setRawContent(rawData.content);
      setOriginalRawContent(rawData.content);
      setSkill(detailData);
      setForm(nextForm);
      setOriginalForm(nextForm);
      setMode('read');
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load skill');
    } finally {
      setLoading(false);
    }
  }, [skillName]);

  useEffect(() => {
    loadContent();
  }, [loadContent]);

  const generatedFrontmatter = useMemo(() => {
    if (!form) return '';
    return buildFrontmatterPreview(form);
  }, [form]);

  const hasChanges = useMemo(() => {
    if (mode === 'source') return rawContent !== originalRawContent;
    if (mode === 'details') return JSON.stringify(form) !== JSON.stringify(originalForm);
    return false;
  }, [form, mode, originalForm, originalRawContent, rawContent]);

  const handleSave = useCallback(async () => {
    if (!form && mode === 'details') return;

    setSaving(true);
    setError(null);
    setSuccess(null);

    try {
      const contentToSave = mode === 'source' ? rawContent : buildSkillSourceFromForm(form as SkillFormState);
      await skillsApi.updateSkill(skillName, contentToSave);
      await loadContent();
      setSuccess(mode === 'source' ? 'Skill source saved successfully' : 'Skill details saved successfully');
      setTimeout(() => setSuccess(null), 3000);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to save skill');
    } finally {
      setSaving(false);
    }
  }, [form, loadContent, mode, rawContent, skillName]);

  const handleReset = () => {
    setRawContent(originalRawContent);
    setForm(originalForm);
    setError(null);
    setSuccess(null);
    setMode('read');
  };

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key === 's') {
        e.preventDefault();
        if (hasChanges && !saving && mode !== 'read') {
          void handleSave();
        }
      }

      if (e.key === 'Escape') {
        e.preventDefault();
        if (mode !== 'read' && hasChanges) {
          handleReset();
          return;
        }
        onClose();
      }
    };

    document.addEventListener('keydown', handleKeyDown);
    return () => document.removeEventListener('keydown', handleKeyDown);
  }, [hasChanges, handleSave, mode, onClose, saving]);

  const overviewItems = skill
    ? [
        { label: 'Type', value: getArchetypeLabel(skill.archetype) },
        ...(skill.agent_types?.length ? [{ label: 'Agents', value: skill.agent_types.join(', ') }] : []),
        ...(skill.homepage ? [{ label: 'Homepage', value: skill.homepage }] : []),
        ...(skill.primary_env ? [{ label: 'Primary Environment', value: skill.primary_env }] : []),
        ...(skill.max_context_tokens ? [{ label: 'Max Context', value: `${skill.max_context_tokens} tokens` }] : []),
      ]
    : [];

  const activationGroups = skill
    ? [
        { label: 'Triggers', values: skill.triggers ?? [] },
        { label: 'Domains', values: skill.domains ?? [] },
        { label: 'URL Patterns', values: skill.url_patterns ?? [] },
        { label: 'Tags', values: skill.tags ?? [] },
      ].filter((group) => group.values.length > 0)
    : [];

  const injectionGroups = skill
    ? [
        { label: 'Mode', values: [getInjectionMode(skill)] },
        { label: 'Force Phrases', values: skill.force_inject_phrases ?? [] },
        { label: 'Slash Commands', values: skill.slash_commands?.map((value) => `/${value}`) ?? [] },
        { label: 'Allowed Tools', values: skill.allowed_tools ?? [] },
      ].filter((group) => group.values.length > 0)
    : [];

  const resourceItems = skill
    ? [
        {
          label: 'Scripts',
          value: Object.keys(skill.scripts ?? {}).length ? `${Object.keys(skill.scripts).length} attached` : 'None',
        },
        {
          label: 'References',
          value: Object.keys(skill.references ?? {}).length ? `${Object.keys(skill.references).length} attached` : 'None',
        },
        ...(skill.success_criteria ? [{ label: 'Success Criteria', value: skill.success_criteria }] : []),
        ...(skill.ui?.summary ? [{ label: 'UI Summary', value: skill.ui.summary }] : []),
      ]
    : [];

  const formPreset = form ? ARCHETYPE_PRESETS[form.archetype] : null;

  return (
    <div className="skill-editor">
      <div className="skill-editor-header">
        <div className="skill-editor-title-row">
          <div className="skill-editor-copy">
            <p className="skill-editor-eyebrow">Skill Library</p>
            <h2 className="skill-editor-title">
              <span className="skill-editor-name">{skillName}</span>
            </h2>
          </div>
          {hasChanges ? <span className="skill-editor-unsaved">unsaved changes</span> : null}
        </div>

        <div className="skill-editor-actions skill-editor-actions-stacked">
          <div className="skill-editor-mode-switch">
            <button
              className={`skills-button skill-editor-mode-button ${mode === 'read' ? 'skill-editor-mode-button-active' : ''}`}
              onClick={() => setMode('read')}
              disabled={loading || saving}
            >
              <Eye size={16} />
              <span>Read View</span>
            </button>
            <button
              className={`skills-button skill-editor-mode-button ${mode === 'details' ? 'skill-editor-mode-button-active' : ''}`}
              onClick={() => setMode('details')}
              disabled={loading || saving || !form}
            >
              <LayoutTemplate size={16} />
              <span>Edit Details</span>
            </button>
            <button
              className={`skills-button skill-editor-mode-button ${mode === 'source' ? 'skill-editor-mode-button-active' : ''}`}
              onClick={() => setMode('source')}
              disabled={loading || saving}
            >
              <FileCode2 size={16} />
              <span>Edit Source</span>
            </button>
          </div>

          <div className="skill-editor-utility-actions">
            {skill && onDebugSkill ? (
              <button
                className="skills-button"
                onClick={() => onDebugSkill(skill)}
                disabled={loading || saving}
                title="Open the injection debugger prefilled for this skill"
              >
                <Search size={16} />
                <span>Debug Skill</span>
              </button>
            ) : null}
            {skill && onUseInChat ? (
              <button
                className="skills-button"
                onClick={() => onUseInChat(skill)}
                disabled={loading || saving}
                title="Queue skill for the next chat message"
              >
                <Send size={16} />
                <span>Use In Chat</span>
              </button>
            ) : null}
            <button
              className="skills-button"
              onClick={handleReset}
              disabled={(!hasChanges && mode === 'read') || saving}
              title="Reset changes"
            >
              <RotateCcw size={16} />
              <span>Reset</span>
            </button>
            <button
              className="skills-button skills-button-primary"
              onClick={() => void handleSave()}
              disabled={!hasChanges || saving || mode === 'read'}
              title="Save (Cmd/Ctrl+S)"
            >
              {saving ? <Loader2 size={16} className="animate-spin" /> : <Save size={16} />}
              <span>Save</span>
            </button>
            <button className="skills-button skills-button-icon" onClick={onClose} title="Close (Escape)">
              <X size={18} />
            </button>
          </div>
        </div>
      </div>

      {error ? (
        <div className="skills-alert skills-alert-error">
          <AlertCircle size={16} />
          <span>{error}</span>
          <button onClick={() => setError(null)} className="skills-alert-close">
            &times;
          </button>
        </div>
      ) : null}

      {success ? (
        <div className="skills-alert skills-alert-success">
          <CheckCircle size={16} />
          <span>{success}</span>
        </div>
      ) : null}

      <div className="skill-editor-content">
        {loading ? (
          <div className="skills-loading">
            <Loader2 size={24} className="animate-spin" />
            <span>Loading skill...</span>
          </div>
        ) : mode === 'source' ? (
          <textarea
            className="skill-editor-textarea"
            value={rawContent}
            onChange={(e) => setRawContent(e.target.value)}
            spellCheck={false}
            placeholder="Enter skill source..."
          />
        ) : mode === 'details' && form && formPreset ? (
          <div className="skill-editor-form-layout">
            <div className="skill-editor-form-column">
              <section className="skill-create-section">
                <div className="skill-create-section-header">
                  <div>
                    <p className="skill-create-section-kicker">Mode</p>
                    <h4 className="skill-create-section-title">Structured editing</h4>
                  </div>
                  <span className="skill-create-runtime-pill">{formPreset.runtime}</span>
                </div>

                <div className="skill-create-card-grid">
                  {ARCHETYPE_ORDER.map((archetype) => {
                    const preset = ARCHETYPE_PRESETS[archetype];
                    const selected = form.archetype === archetype;

                    return (
                      <button
                        key={archetype}
                        type="button"
                        className={`skill-create-card ${preset.accentClassName} ${selected ? 'skill-create-card-selected' : ''}`}
                        onClick={() => {
                          const previousPresetState = createInitialSkillFormState(form.archetype);
                          const presetState = createInitialSkillFormState(archetype);
                          setForm({
                            ...form,
                            archetype,
                            triggers: shouldApplyPresetField(form.triggers, previousPresetState.triggers, presetState.triggers)
                              ? presetState.triggers
                              : form.triggers,
                            domains: shouldApplyPresetField(form.domains, previousPresetState.domains, presetState.domains)
                              ? presetState.domains
                              : form.domains,
                            url_patterns: shouldApplyPresetField(form.url_patterns, previousPresetState.url_patterns, presetState.url_patterns)
                              ? presetState.url_patterns
                              : form.url_patterns,
                            tags: shouldApplyPresetField(form.tags, previousPresetState.tags, presetState.tags)
                              ? presetState.tags
                              : form.tags,
                            allowed_tools: shouldApplyPresetField(form.allowed_tools, previousPresetState.allowed_tools, presetState.allowed_tools)
                              ? presetState.allowed_tools
                              : form.allowed_tools,
                            force_inject_phrases: shouldApplyPresetField(
                              form.force_inject_phrases,
                              previousPresetState.force_inject_phrases,
                              presetState.force_inject_phrases,
                            )
                              ? presetState.force_inject_phrases
                              : form.force_inject_phrases,
                            slash_commands: shouldApplyPresetField(
                              form.slash_commands,
                              previousPresetState.slash_commands,
                              presetState.slash_commands,
                            )
                              ? presetState.slash_commands
                              : form.slash_commands,
                            success_criteria: shouldApplyPresetField(
                              form.success_criteria,
                              previousPresetState.success_criteria,
                              presetState.success_criteria,
                            )
                              ? presetState.success_criteria
                              : form.success_criteria,
                            max_context_tokens:
                              form.max_context_tokens === previousPresetState.max_context_tokens || !form.max_context_tokens
                                ? presetState.max_context_tokens
                                : form.max_context_tokens,
                            injectionMode:
                              form.injectionMode === previousPresetState.injectionMode
                                ? presetState.injectionMode
                                : form.injectionMode,
                          });
                        }}
                      >
                        <div className="skill-create-card-header">
                          <span className="skill-create-card-label">{preset.shortLabel}</span>
                        </div>
                        <p className="skill-create-card-description">{preset.description}</p>
                      </button>
                    );
                  })}
                </div>
              </section>

              <section className="skill-create-section">
                <div className="skill-create-section-header">
                  <div>
                    <p className="skill-create-section-kicker">Identity</p>
                    <h4 className="skill-create-section-title">Update the skill contract</h4>
                  </div>
                </div>

                <div className="skill-create-grid skill-create-grid-two-up">
                  <div className="skills-form-group">
                    <label className="skills-label">Skill Name</label>
                    <input className="skills-input" value={form.name} disabled />
                    <p className="skills-help-text">Renaming is locked here so the library path stays stable.</p>
                  </div>
                  <div className="skills-form-group">
                    <label className="skills-label">Max Context Tokens</label>
                    <input
                      className="skills-input"
                      type="number"
                      min="100"
                      step="100"
                      value={form.max_context_tokens}
                      onChange={(e) => setForm({ ...form, max_context_tokens: e.target.value })}
                    />
                  </div>
                </div>

                <div className="skills-form-group">
                  <label className="skills-label">Description</label>
                  <textarea
                    className="skills-textarea"
                    value={form.description}
                    onChange={(e) => setForm({ ...form, description: e.target.value })}
                    rows={3}
                  />
                </div>
              </section>

              <section className="skill-create-section">
                <div className="skill-create-section-header">
                  <div>
                    <p className="skill-create-section-kicker">Activation</p>
                    <h4 className="skill-create-section-title">Update triggers and targeting</h4>
                  </div>
                </div>

                <div className="skill-create-grid skill-create-grid-two-up">
                  <MultiValueField
                    label="Triggers"
                    value={form.triggers}
                    onChange={(value) => setForm({ ...form, triggers: value })}
                    placeholder="One trigger per line"
                    helpText="Edit the phrases that make this skill relevant."
                  />
                  <MultiValueField
                    label="Tags"
                    value={form.tags}
                    onChange={(value) => setForm({ ...form, tags: value })}
                    placeholder="One tag per line"
                    helpText="Keep these short and scannable."
                  />
                </div>

                <div className="skill-create-grid skill-create-grid-two-up">
                  <MultiValueField
                    label="Domains"
                    value={form.domains}
                    onChange={(value) => setForm({ ...form, domains: value })}
                    placeholder="linkedin.com"
                    helpText="Useful for browser-targeted skills."
                  />
                  <MultiValueField
                    label="URL Patterns"
                    value={form.url_patterns}
                    onChange={(value) => setForm({ ...form, url_patterns: value })}
                    placeholder="/jobs/**"
                    helpText="Optional path patterns for more specific matching."
                  />
                </div>

                <div className="skills-form-group">
                  <label className="skills-label">Success Criteria</label>
                  <textarea
                    className="skills-textarea skills-textarea-compact"
                    value={form.success_criteria}
                    onChange={(e) => setForm({ ...form, success_criteria: e.target.value })}
                    rows={3}
                  />
                </div>
              </section>

              <section className="skill-create-section">
                <div className="skill-create-section-header">
                  <div>
                    <p className="skill-create-section-kicker">Injection</p>
                    <h4 className="skill-create-section-title">Edit how this skill is invoked</h4>
                  </div>
                </div>

                <div className="skill-create-injection-grid">
                  <button
                    type="button"
                    className={`skill-create-injection-card ${form.injectionMode === 'auto' ? 'skill-create-injection-card-selected' : ''}`}
                    onClick={() => setForm({ ...form, injectionMode: 'auto' })}
                  >
                    <span className="skill-create-injection-title">Auto</span>
                    <span className="skill-create-injection-copy">Use scoring to inject it.</span>
                  </button>
                  <button
                    type="button"
                    className={`skill-create-injection-card ${form.injectionMode === 'force' ? 'skill-create-injection-card-selected' : ''}`}
                    onClick={() => setForm({ ...form, injectionMode: 'force' })}
                  >
                    <span className="skill-create-injection-title">Force Phrase</span>
                    <span className="skill-create-injection-copy">Specific phrases force this skill in.</span>
                  </button>
                  <button
                    type="button"
                    className={`skill-create-injection-card ${form.injectionMode === 'available' ? 'skill-create-injection-card-selected' : ''}`}
                    onClick={() => setForm({ ...form, injectionMode: 'available' })}
                  >
                    <span className="skill-create-injection-title">Available Only</span>
                    <span className="skill-create-injection-copy">Only use it by explicit request.</span>
                  </button>
                </div>

                <div className="skill-create-grid skill-create-grid-two-up">
                  <MultiValueField
                    label="Force Inject Phrases"
                    value={form.force_inject_phrases}
                    onChange={(value) => setForm({ ...form, force_inject_phrases: value })}
                    placeholder="One phrase per line"
                  />
                  <MultiValueField
                    label="Slash Commands"
                    value={form.slash_commands}
                    onChange={(value) => setForm({ ...form, slash_commands: value })}
                    placeholder="One command per line"
                  />
                </div>

                <MultiValueField
                  label="Allowed Tools"
                  value={form.allowed_tools}
                  onChange={(value) => setForm({ ...form, allowed_tools: value })}
                  placeholder="One tool per line"
                  rows={4}
                />
              </section>

              <section className="skill-create-section">
                <div className="skill-create-section-header">
                  <div>
                    <p className="skill-create-section-kicker">Instructions</p>
                    <h4 className="skill-create-section-title">Edit the markdown body</h4>
                  </div>
                </div>

                <div className="skills-form-group skill-editor-form-group-tight">
                  <textarea
                    className="skills-textarea skill-create-instructions"
                    value={form.content}
                    onChange={(e) => setForm({ ...form, content: e.target.value })}
                    rows={14}
                  />
                </div>
              </section>
            </div>

            <aside className="skill-editor-side-preview">
              <section className="skill-create-section skill-editor-side-panel">
                <div className="skill-create-section-header">
                  <div>
                    <p className="skill-create-section-kicker">Generated Contract</p>
                    <h4 className="skill-create-section-title">Structured edits become frontmatter</h4>
                  </div>
                </div>
                <pre className="skill-create-frontmatter-preview">{generatedFrontmatter}</pre>
              </section>

              <section className="skill-create-section skill-editor-side-panel">
                <div className="skill-create-section-header">
                  <div>
                    <p className="skill-create-section-kicker">Rendered Body</p>
                    <h4 className="skill-create-section-title">Preview the markdown instructions</h4>
                  </div>
                </div>
                <div className="skill-editor-preview-markdown">
                  <ReactMarkdown remarkPlugins={[remarkGfm]}>{form.content || '*No instructions yet.*'}</ReactMarkdown>
                </div>
              </section>
            </aside>
          </div>
        ) : (
          <div className="skill-editor-preview" role="document" aria-label="Skill content preview">
            {skill ? (
              <div className="skill-preview-layout">
                <section className="skill-preview-section skill-preview-section-hero">
                  <div className="skill-preview-hero-copy">
                    <p className="skill-preview-kicker">Overview</p>
                    <h3 className="skill-preview-section-title">{skill.description}</h3>
                  </div>
                  <div className="skill-preview-chip-list">
                    <span className="skill-preview-chip skill-preview-chip-strong">
                      {getArchetypeLabel(skill.archetype)}
                    </span>
                    {skill.force_inject ? <span className="skill-preview-chip">Force Inject</span> : null}
                    {skill.available_only ? <span className="skill-preview-chip">Available Only</span> : null}
                    {skill.force_inject_phrases?.length ? <span className="skill-preview-chip">Phrase Triggered</span> : null}
                    {skill.slash_commands?.length ? <span className="skill-preview-chip">Slash Ready</span> : null}
                  </div>
                </section>

                <section className="skill-preview-section">
                  <div className="skill-preview-section-header">
                    <p className="skill-preview-kicker">Overview</p>
                    <h3 className="skill-preview-section-heading">Core details</h3>
                  </div>
                  <div className="skill-preview-detail-grid">
                    {overviewItems.map((item) => (
                      <div key={item.label} className="skill-preview-detail-card">
                        <span className="skill-preview-detail-label">{item.label}</span>
                        <span className="skill-preview-detail-value">{item.value}</span>
                      </div>
                    ))}
                  </div>
                </section>

                {activationGroups.length > 0 ? (
                  <section className="skill-preview-section">
                    <div className="skill-preview-section-header">
                      <p className="skill-preview-kicker">Activation</p>
                      <h3 className="skill-preview-section-heading">When this skill becomes relevant</h3>
                    </div>
                    <div className="skill-preview-stack">
                      {activationGroups.map((group) => (
                        <div key={group.label} className="skill-preview-meta-row skill-preview-meta-row-stacked">
                          <span className="skill-preview-meta-key">{group.label}</span>
                          <div className="skill-preview-chip-list">
                            {group.values.map((value) => (
                              <span key={`${group.label}-${value}`} className="skill-preview-chip">
                                {value}
                              </span>
                            ))}
                          </div>
                        </div>
                      ))}
                    </div>
                  </section>
                ) : null}

                {injectionGroups.length > 0 ? (
                  <section className="skill-preview-section">
                    <div className="skill-preview-section-header">
                      <p className="skill-preview-kicker">Injection</p>
                      <h3 className="skill-preview-section-heading">How it enters a chat</h3>
                    </div>
                    <div className="skill-preview-stack">
                      {injectionGroups.map((group) => (
                        <div key={group.label} className="skill-preview-meta-row skill-preview-meta-row-stacked">
                          <span className="skill-preview-meta-key">{group.label}</span>
                          {group.values.length > 1 ? (
                            <div className="skill-preview-chip-list">
                              {group.values.map((value) => (
                                <span key={`${group.label}-${value}`} className="skill-preview-chip">
                                  {value}
                                </span>
                              ))}
                            </div>
                          ) : (
                            <div className="skill-preview-meta-value">{group.values[0]}</div>
                          )}
                        </div>
                      ))}
                    </div>
                  </section>
                ) : null}

                {resourceItems.length > 0 ? (
                  <section className="skill-preview-section">
                    <div className="skill-preview-section-header">
                      <p className="skill-preview-kicker">Resources</p>
                      <h3 className="skill-preview-section-heading">Supporting material</h3>
                    </div>
                    <div className="skill-preview-detail-grid">
                      {resourceItems.map((item) => (
                        <div key={item.label} className="skill-preview-detail-card">
                          <span className="skill-preview-detail-label">{item.label}</span>
                          <span className="skill-preview-detail-value">{item.value}</span>
                        </div>
                      ))}
                    </div>
                  </section>
                ) : null}

                {skill.content ? (
                  <section className="skill-preview-section">
                    <div className="skill-preview-section-header">
                      <p className="skill-preview-kicker">Instructions</p>
                      <h3 className="skill-preview-section-heading">What the skill teaches Margot to do</h3>
                    </div>
                    <div className="skill-editor-preview-markdown">
                      <ReactMarkdown remarkPlugins={[remarkGfm]}>{skill.content}</ReactMarkdown>
                    </div>
                  </section>
                ) : null}
              </div>
            ) : (
              <pre className="skill-editor-preview-text">{rawContent}</pre>
            )}
          </div>
        )}
      </div>

      <div className="skill-editor-footer">
        <span>
          {mode === 'details'
            ? 'Edit structured fields here, then save to regenerate the canonical frontmatter and markdown source.'
            : mode === 'source'
              ? 'Source mode is the raw SKILL.md escape hatch for advanced edits.'
              : 'Read view shows the structured activation and injection contract for this skill.'}
        </span>
        <span className="skill-editor-shortcuts">
          {mode === 'read' ? 'Choose Edit Details or Edit Source' : 'Cmd/Ctrl+S to save | Escape to reset or close'}
        </span>
      </div>
    </div>
  );
}
