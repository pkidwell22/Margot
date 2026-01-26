# Deep Research V3 - Ticket Index

## Overview

This directory contains implementation tickets for evolving Deep Research V2 into a production-grade research system (V3).

**Total Estimated Time:** 22-34 hours across all phases

---

## Phase 0: Preflight (1-2 hours)

Infrastructure alignment to unblock all other tickets. Addresses critical issues identified in code review.

| Ticket | Title | Hours | Status |
|--------|-------|-------|--------|
| [DRV3-000](./DRV3-000-preflight-alignment.md) | Preflight Alignment | 1-2 | 🔴 Not Started |

**Must complete before any other ticket.**

### What DRV3-000 Fixes

| Issue | Resolution |
|-------|------------|
| `submit_report` can bypass min searches | Gate in `_handle_internal_tool` - blocks until 5 searches + criticism |
| Streaming chunks lost with function calling | Document strategy: structured → markdown → synthetic streaming |
| `Finding` vs `StructuredFinding` mismatch | Unified `Finding` with both `source_ids` and `supporting_sources` |
| `CredibilityTier` vs `SourceCredibilityTier` vs `int` | Standardize on `SourceCredibilityTier` enum with converters |
| `CompressedSource` converted to dict | Preserve dataclass instances throughout |
| Source list doesn't update during session | Add `_get_source_list_message()` injection pattern |
| `raw_report` might be empty after V3 | Add `_render_to_markdown()` to always populate |
| No citation instructions in prompt | Update `deep_research_agent.txt` |

---

## Phase 1: Structural Reliability (8-12 hours)

Foundation work to eliminate brittleness and ensure consistent quality.

| Ticket | Title | Hours | Status |
|--------|-------|-------|--------|
| [DRV3-001](./DRV3-001-structured-json-outputs.md) | Structured JSON Outputs for Agent Reports | 3-4 | 🔴 Not Started |
| [DRV3-002](./DRV3-002-source-capture-at-execution.md) | Source Capture at Tool Execution Time | 2-3 | 🔴 Not Started |
| [DRV3-003](./DRV3-003-shared-source-registry.md) | Shared Source Registry with Normalized Citations | 2-3 | 🔴 Not Started |
| [DRV3-004](./DRV3-004-validation-gates.md) | Validation Gates with Repair Passes | 2-3 | 🔴 Not Started |

---

## Phase 2: Research Depth (6-10 hours)

Improvements to research quality and depth.

| Ticket | Title | Hours | Status |
|--------|-------|-------|--------|
| [DRV3-005](./DRV3-005-wire-worker-digests.md) | Wire Up Worker Digests for Round 2 | 1-2 | 🔴 Not Started |
| [DRV3-006](./DRV3-006-source-weighted-synthesis.md) | Source-Weighted Synthesis | 2-3 | 🔴 Not Started |
| [DRV3-007](./DRV3-007-query-refinement.md) | Query Refinement on Poor Initial Results | 2-3 | 🔴 Not Started |
| [DRV3-008](./DRV3-008-source-following.md) | Source Following (Fetch Referenced Docs) | 3-4 | 🔴 Not Started |

---

## Phase 3: Polish & Robustness (Optional, 8-12 hours)

Production hardening - deferred for now as single-user desktop app.

| Ticket | Title | Hours | Status |
|--------|-------|-------|--------|
| DRV3-009 | Persistent Session State (Redis/Postgres) | 3-4 | 📋 Planned |
| DRV3-010 | Per-Research Event Bus | 2-3 | 📋 Planned |
| DRV3-011 | Retry/Backoff for Tool and LLM Calls | 2-3 | 📋 Planned |
| DRV3-012 | Research Quality Metrics and Logging | 2-3 | 📋 Planned |

---

## Dependency Graph

