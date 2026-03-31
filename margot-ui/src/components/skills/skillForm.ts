import type { CreateSkillRequest, SkillArchetype, SkillDetail } from '../../services/skillsApi';

export type InjectionMode = 'auto' | 'force' | 'available';

export interface ArchetypePreset {
  shortLabel: string;
  description: string;
  runtime: string;
  accentClassName: string;
  defaults: {
    agent_types: string[];
    triggers: string;
    domains: string;
    url_patterns: string;
    tags: string;
    allowed_tools: string;
    force_inject_phrases: string;
    slash_commands: string;
    success_criteria: string;
    max_context_tokens: string;
    content: string;
    injectionMode: InjectionMode;
  };
}

export interface SkillFormState {
  archetype: SkillArchetype;
  name: string;
  description: string;
  triggers: string;
  domains: string;
  url_patterns: string;
  tags: string;
  allowed_tools: string;
  force_inject_phrases: string;
  slash_commands: string;
  success_criteria: string;
  max_context_tokens: string;
  content: string;
  injectionMode: InjectionMode;
}

export const ARCHETYPE_PRESETS: Record<SkillArchetype, ArchetypePreset> = {
  regular: {
    shortLabel: 'Regular',
    description: 'General coordinator behavior for reusable instructions and response patterns.',
    runtime: 'Coordinator',
    accentClassName: 'skill-create-card-regular',
    defaults: {
      agent_types: ['coordinator'],
      triggers: `help me with
when the user asks about`,
      domains: '',
      url_patterns: '',
      tags: `workflow
instructions`,
      allowed_tools: '',
      force_inject_phrases: '',
      slash_commands: '',
      success_criteria: 'The response follows the workflow and gives the user a clear next action.',
      max_context_tokens: '1200',
      content: `## Purpose
Guide Margot through this workflow with concise, reliable instructions.

## Use This Skill When
- The user asks for this workflow directly
- The request benefits from consistent structure or output

## Response Style
- Start with the most useful action
- Stay specific and avoid filler
- End with the next step when it helps`,
      injectionMode: 'auto',
    },
  },
  browser: {
    shortLabel: 'Browser',
    description: 'Site-specific browser behavior, navigation rules, and completion criteria.',
    runtime: 'Browser Agent',
    accentClassName: 'skill-create-card-browser',
    defaults: {
      agent_types: ['browser'],
      triggers: `navigate the site
complete this browser flow`,
      domains: 'example.com',
      url_patterns: '/**',
      tags: `browser
navigation`,
      allowed_tools: `browser_navigate
browser_snapshot
browser_click
browser_type
browser_press_key
browser_wait_for`,
      force_inject_phrases: '',
      slash_commands: '',
      success_criteria: 'The browser flow reaches the target page and completes the requested action.',
      max_context_tokens: '1600',
      content: `## Goal
Help Margot operate this site reliably.

## Navigation Rules
- Prefer the clearest path to the target page
- Avoid risky or destructive actions unless the user asked for them
- Verify page state before moving forward

## Completion Checks
- Confirm the expected page or modal is visible
- Confirm the requested action succeeded before ending the run`,
      injectionMode: 'auto',
    },
  },
  marketing: {
    shortLabel: 'Marketing',
    description: 'Analysis and reporting skills for performance, channels, content, and recommendations.',
    runtime: 'Coordinator + Research',
    accentClassName: 'skill-create-card-marketing',
    defaults: {
      agent_types: ['coordinator', 'research'],
      triggers: `analyze campaign performance
review marketing results`,
      domains: '',
      url_patterns: '',
      tags: `marketing
analytics
reporting`,
      allowed_tools: `web_search
gcloud_run_report
gcloud_query_gsc_analytics
gcloud_list_gmc_products`,
      force_inject_phrases: '',
      slash_commands: 'marketing-audit',
      success_criteria: 'The output includes findings, evidence, and concrete next-step recommendations.',
      max_context_tokens: '1400',
      content: `## Objective
Turn marketing data into practical recommendations.

## Analysis Pattern
- Surface the most important movement first
- Tie conclusions to evidence or metrics
- Separate findings from recommendations

## Deliverable
- Key takeaways
- Risks or missed opportunities
- Clear next actions ranked by likely impact`,
      injectionMode: 'auto',
    },
  },
  email_labels: {
    shortLabel: 'Email Labels',
    description: 'Email triage logic for labeling, categorization, and inbox organization flows.',
    runtime: 'Coordinator',
    accentClassName: 'skill-create-card-email',
    defaults: {
      agent_types: ['coordinator'],
      triggers: `label these emails
categorize this inbox`,
      domains: '',
      url_patterns: '',
      tags: `email
labels
triage`,
      allowed_tools: '',
      force_inject_phrases: `label this inbox
triage these emails`,
      slash_commands: 'label-email',
      success_criteria: 'Every email is labeled consistently and the reasoning matches the label policy.',
      max_context_tokens: '1000',
      content: `## Labeling Goal
Apply labels consistently so the inbox becomes easier to review and act on.

## Classification Rules
- Prefer a single primary label unless the policy says otherwise
- Prioritize urgency, sender intent, and required follow-up
- Flag ambiguity instead of forcing a bad category

## Output Expectations
- State the label decision clearly
- Briefly justify edge cases or ambiguous emails`,
      injectionMode: 'force',
    },
  },
};

