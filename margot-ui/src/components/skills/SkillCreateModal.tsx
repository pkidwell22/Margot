import { useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertCircle,
  Bot,
  ChevronRight,
  Globe,
  Loader2,
  Megaphone,
  Plus,
  Tags,
  X,
} from 'lucide-react';
import { skillsApi, type SkillArchetype } from '../../services/skillsApi';
import {
  ARCHETYPE_ORDER,
  ARCHETYPE_PRESETS,
  buildCreateSkillRequest,
  buildFrontmatterPreview,
  createInitialSkillFormState,
  sanitizeSkillName,
  validateSkillName,
  type SkillFormState,
} from './skillForm';

interface SkillCreateModalProps {
  isOpen: boolean;
  onClose: () => void;
  onComplete: () => void;
}

interface MultiValueFieldProps {
  label: string;
  value: string;
  onChange: (value: string) => void;
  placeholder: string;
  helpText?: string;
  rows?: number;
  disabled?: boolean;
}

const ARCHETYPE_ICONS: Record<SkillArchetype, typeof Bot> = {
  regular: Bot,
  browser: Globe,
  marketing: Megaphone,
  email_labels: Tags,
};

function MultiValueField({
  label,
  value,
  onChange,
  placeholder,
  helpText,
  rows = 3,
  disabled = false,
}: MultiValueFieldProps) {
  return (
    <div className="skills-form-group">
      <label className="skills-label">{label}</label>
      <textarea
        className="skills-textarea skills-textarea-compact"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        rows={rows}
        disabled={disabled}
      />
      {helpText ? <p className="skills-help-text">{helpText}</p> : null}
    </div>
  );
}

