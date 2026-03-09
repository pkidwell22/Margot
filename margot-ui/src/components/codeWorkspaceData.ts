export type CodeEntryKind = 'user' | 'assistant' | 'tool' | 'status';

export interface CodeEntry {
  id: string;
  kind: CodeEntryKind;
  label?: string;
  content: string;
  meta?: string;
}

export interface CodeSession {
  id: string;
  title: string;
  branch: string;
  mode: 'Build' | 'Refactor' | 'Debug' | 'Review';
  model: string;
  priority: 'Low' | 'Medium' | 'High';
  updatedLabel: string;
  messageCount: number;
  changeCount: number;
  entries: CodeEntry[];
  focusFiles: string[];
  reviewSummary: string;
}

export interface CodeProject {
  id: string;
  name: string;
  rootPath: string;
  accent: string;
  sessions: CodeSession[];
  tree: string[];
}

export const CODE_PROJECTS: CodeProject[] = [
  {
    id: 'margot',
    name: 'Margot',
    rootPath: '/Projects/Margot/margot',
    accent: '#e5e7eb',
    sessions: [
      {
        id: 'margot-refactor',
        title: 'Margot March refactor follow-through overview',
        branch: 'Ides-of-March',
        mode: 'Review',
        model: 'GPT-5.4',
        priority: 'High',
        updatedLabel: 'just now',
        messageCount: 12,
        changeCount: 0,
        entries: [
          {
            id: 'mr-0',
            kind: 'user',
            label: 'User',
            content: 'Make the desktop Code surface feel more like Margot itself, while keeping the review and files columns intact.',
            meta: 'latest direction',
          },
          {
            id: 'mr-1',
            kind: 'assistant',
            content: 'Patch `design-revamp.css` and move the desktop Code workspace closer to the OpenCode GUI layout. Then replace the chat library with coding sessions grouped by project.',
            meta: 'step to keep the desktop coding surface aligned with the new direction.',
          },
          {
            id: 'mr-2',
            kind: 'status',
            label: 'Planning',
            content: 'Inspect sidebar composition, swap in code-session navigation, and rebuild the workspace as a three-pane coding surface.',
          },
          {
            id: 'mr-3',
            kind: 'tool',
            label: 'Shell',
            content: 'Build desktop frontend with Code page',
            meta: 'npm run build',
          },
          {
            id: 'mr-4',
            kind: 'assistant',
            content: 'The next pass should treat the left rail as project-scoped session memory, not chat history. That lets us slot in future coding sessions without reworking the rest of the desktop shell.',
          },
          {
            id: 'mr-5',
            kind: 'assistant',
            content: 'Review mode stays active on the center panel, while the right side can stay generic for file context until the actual coding runtime lands.',
          },
        ],
        focusFiles: [
          'margot-ui/src/App.tsx',
          'margot-ui/src/components/CodePage.tsx',
          'margot-ui/src/components/CodeSidebar.tsx',
          'margot-ui/src/styles/design-revamp.css',
        ],
        reviewSummary: '0 changes',
      },
      {
        id: 'margot-reasoning-refresh',
        title: 'Desktop reasoning UI neutral refresh',
        branch: 'Ides-of-March',
        mode: 'Refactor',
        model: 'GPT-5.4',
        priority: 'Medium',
        updatedLabel: '18 min ago',
        messageCount: 8,
        changeCount: 6,
        entries: [
          {
            id: 'rr-1',
            kind: 'assistant',
            content: 'Refine the active reasoning styles so the selected state inherits the neutral white and light-gray palette instead of older green accents.',
          },
        ],
        focusFiles: [
          'margot-ui/src/components/ChatInput.tsx',
          'margot-ui/src/styles/design-revamp.css',
        ],
        reviewSummary: '6 changes',
      },
    ],
    tree: [
      '.gitignore',
      'README.md',
      'margot-ui/',
      'margot-backend/',
      'IOS-APP/',
      'public_docs/',
      'website/',
    ],
  },
  {
    id: 'gate-depot',
    name: 'Gate Depot Storefront',
    rootPath: '/Projects/GateDepot/storefront',
    accent: '#38bdf8',
    sessions: [
      {
        id: 'gate-checkout-polish',
        title: 'Checkout polish pass',
        branch: 'main',
        mode: 'Build',
        model: 'GPT-5.4',
        priority: 'High',
        updatedLabel: '2 hr ago',
        messageCount: 5,
        changeCount: 14,
        entries: [
          {
            id: 'gc-1',
            kind: 'assistant',
            content: 'Tighten the shipping estimate block, simplify mobile spacing, and keep the buy-flow metrics stable.',
          },
        ],
        focusFiles: ['src/routes/checkout.tsx', 'src/components/OrderSummary.tsx'],
        reviewSummary: '14 changes',
      },
    ],
    tree: ['src/', 'public/', 'package.json', 'tailwind.config.ts', 'vite.config.ts'],
  },
  {
    id: 'portfolio',
    name: 'Portfolio Site',
    rootPath: '/Projects/MMS/website',
    accent: '#f59e0b',
    sessions: [
      {
        id: 'portfolio-case-study',
        title: 'Case study layout cleanup',
        branch: 'content-polish',
        mode: 'Debug',
        model: 'GPT-5.4',
        priority: 'Low',
        updatedLabel: 'yesterday',
        messageCount: 4,
        changeCount: 3,
        entries: [
          {
            id: 'pc-1',
            kind: 'assistant',
            content: 'Audit heading rhythm, code blocks, and screenshot widths across the technical paper pages.',
          },
        ],
        focusFiles: ['website/technical-paper.md', 'src/pages/CaseStudy.tsx'],
        reviewSummary: '3 changes',
      },
    ],
    tree: ['src/', 'content/', 'public/', 'package.json'],
  },
];

export function findCodeProjectAndSession(sessionId: string) {
  for (const project of CODE_PROJECTS) {
    const session = project.sessions.find((entry) => entry.id === sessionId);
    if (session) {
      return { project, session };
    }
  }
  return { project: CODE_PROJECTS[0], session: CODE_PROJECTS[0].sessions[0] };
}