export const ARCHETYPE_ORDER: SkillArchetype[] = ['regular', 'browser', 'marketing', 'email_labels'];

export function createInitialSkillFormState(archetype: SkillArchetype = 'regular'): SkillFormState {
  const preset = ARCHETYPE_PRESETS[archetype].defaults;

  return {
    archetype,
    name: '',
    description: '',
    triggers: preset.triggers,
    domains: preset.domains,
    url_patterns: preset.url_patterns,
    tags: preset.tags,
    allowed_tools: preset.allowed_tools,
    force_inject_phrases: preset.force_inject_phrases,
    slash_commands: preset.slash_commands,
    success_criteria: preset.success_criteria,
    max_context_tokens: preset.max_context_tokens,
    content: preset.content,
    injectionMode: preset.injectionMode,
  };
}

export function createSkillFormFromDetail(skill: SkillDetail): SkillFormState {
  return {
    archetype: skill.archetype ?? 'regular',
    name: skill.name,
    description: skill.description,
    triggers: (skill.triggers ?? []).join('\n'),
    domains: (skill.domains ?? []).join('\n'),
    url_patterns: (skill.url_patterns ?? []).join('\n'),
    tags: (skill.tags ?? []).join('\n'),
    allowed_tools: (skill.allowed_tools ?? []).join('\n'),
    force_inject_phrases: (skill.force_inject_phrases ?? []).join('\n'),
    slash_commands: (skill.slash_commands ?? []).join('\n'),
    success_criteria: skill.success_criteria ?? '',
    max_context_tokens: skill.max_context_tokens ? String(skill.max_context_tokens) : '',
    content: skill.content ?? '',
    injectionMode: skill.force_inject ? 'force' : skill.available_only ? 'available' : 'auto',
  };
}

export function sanitizeSkillName(value: string): string {
  return value
    .toLowerCase()
    .replace(/\s+/g, '-')
    .replace(/[^a-z0-9-]/g, '')
    .replace(/-+/g, '-')
    .replace(/^-+/, '');
}

export function parseListField(value: string): string[] | undefined {
  const items = value
    .split(/\n|,/) 
    .map((item) => item.trim())
    .filter(Boolean);

  return items.length ? Array.from(new Set(items)) : undefined;
}

export function parseSlashCommands(value: string): string[] | undefined {
  const items = parseListField(value);
  return items?.map((item) => item.replace(/^\/+/, '')).filter(Boolean);
}

export function validateSkillName(value: string): string | null {
  if (!value.trim()) return 'Name is required';
  if (!/^[a-z][a-z0-9-]*$/.test(value)) {
    return 'Name must be lowercase, start with a letter, and contain only letters, numbers, and hyphens';
  }
  return null;
}