export function SkillCreateModal({ isOpen, onClose, onComplete }: SkillCreateModalProps) {
  const [form, setForm] = useState<SkillFormState>(() => createInitialSkillFormState());
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const nameInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!isOpen) return;

    setForm(createInitialSkillFormState());
    setError(null);
    setCreating(false);
    setTimeout(() => nameInputRef.current?.focus(), 120);
  }, [isOpen]);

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

  const selectedPreset = ARCHETYPE_PRESETS[form.archetype];
  const generatedFrontmatter = useMemo(() => buildFrontmatterPreview(form), [form]);

  const injectionCopy = useMemo(() => {
    switch (form.injectionMode) {
      case 'force':
        return 'Inject this skill when one of the matching force phrases appears.';
      case 'available':
        return 'Keep this skill available for manual or slash-based use only.';
      default:
        return 'Let runtime scoring decide when this skill should enter the chat.';
    }
  }, [form.injectionMode]);

  const updateForm = (patch: Partial<SkillFormState>) => {
    setForm((current) => ({ ...current, ...patch }));
  };

  const applyArchetype = (archetype: SkillArchetype) => {
    const nextState = createInitialSkillFormState(archetype);
    setForm((current) => ({
      ...nextState,
      name: current.name,
      description: current.description,
    }));
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    const nameError = validateSkillName(form.name);
    if (nameError) {
      setError(nameError);
      return;
    }

    if (!form.description.trim()) {
      setError('Description is required');
      return;
    }

    if (!form.content.trim()) {
      setError('Instructions are required');
      return;
    }

    setCreating(true);

    try {
      await skillsApi.createSkill(buildCreateSkillRequest(form));
      onComplete();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to create skill');
    } finally {
      setCreating(false);
    }
  };

  if (!isOpen) return null;

  return (
    <div className="skills-modal-overlay" onClick={onClose}>
      <div className="skills-modal skills-modal-wide" onClick={(e) => e.stopPropagation()}>
        <div className="skills-modal-header skills-modal-header-stacked">
          <div>
            <p className="skills-modal-eyebrow">SKSTD-003</p>
            <h3 className="skills-modal-title">Create New Skill</h3>
            <p className="skills-modal-subtitle">
              Start with an archetype, then shape identity, activation, injection, and
              instructions without touching raw source.
            </p>
          </div>
          <button
            className="skills-button skills-button-icon"
            onClick={onClose}
            title="Close"
            disabled={creating}
          >
            <X size={18} />
          </button>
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

        <form onSubmit={handleSubmit} className="skills-modal-form skills-modal-form-rich">
          <section className="skill-create-section">
            <div className="skill-create-section-header">
              <div>
                <p className="skill-create-section-kicker">Archetype</p>
                <h4 className="skill-create-section-title">Choose the skill shape first</h4>
              </div>
              <span className="skill-create-runtime-pill">{selectedPreset.runtime}</span>
            </div>

            <div className="skill-create-card-grid">
              {ARCHETYPE_ORDER.map((archetype) => {
                const preset = ARCHETYPE_PRESETS[archetype];
                const Icon = ARCHETYPE_ICONS[archetype];
                const selected = form.archetype === archetype;

                return (
                  <button
                    key={archetype}
                    type="button"
                    className={`skill-create-card ${preset.accentClassName} ${selected ? 'skill-create-card-selected' : ''}`}
                    onClick={() => applyArchetype(archetype)}
                    disabled={creating}
                  >
                    <div className="skill-create-card-header">
                      <span className="skill-create-card-icon">
                        <Icon size={16} />
                      </span>
                      <span className="skill-create-card-label">{preset.shortLabel}</span>
                    </div>
                    <p className="skill-create-card-description">{preset.description}</p>
                    <span className="skill-create-card-runtime">
                      <ChevronRight size={14} />
                      {preset.runtime}
                    </span>
                  </button>
                );
              })}
            </div>
          </section>

          <section className="skill-create-section">
            <div className="skill-create-section-header">
              <div>
                <p className="skill-create-section-kicker">Identity</p>
                <h4 className="skill-create-section-title">Name the skill and define the promise</h4>
              </div>
              <span className="skill-create-agent-pill">
                {selectedPreset.defaults.agent_types.join(' + ')}
              </span>
            </div>

            <div className="skill-create-grid skill-create-grid-two-up">
              <div className="skills-form-group">
                <label htmlFor="skill-name" className="skills-label">
                  Skill Name
                </label>
                <input
                  ref={nameInputRef}
                  id="skill-name"
                  type="text"
                  className="skills-input"
                  value={form.name}
                  onChange={(e) => updateForm({ name: sanitizeSkillName(e.target.value) })}
                  placeholder="my-skill-name"
                  disabled={creating}
                />
                <p className="skills-help-text">
                  Lowercase letters, numbers, and hyphens only. Must start with a letter.
                </p>
              </div>

              <div className="skills-form-group">
                <label htmlFor="skill-max-context" className="skills-label">
                  Max Context Tokens
                </label>
                <input
                  id="skill-max-context"
                  type="number"
                  min="100"
                  step="100"
                  className="skills-input"
                  value={form.max_context_tokens}
                  onChange={(e) => updateForm({ max_context_tokens: e.target.value })}
                  placeholder="1200"
                  disabled={creating}
                />
                <p className="skills-help-text">
                  Budget this skill can consume when it is injected into context.
                </p>
              </div>
            </div>

            <div className="skills-form-group">
              <label htmlFor="skill-description" className="skills-label">
                Description
              </label>
              <textarea
                id="skill-description"
                className="skills-textarea"
                value={form.description}
                onChange={(e) => updateForm({ description: e.target.value })}
                placeholder={`What does this ${selectedPreset.shortLabel.toLowerCase()} skill help Margot do?`}
                rows={3}
                disabled={creating}
              />
            </div>
          </section>

          <section className="skill-create-section">
            <div className="skill-create-section-header">
              <div>
                <p className="skill-create-section-kicker">Activation</p>
                <h4 className="skill-create-section-title">Tell Margot when this skill is relevant</h4>
              </div>
            </div>

            <div className="skill-create-grid skill-create-grid-two-up">
              <MultiValueField
                label="Triggers"
                value={form.triggers}
                onChange={(value) => updateForm({ triggers: value })}
                placeholder={`One trigger per line\n${selectedPreset.defaults.triggers}`}
                helpText="These phrases help runtime scoring match the skill to a request."
                disabled={creating}
              />
              <MultiValueField
                label="Tags"
                value={form.tags}
                onChange={(value) => updateForm({ tags: value })}
                placeholder={`One tag per line\n${selectedPreset.defaults.tags}`}
                helpText="Use short nouns that describe the domain or workflow."
                disabled={creating}
              />
            </div>

            {form.archetype === 'browser' ? (
              <div className="skill-create-grid skill-create-grid-two-up">
                <MultiValueField
                  label="Domains"
                  value={form.domains}
                  onChange={(value) => updateForm({ domains: value })}
                  placeholder="linkedin.com\nupwork.com"
                  helpText="One domain per line. Browser skills usually anchor here."
                  disabled={creating}
                />
                <MultiValueField
                  label="URL Patterns"
                  value={form.url_patterns}
                  onChange={(value) => updateForm({ url_patterns: value })}
                  placeholder="/jobs/**\n/apply/**"
                  helpText="Optional path patterns for more precise browser selection."
                  disabled={creating}
                />
              </div>
            ) : null}

            {(form.archetype === 'marketing' || form.archetype === 'regular') ? (
              <div className="skills-form-group">
                <label htmlFor="skill-success-criteria" className="skills-label">
                  Success Criteria
                </label>
                <textarea
                  id="skill-success-criteria"
                  className="skills-textarea skills-textarea-compact"
                  value={form.success_criteria}
                  onChange={(e) => updateForm({ success_criteria: e.target.value })}
                  placeholder="What should a good output accomplish?"
                  rows={3}
                  disabled={creating}
                />
              </div>
            ) : null}
          </section>

          <section className="skill-create-section">
            <div className="skill-create-section-header">
              <div>
                <p className="skill-create-section-kicker">Injection</p>
                <h4 className="skill-create-section-title">Control how the skill enters a conversation</h4>
              </div>
            </div>

            <div className="skill-create-injection-grid">
              <button
                type="button"
                className={`skill-create-injection-card ${form.injectionMode === 'auto' ? 'skill-create-injection-card-selected' : ''}`}
                onClick={() => updateForm({ injectionMode: 'auto' })}
                disabled={creating}
              >
                <span className="skill-create-injection-title">Auto</span>
                <span className="skill-create-injection-copy">Runtime scoring injects it when strongly matched.</span>
              </button>
              <button
                type="button"
                className={`skill-create-injection-card ${form.injectionMode === 'force' ? 'skill-create-injection-card-selected' : ''}`}
                onClick={() => updateForm({ injectionMode: 'force' })}
                disabled={creating}
              >
                <span className="skill-create-injection-title">Force Phrase</span>
                <span className="skill-create-injection-copy">Specific phrases always bring the skill in.</span>
              </button>
              <button
                type="button"
                className={`skill-create-injection-card ${form.injectionMode === 'available' ? 'skill-create-injection-card-selected' : ''}`}
                onClick={() => updateForm({ injectionMode: 'available' })}
                disabled={creating}
              >
                <span className="skill-create-injection-title">Available Only</span>
                <span className="skill-create-injection-copy">Keep it callable, but do not auto-inject it.</span>
              </button>
            </div>

            <p className="skill-create-injection-note">{injectionCopy}</p>

            <div className="skill-create-grid skill-create-grid-two-up">
              <MultiValueField
                label="Force Inject Phrases"
                value={form.force_inject_phrases}
                onChange={(value) => updateForm({ force_inject_phrases: value })}
                placeholder="when i say this\ninject this skill"
                helpText="One phrase per line. Best for exact language you want to honor."
                disabled={creating}
              />
              <MultiValueField
                label="Slash Commands"
                value={form.slash_commands}
                onChange={(value) => updateForm({ slash_commands: value })}
                placeholder={`One command per line\n${selectedPreset.defaults.slash_commands || 'skill-name'}`}
                helpText="Do not include the leading slash. One command per line."
                disabled={creating}
              />
            </div>

            {(form.archetype === 'browser' || form.archetype === 'marketing' || form.archetype === 'regular') ? (
              <MultiValueField
                label="Allowed Tools"
                value={form.allowed_tools}
                onChange={(value) => updateForm({ allowed_tools: value })}
                placeholder={`One tool per line\n${selectedPreset.defaults.allowed_tools || 'browser_navigate'}`}
                helpText="Optional runtime guardrails for which tools this skill should use."
                rows={4}
                disabled={creating}
              />
            ) : null}
          </section>

          <section className="skill-create-section">
            <div className="skill-create-section-header">
              <div>
                <p className="skill-create-section-kicker">Instructions</p>
                <h4 className="skill-create-section-title">Write the skill body that becomes `SKILL.md`</h4>
              </div>
            </div>

            <div className="skills-form-group">
              <textarea
                className="skills-textarea skill-create-instructions"
                value={form.content}
                onChange={(e) => updateForm({ content: e.target.value })}
                placeholder="Write the instruction body for this skill..."
                rows={14}
                disabled={creating}
              />
              <p className="skills-help-text">
                Frontmatter is generated from this form. This field is the markdown body only.
              </p>
            </div>
          </section>

          <section className="skill-create-section">
            <div className="skill-create-section-header">
              <div>
                <p className="skill-create-section-kicker">Generated Contract</p>
                <h4 className="skill-create-section-title">Preview the frontmatter before you save</h4>
              </div>
            </div>

            <pre className="skill-create-frontmatter-preview">{generatedFrontmatter}</pre>
            <p className="skills-help-text">
              Creation adds the generated frontmatter and then stores your instruction body below it.
            </p>
          </section>

          <div className="skills-modal-actions">
            <button type="button" className="skills-button" onClick={onClose} disabled={creating}>
              Cancel
            </button>
            <button
              type="submit"
              className="skills-button skills-button-primary"
              disabled={creating || !form.name.trim() || !form.description.trim() || !form.content.trim()}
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
