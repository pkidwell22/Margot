---
name: upwork-proposals
description: Apply to Upwork jobs with direct proposal-page workflows and reusable proposal templates
agent_types: [browser]
triggers:
  - upwork proposal
  - apply on upwork
  - submit upwork proposal
  - upwork job apply
  - upwork cover letter
domains:
  - upwork.com
  - www.upwork.com
url_patterns:
  - /jobs/~*
  - /job/*
  - /nx/proposals/job/*/apply/*
allowed_tools:
  - browser_navigate
  - browser_click
  - browser_type
  - browser_select_option
  - browser_press_key
  - browser_snapshot
  - browser_wait_for
  - browser_scroll
  - generate_cover_letter
tags:
  - upwork
  - proposal
  - job-application
  - cover-letter
  - freelance
max_context_tokens: 4000
success_criteria: Upwork proposal confirmation is visible after submit
browser:
  start_url: https://www.upwork.com
  guardrails:
    - "Prefer direct proposal URLs over search-result loops"
    - "Stop immediately on login, auth, 2FA, or captcha blockers"
    - "Do not claim submission without visible confirmation"
slash_commands:
  - upwork-proposals

---

# Skill: Upwork Proposal Applications

## Overview

This skill handles direct Upwork proposal submission workflows and includes reusable proposal templates tailored to Patrick Kidwell's AI/backend profile.

Use this skill when the task is to open a specific Upwork job/proposal URL, complete proposal form fields, upload assets, and submit one proposal with strict stop conditions.

## Execution Contract

When on `https://www.upwork.com/nx/proposals/job/*/apply/`, follow this order unless the user says otherwise:

1. Set hourly rate (default: 50 USD/hr).
2. Set rate increase schedule (default: Never).
3. Attach or open cover letter section.
4. Fill cover letter content.
5. Attach resume from provided local path.
6. Add one portfolio project if requested.
7. Keep boost connects at 0 unless user explicitly requests boosting.
8. Click `Send for X Connects`.
9. Confirm submission on the follow-up confirmation step.

If any required control is missing, scroll and retry once, then stop with exact blocker and current URL.

---

# Upwork Proposal Templates - Patrick Kidwell

## Usage Notes for Browser Agent

- Replace `{{PLACEHOLDERS}}` with job-specific details.
- `{{JOB_TITLE}}` - the title of the Upwork posting
- `{{CLIENT_NAME}}` - client name if visible
- `{{SPECIFIC_REQUIREMENT}}` - a specific ask from the job description, quoted or paraphrased
- `{{RELEVANT_DETAIL}}` - something from the job post that shows you read it
- `{{TECH_THEY_MENTIONED}}` - specific tech stack from the posting
- `{{THEIR_PROBLEM}}` - the core problem they described
- `{{THEIR_INDUSTRY}}` - client's industry or domain
- Keep proposals under 250 words - Upwork clients skim.
- Lead with relevance, not biography.

---

## Template 1: AI/ML Agent & LLM Engineering

**Best for:** Jobs asking for LLM agents, tool-use systems, multi-agent orchestration, AI assistants, autonomous workflows, MCP integrations

**Proposal:**

Hi - {{RELEVANT_DETAIL}} caught my attention because I've spent the last year building exactly this kind of system.

I'm the sole architect of Margot, a production AI assistant with a coordinator agent (Grok 4.1 Fast, 2M token context) orchestrating 140+ tools through a ReAct loop pattern. The system includes seven specialized subagents, a four-layer memory architecture (short-term, semantic, episodic, procedural) that improved accuracy by 26%, and parallel tool execution that cut API calls by 30-50%. It runs across desktop (Tauri 2.0) and mobile (iOS/SwiftUI) with real-time streaming.

For {{JOB_TITLE}}, here's how I'd approach it:

- {{APPROACH_STEP_1 - e.g., "Design the agent's tool routing layer using a tiered selection strategy so it picks the right tool >95% of the time"}}
- {{APPROACH_STEP_2 - e.g., "Implement the ReAct loop with guardrails for up to 30 sequential operations"}}
- {{APPROACH_STEP_3 - e.g., "Build the integration layer for your existing APIs using MCP protocol"}}

A few things that set my work apart: I've solved the hard reliability problems - tool calling accuracy above 95%, shell safety with pre-execution analysis, and self-healing browser automation with failure taxonomy and trace artifacts. These aren't demo projects; Margot runs daily handling real tasks across Google Cloud, GitHub, and desktop operations.

Happy to walk through the architecture or share specific implementation details. What's the best way to connect?

---

## Template 2: RAG / Chatbot / Conversational AI

**Best for:** Jobs asking for chatbots, knowledge base Q&A, RAG pipelines, document retrieval, conversational interfaces, customer support AI

**Proposal:**

Hi - I saw you're looking for {{RELEVANT_DETAIL}}, and this maps directly to systems I've built and use in production.

I've designed and implemented RAG pipelines using pgvector, FAISS, and Chroma with semantic search and context-aware retrieval. My production system (Margot) uses a Mem0-inspired four-layer memory architecture - short-term conversation context, semantic fact storage with pgvector embeddings and HNSW indexes, episodic summaries with importance decay, and procedural learned workflows. This setup achieved a 26% accuracy improvement over baseline retrieval.

For {{JOB_TITLE}}, I'd focus on:

- {{APPROACH_STEP_1 - e.g., "Document ingestion pipeline with chunking strategy tuned to your content type"}}
- {{APPROACH_STEP_2 - e.g., "Vector store setup with pgvector, similarity threshold filtering, and multi-tier relevance scoring"}}
- {{APPROACH_STEP_3 - e.g., "Conversational interface with context management achieving 80-95% token reduction per turn"}}

On the infrastructure side, I build with FastAPI, PostgreSQL, and async processing - so the retrieval layer is production-grade, not a notebook prototype. I've also built context management systems that reduce token usage by 80-95% without losing retrieval quality, which keeps costs predictable at scale.

I'd love to understand more about {{THEIR_PROBLEM}} and the volume of documents you're working with. What works best for a quick call?

---

## Template 3: Python Backend / API / Automation

**Best for:** Jobs asking for Python development, FastAPI/Flask APIs, automation scripts, integrations, data pipelines, backend systems, webhook handlers

**Proposal:**

Hi - {{RELEVANT_DETAIL}} is a good fit for my background. I build Python backends and automation systems professionally, and I've shipped production code that handles real workloads daily.

My core stack is Python with FastAPI, PostgreSQL, and async processing. Some relevant work: I built a multi-connection OAuth architecture handling Google Cloud APIs (GA4, GSC, GMC, Gmail, Drive, Sheets, Calendar - 68 tools total) with automatic routing between different service accounts. I've also built automated reporting pipelines that run on schedules, analyze client websites via PageSpeed Insights, and populate shared Google Sheets with actionable results.

For {{JOB_TITLE}}, here's my approach:

- {{APPROACH_STEP_1 - e.g., "Map out the data flow and define the API contract"}}
- {{APPROACH_STEP_2 - e.g., "Build the core endpoints with proper error handling, validation, and async where it matters"}}
- {{APPROACH_STEP_3 - e.g., "Set up the integration with your existing systems and write tests against real data"}}

I'm comfortable with Docker, Cloud Run, Railway for deployment, and I've worked with WebSockets, SSE streaming, and background task processing. I write code that other people (and agents) can maintain - clean structure, proper typing, and documentation where it counts.

What's the timeline looking like for this? Happy to scope it out in more detail.

---

## Template 4: Google Analytics / Marketing Tech (AI Focus)

**Best for:** Jobs asking for GA4 setup, analytics automation, marketing dashboards, reporting pipelines, PageSpeed audits, Google Ads optimization - especially anything involving AI-powered workflows

**Proposal:**

Hi - {{RELEVANT_DETAIL}} is right in my wheelhouse. I combine hands-on marketing analytics experience with AI engineering, which means I don't just pull reports - I build systems that generate insights automatically.

On the marketing side: I've managed $450k+ in Google Ads with ROAS over 1,100%, hold Google certifications in Search, Shopping, Display, and Measurement, and have built custom GA4/GSC connectors for traffic and revenue analysis. On the AI side: I built a conversational agent that lets non-technical staff query Google Cloud Analytics APIs using natural language - it translates plain English into structured API calls and returns formatted insights.

For {{JOB_TITLE}}, I'd approach it as:

- {{APPROACH_STEP_1 - e.g., "Audit your current GA4 setup and identify gaps in tracking or configuration"}}
- {{APPROACH_STEP_2 - e.g., "Build an automated pipeline that pulls data from GA4/GSC and generates actionable reports on a schedule"}}
- {{APPROACH_STEP_3 - e.g., "Create a natural language interface so your team can ask questions about the data without touching the API"}}

I also run automated PageSpeed Insights audits for clients every two weeks, populating shared Google Sheets with performance recommendations. This isn't theoretical - it's running in production for active client engagements through my consultancy, Prolutions.

Would love to learn more about {{THEIR_PROBLEM}} and what your current setup looks like. When works for a quick chat?

---

## Quick Openers (Mix & Match)

Use these as alternative opening lines depending on the job post:

| Situation | Opener |
|-----------|--------|
| They described a specific pain point | "The {{PAIN_POINT}} problem you described is one I've solved before - here's how." |
| They listed a tech stack you match | "Your stack ({{TECH_THEY_MENTIONED}}) is exactly what I work with daily." |
| Small team / startup energy | "I like that you're building this lean. I work the same way - ship fast, iterate, keep it clean." |
| They want someone senior | "I've built this from zero to production, not just followed tutorials. Happy to show the codebase." |
| Vague job post | "I have a few questions about scope, but based on what you've described, here's how I'd think about it." |
| They mention budget constraints | "I'm efficient with scope - I'll tell you what matters most to build first and what can wait." |

---

## Closing Lines (Rotate These)

- "Happy to walk through the architecture or share specific implementation details. What's the best way to connect?"
- "I can scope this out in more detail once I understand your setup. When works for a quick call?"
- "Want me to put together a brief technical outline before we talk? Happy to invest the time upfront."
- "I've got availability to start {{TIMEFRAME}}. Let me know if you'd like to discuss further."
- "If you'd like to see how I've solved similar problems, I'm happy to share relevant code or demos."

## Deterministic Flows (Recorded)
```json
{
  "upwork-proposals": {
    "anchors": [
      "Select highlight",
      "Add to highlights",
      "Send for 24 Connects"
    ],
    "steps": [
      {
        "action": "click",
        "selector": {
          "role": "textarea",
          "text": "",
          "ariaLabel": "",
          "title": "",
          "dataControlName": "",
          "dataTest": ""
        }
      },
      {
        "action": "type",
        "selector": {
          "label": "",
          "ariaLabel": "",
          "name": "",
          "placeholder": ""
        },
        "value": "agree"
      },
      {
        "action": "click",
        "selector": {
          "role": "textarea",
          "text": "",
          "ariaLabel": "",
          "title": "",
          "dataControlName": "",
          "dataTest": ""
        }
      },
      {
        "action": "click",
        "selector": {
          "role": "textarea",
          "text": "",
          "ariaLabel": "",
          "title": "",
          "dataControlName": "",
          "dataTest": ""
        }
      },
      {
        "action": "click",
        "selector": {
          "role": "button",
          "text": "Select highlight",
          "ariaLabel": "",
          "title": "",
          "dataControlName": "",
          "dataTest": ""
        }
      },
      {
        "action": "click",
        "selector": {
          "role": "button",
          "text": "Select highlight",
          "ariaLabel": "",
          "title": "",
          "dataControlName": "",
          "dataTest": ""
        }
      },
      {
        "action": "click",
        "selector": {
          "role": "button",
          "text": "Add to highlights",
          "ariaLabel": "",
          "title": "",
          "dataControlName": "",
          "dataTest": ""
        }
      },
      {
        "action": "click",
        "selector": {
          "role": "button",
          "text": "Send for 24 Connects",
          "ariaLabel": "",
          "title": "",
          "dataControlName": "",
          "dataTest": ""
        }
      },
      {
        "action": "click",
        "selector": {
          "role": "input",
          "text": "",
          "ariaLabel": "",
          "title": "",
          "dataControlName": "",
          "dataTest": ""
        }
      },
      {
        "action": "click",
        "selector": {
          "role": "button",
          "text": "Continue",
          "ariaLabel": "",
          "title": "",
          "dataControlName": "",
          "dataTest": ""
        }
      }
    ],
    "scope": "page",
    "priority": 999,
    "order": 999,
    "owner_user_id": "c1d707fd-3cee-4ad4-a20d-3ba4eda2258e",
    "checkpoints": [
      {
        "after_step": 7,
        "name": "send_for_24_connects",
        "expect": {},
        "retry_budget": 2
      },
      {
        "after_step": 9,
        "name": "continue",
        "expect": {},
        "retry_budget": 2
      }
    ]
  }
}
```
