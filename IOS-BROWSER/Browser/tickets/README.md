# Browser Agent v2 - Implementation Tickets

## Overview
This ticket series defines a production-grade browser agent architecture with a planner/executor/verification loop, model routing, and skill packs for LinkedIn and Google Drive. The goal is to be reliable enough for enterprise-grade workflows and to support API-first audits (PageSpeed/GA4) followed by browser-based spreadsheet updates.

## Recommended Architecture
Replace the current single-loop LLM approach with a structured state machine:
1. Planner builds a short plan with explicit success criteria.
2. Executor performs one action at a time with retries and budgets.
3. Verifier checks objective success conditions and records telemetry.
4. Skill packs provide domain selectors, flows, and guardrails.

This keeps the LLM in the loop without allowing it to free-run in a brittle observe-act loop.

## Landmine Mitigations (Applied)
1. Skills schema alignment: Browser skills must align with the existing Skills V2 frontmatter in `margot-backend/skills`. Browser-only fields should live under a namespaced `browser:` section to avoid incompatible systems.
2. Skills decision locked: Browser skills will reuse Skills V2 directly; no parallel browser-only schema.
2. Confirmation gates: Executor must expose a clear pause/resume protocol to prevent deadlocks. Gates return a `PendingConfirmation` payload and resume only when UI/API replies.
3. Verification robustness: Verifier must use multiple signals (URL, element presence, modal state, stable markers) with tolerance for dynamic pages.
4. Telemetry PII: Traces must redact PII by default, use retention policies, and allow opt-in full snapshots.
5. Test realism: LinkedIn/Drive tests require dedicated test accounts or fixtures. Headless mode is best-effort only.

## Phases

### Phase 1: Foundation
- BROWSER-001 Architecture and core types
- BROWSER-002 Tool adapter layer
- BROWSER-003 Planner service
- BROWSER-004 Executor loop
- BROWSER-005 Verification engine
- BROWSER-006 Telemetry and trace logs

### Phase 2: Models and Guardrails
- BROWSER-007 Model routing policy
- BROWSER-008 Safety and confirmation gates

### Phase 3: Skills
- BROWSER-009 Skill spec v2 and loader
- BROWSER-010 LinkedIn skill pack
- BROWSER-011 Google Drive and Sheets skill pack

### Phase 4: API + Browser Workflows
- BROWSER-012 API-first audits and spreadsheet updates

### Phase 5: Testing and Benchmarks
- BROWSER-013 Test harness and reliability metrics

### Phase 6: Deterministic Recording Expansion
- BROWSER-014 Recording stability and tab attachment
- BROWSER-015 Tab list index alignment
- BROWSER-016 Tab source consistency fixes
- BROWSER-017 Google Sheets Teach Margot skill
- BROWSER-018 Generalized recorded flow selection
- BROWSER-019 Google Sheets placeholders
- BROWSER-020 Recorded flow chaining and regression matrix

## Dependency Graph

```
BROWSER-001
  -> BROWSER-002
  -> BROWSER-003
  -> BROWSER-004
  -> BROWSER-005
  -> BROWSER-006

BROWSER-003 -> BROWSER-007
BROWSER-004 -> BROWSER-007
BROWSER-005 -> BROWSER-007

BROWSER-001 -> BROWSER-009 -> BROWSER-010
BROWSER-001 -> BROWSER-009 -> BROWSER-011

BROWSER-010 -> BROWSER-012
BROWSER-011 -> BROWSER-012

BROWSER-006 -> BROWSER-013
BROWSER-012 -> BROWSER-013

BROWSER-014 -> BROWSER-015 -> BROWSER-016

BROWSER-018 -> BROWSER-017
BROWSER-019 -> BROWSER-017
BROWSER-020 -> BROWSER-017

BROWSER-018 -> BROWSER-020
```

## Tickets Summary

| Ticket | Title | Priority | Effort | Dependencies |
|--------|-------|----------|--------|--------------|
| BROWSER-001 | Architecture and Core Types | P0 | 2-3h | - |
| BROWSER-002 | Tool Adapter Layer | P0 | 2-3h | BROWSER-001 |
| BROWSER-003 | Planner Service | P0 | 3-4h | BROWSER-001 |
| BROWSER-004 | Executor Loop | P0 | 3-4h | BROWSER-001, BROWSER-002 |
| BROWSER-005 | Verification Engine | P0 | 2-3h | BROWSER-001, BROWSER-002 |
| BROWSER-006 | Telemetry and Trace Logs | P1 | 2h | BROWSER-001 |
| BROWSER-007 | Model Routing Policy | P1 | 2h | BROWSER-003, BROWSER-004, BROWSER-005 |
| BROWSER-008 | Safety and Confirmation Gates | P1 | 1-2h | BROWSER-004, BROWSER-005 |
| BROWSER-009 | Skill Spec v2 and Loader | P1 | 3h | BROWSER-001 |
| BROWSER-010 | LinkedIn Skill Pack | P1 | 3-4h | BROWSER-009 |
| BROWSER-011 | Google Drive/Sheets Skill Pack | P1 | 3-4h | BROWSER-009 |
| BROWSER-012 | API-first Audits + Spreadsheet Updates | P1 | 3-4h | BROWSER-010, BROWSER-011 |
| BROWSER-013 | Test Harness and Metrics | P2 | 3h | BROWSER-006, BROWSER-012 |
| BROWSER-014 | Recording Stability and Tab Attachment | P1 | 2-3h | - |
| BROWSER-015 | Tab List Index Alignment | P1 | 1-2h | BROWSER-014 |
| BROWSER-016 | Tab Source Consistency Fixes | P1 | 1-2h | BROWSER-015 |
| BROWSER-018 | Generalized Recorded Flow Selection | P1 | 3-4h | - |
| BROWSER-019 | Google Sheets Placeholder Resolution | P1 | 2-3h | - |
| BROWSER-020 | Recorded Flow Chaining and Regression Matrix | P1 | 3-4h | BROWSER-018 |
| BROWSER-017 | Google Sheets Teach Margot Skill | P1 | 2-3h | BROWSER-018, BROWSER-019, BROWSER-020 |

## Success Criteria
1. Browser tasks complete with deterministic step budgets and verifiable success checks.
2. LinkedIn job workflows and Google Drive updates execute reliably with skill guidance.
3. PageSpeed and GA4 audits run via API, and results can be written to Sheets via browser control.
4. Traces provide enough data to debug failures and tune skills/models.
