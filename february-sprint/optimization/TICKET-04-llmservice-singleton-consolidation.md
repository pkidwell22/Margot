# TICKET-04: LLMService Singleton Consolidation

**Priority**: Medium  
**Effort**: 60 minutes  
**Risk**: Low  
**Status**: Ready for Implementation

---

## Overview

Consolidate LLM client usage on shared singleton to reduce duplicated client objects and connection pools.

---

## Problem Evidence

Direct `LLMService()` construction appears in several services:

- `margot-backend/app/services/conversation_service.py`
- `margot-backend/app/services/memory/extractor.py`
- `margot-backend/app/services/light_research/orchestrator_v2.py`
- `margot-backend/app/services/coding_agent.py`

This duplicates OpenRouter client instances in-process.

---

## Required Changes

1. Use `get_llm_service()` by default in service constructors.
2. Preserve dependency injection option for tests (allow explicit `llm_service` arg).
3. Avoid behavior changes to model selection or request params.
4. Add lightweight startup debug log showing singleton usage path.

---

## Acceptance Criteria

- [ ] Production code paths default to shared LLM service singleton.
- [ ] Existing tests can still inject mock/custom service instances.
- [ ] No API behavior changes.
- [ ] No model quality/capability regressions.

---

## Validation

- Execute existing unit/integration tests touching conversation title generation, memory extraction, coding agent, and light research.
- Confirm no regressions in streaming/non-streaming chat paths.