```
DRV3-000 (Preflight) ─────────────────────────────────────┐
    │                                                      │
    ├── Enables: submit_report gate                        │
    ├── Enables: SourceCredibilityTier enum                │
    ├── Enables: Finding with source_ids                   │
    ├── Enables: CompressedSource preservation             │
    ├── Enables: Source list injection                     │
    └── Enables: Markdown rendering                        │
                                                           │
    ▼                                                      │
DRV3-001 (Structured Outputs)                              │
    │   Uses: submit_report stub, _render_to_markdown      │
    │                                                      │
    ▼                                                      │
DRV3-002 (Source Capture)                                  │
    │   Uses: CompressedSource, source list injection      │
    │                                                      │
    ▼                                                      │
DRV3-003 (Source Registry)                                 │
    │   Uses: SourceCredibilityTier                        │
    │                                                      │
    ▼                                                      │
DRV3-006 (Weighted Synthesis)                              │
        Uses: SourceCredibilityTier.weight()               │
                                                           │
DRV3-004 (Validation Gates) ◄──────────────────────────────┤
    │   Uses: Finding.source_ids                           │
    │   (independent, needs 000 only)                      │
    │                                                      │
DRV3-005 (Worker Digests) ◄────────────────────────────────┤
    │   Uses: raw_report (guaranteed by 000)               │
    │   (independent, needs 000 only)                      │
    │                                                      │
DRV3-007 (Query Refinement) ◄──────────────────────────────┘
    │   (independent, needs 000 only)
    │
    ▼
DRV3-008 (Source Following)
        (benefits from 002/003 but can work without)
```

---

## Recommended Execution Order

```
1. DRV3-000 (Preflight)          - 1-2 hrs  - BLOCKER for everything
2. DRV3-005 (Worker Digests)     - 1-2 hrs  - Quick win, already scaffolded
3. DRV3-001 (Structured Outputs) - 3-4 hrs  - Foundation for source work
4. DRV3-002 (Source Capture)     - 2-3 hrs  - Depends on 001
5. DRV3-003 (Source Registry)    - 2-3 hrs  - Depends on 002
6. DRV3-004 (Validation Gates)   - 2-3 hrs  - Can parallel with 002-003
7. DRV3-006 (Weighted Synthesis) - 2-3 hrs  - Depends on 003
8. DRV3-007 (Query Refinement)   - 2-3 hrs  - Independent enhancement
9. DRV3-008 (Source Following)   - 3-4 hrs  - Advanced feature, do last
```

---

## Key Files Modified

| File | Tickets |
|------|---------|
| `models.py` | 000, 001, 002, 003, 004, 006 |
| `researcher_agent.py` | 000, 001, 002, 004, 007, 008 |
| `source_registry.py` (NEW) | 002, 003 |
| `validation.py` (NEW) | 004 |
| `main_orchestrator.py` | 002, 005 |
| `cross_pollination.py` | 005 |
| `synthesis_service.py` | 003, 006 |
| `worker_service.py` | 008 |
| `prompts/deep_research_agent.txt` | 000 |

---

## Success Metrics

| Metric | Current (V2) | Target (V3) |
|--------|--------------|-------------|
| Source extraction accuracy | ~70% (regex) | 99%+ (structured) |
| Citation consistency | Variable | 100% normalized |
| Minimum search enforcement | Prompt-guided | Code-enforced (gated) |
| Cross-pollination cost | ~$0.008 | ~$0.002 (75% reduction) |
| Source credibility in synthesis | Not weighted | Tier-weighted |
| Primary source fetching | None | Up to 5 per research |
| Report streaming | Native markdown | Synthetic from structured |

---

## Critical Decisions Made

### 1. Streaming Strategy
Function calling returns all-at-once. To maintain frontend compatibility:
- Agent submits structured JSON via `submit_report`
- We render to markdown via `_render_to_markdown()`
- We emit synthetic `deep_v2_agent_report_chunk` events
- `raw_report` always populated for worker digests

### 2. Finding Model
Single unified `Finding` with both:
- `source_ids: List[int]` - V3 registry IDs
- `supporting_sources: List[str]` - V2 URLs (populated from registry for backward compat)

### 3. Tier Representation
`SourceCredibilityTier` enum is canonical. Accepts int/string input via validators. Outputs int via `.to_int()` for API backward compatibility.

### 4. Submit Report Gating
`submit_report` blocked until:
- Minimum 5 searches completed
- At least 1 criticism/counterargument search done

---

## Legend

- 🔴 Not Started
- 🟡 In Progress
- 🟢 Complete
- 📋 Planned (no ticket yet)