export function buildCreateSkillRequest(form: SkillFormState): CreateSkillRequest {
  const preset = ARCHETYPE_PRESETS[form.archetype];
  const maxContextTokens = Number.parseInt(form.max_context_tokens, 10);
  const description = form.description.trim();

  return {
    name: form.name.trim(),
    description,
    content: form.content.trim(),
    archetype: form.archetype,
    ui: {
      summary: `${preset.shortLabel} skill for ${description.toLowerCase()}`,
    },
    agent_types: preset.defaults.agent_types,
    triggers: parseListField(form.triggers),
    domains: parseListField(form.domains),
    url_patterns: parseListField(form.url_patterns),
    tags: parseListField(form.tags),
    allowed_tools: parseListField(form.allowed_tools),
    force_inject_phrases: parseListField(form.force_inject_phrases),
    slash_commands: parseSlashCommands(form.slash_commands),
    success_criteria: form.success_criteria.trim() || undefined,
    max_context_tokens: Number.isFinite(maxContextTokens) ? maxContextTokens : undefined,
    force_inject: form.injectionMode === 'force',
    available_only: form.injectionMode === 'available',
  };
}

function yamlEscape(value: string): string {
  return JSON.stringify(value);
}

function yamlLines(value: unknown, indent = 0): string[] {
  const prefix = ' '.repeat(indent);

  if (value === null || value === undefined) return [];
  if (typeof value === 'string') return [`${prefix}${yamlEscape(value)}`];
  if (typeof value === 'number' || typeof value === 'boolean') return [`${prefix}${String(value)}`];

  if (Array.isArray(value)) {
    if (value.length === 0) return [];
    return value.flatMap((item) => {
      if (typeof item === 'string' || typeof item === 'number' || typeof item === 'boolean') {
        return [`${prefix}- ${typeof item === 'string' ? yamlEscape(item) : String(item)}`];
      }

      const nested = yamlLines(item, indent + 2);
      if (nested.length === 0) return [];
      return [`${prefix}- ${nested[0].trimStart()}`, ...nested.slice(1)];
    });
  }

  const entries = Object.entries(value as Record<string, unknown>).filter(([, entry]) => {
    if (entry === null || entry === undefined) return false;
    if (Array.isArray(entry)) return entry.length > 0;
    if (typeof entry === 'object') return Object.keys(entry as Record<string, unknown>).length > 0;
    return true;
  });

  return entries.flatMap(([key, entry]) => {
    if (typeof entry === 'string' || typeof entry === 'number' || typeof entry === 'boolean') {
      return [`${prefix}${key}: ${typeof entry === 'string' ? yamlEscape(entry) : String(entry)}`];
    }

    const nested = yamlLines(entry, indent + 2);
    if (nested.length === 0) return [];
    return [`${prefix}${key}:`, ...nested];
  });
}

export function buildFrontmatterPreview(form: SkillFormState): string {
  const request = buildCreateSkillRequest(form);
  const ordered: Record<string, unknown> = {
    name: request.name,
    description: request.description,
    archetype: request.archetype,
    ui: request.ui,
    agent_types: request.agent_types,
    triggers: request.triggers,
    domains: request.domains,
    url_patterns: request.url_patterns,
    tags: request.tags,
    allowed_tools: request.allowed_tools,
    force_inject_phrases: request.force_inject_phrases,
    slash_commands: request.slash_commands,
    max_context_tokens: request.max_context_tokens,
    success_criteria: request.success_criteria,
    force_inject: request.force_inject || undefined,
    available_only: request.available_only || undefined,
  };

  return ['---', ...yamlLines(ordered), '---'].join('\n');
}

export function buildSkillSourceFromForm(form: SkillFormState): string {
  const frontmatter = buildFrontmatterPreview(form);
  const body = form.content.trim();
  return `${frontmatter}\n\n${body}\n`;
}
