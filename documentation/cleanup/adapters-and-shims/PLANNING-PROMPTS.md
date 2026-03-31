# Claude Planning Prompts

Use these prompts when you want Claude to produce implementation plans for the adapter/shim cleanup tickets before code changes begin.

## Next Ticket Prompt: SHIM-001 Post-SHIM-002 Audit

```text
You are planning the next cleanup ticket for the Margot codebase.

Repo root:
/Users/user/Projects/Margot/margot

Primary ticket:
documentation/cleanup/adapters-and-shims/SHIM-001-adapter-and-shim-audit.md

Recent completed ticket:
documentation/cleanup/adapters-and-shims/SHIM-002-retire-tool-summarizer-wrapper.md

Your job is to turn SHIM-001 into the authoritative adapter/shim decision document for the repo. Do not implement cleanup code yet.

Context:
- SHIM-002 is complete; `tool_summarizer.py` has been removed
- the next step is not broad refactoring yet; it is a complete audit that decides what should be kept, replaced, or deleted
- the project wants to eliminate accidental internal compatibility layers
- the project does NOT want to remove legitimate external/provider/platform boundary adapters
- later tickets like SHIM-003, TRACE-001, and CONV-001 should depend on this audit rather than duplicate it

What you should do:
1. perform a repo-wide audit for adapters, wrappers, shims, compatibility translators, legacy hydration helpers, route shims, and startup/reload wrappers
2. cover backend, web, iOS, Google Workspace surfaces, browser surfaces, routes, and initialization layers
3. classify every meaningful item as:
   - keep
   - replace
   - delete
4. for each `replace` or `delete`, identify the canonical contract/path that should win
5. explicitly call out items that require evidence before deletion, such as deprecated routes that may still have clients
6. identify which items are blocked by TRACE-001, CONV-001, ARC-002, or iOS follow-up work
7. turn the result into a prioritized implementation sequence for future cleanup tickets

Important guardrails:
- do not recommend removing exact Workspace payload preservation
- do not recommend deleting external provider adapters that normalize third-party APIs
- do not recommend collapsing web/iOS differences unless the contract can truly unify
- do not recommend deleting deprecated routes without proof of no active consumers
- optimize for architectural clarity without reducing output quality or verification safety

Please return your final answer in this structure:

1. Executive summary
2. Audit methodology
3. Repo-wide audit table with columns:
   - file
   - subsystem
   - shim/adapter category
   - current purpose
   - keep/replace/delete
   - rationale
   - required evidence
   - blocking dependency
4. Highest-priority cleanup targets
5. Items that are safe to act on immediately
6. Items that need contract work first
7. Risks and guardrails
8. Recommended execution order after SHIM-002
9. Proposed updates to documentation/cleanup/adapters-and-shims/SHIM-001-adapter-and-shim-audit.md

Be concrete. Do not give a short shortlist. This needs to be the authoritative audit for future cleanup work.
```

## SHIM-001 Planning Prompt

```text
You are planning a cleanup/refactor task for the Margot codebase.

Repo root:
/Users/user/Projects/Margot/margot

Ticket:
documentation/cleanup/adapters-and-shims/SHIM-001-adapter-and-shim-audit.md

Your job is to create a thorough planning document for SHIM-001 only. Do not implement code yet.

Goal:
- create a full inventory of adapters, wrappers, shims, and compatibility translators
- classify each one as keep, replace, or delete
- distinguish necessary external boundary adapters from accidental internal compatibility layers

Important context:
- this project wants to reduce internal shims and compatibility wrappers
- we do NOT want to remove legitimate external/provider/platform boundary adapters just because they are called adapters
- current known candidates include:
  - margot-backend/app/services/tool_summarizer.py
  - margot-ui/src/utils/legacyAdapter.ts
  - margot-ui/src/utils/hydrateTraceEntries.ts
  - deprecated route shims in margot-backend/app/routers/chat.py
  - Google MCP-adjacent compatibility ownership surfaces
- current cleanup docs live in documentation/cleanup/
- current architecture docs live in documentation/architecture/
- current runbooks live in documentation/operations/

What I want from you:
1. identify all likely adapter/shim/compatibility layers across backend, web, and iOS
2. produce a file-by-file audit table
3. classify each item as:
   - keep
   - replace
   - delete
4. explain why each item exists today
5. identify the canonical contract/path that should replace any internal compatibility layer
6. group the findings by cleanup priority
7. identify dependencies between SHIM-001, SHIM-002, SHIM-003, TRACE-001, and CONV-001

Please return your final answer in this structure:

1. Executive summary
2. Audit methodology
3. Audit table with columns:
   - file
   - subsystem
   - adapter/shim type
   - current purpose
   - keep/replace/delete
   - rationale
   - blocking dependency
4. Highest-priority removals/replacements
5. Risks and guardrails
6. Recommended implementation order
7. Proposed updates to documentation/cleanup/adapters-and-shims/SHIM-001-adapter-and-shim-audit.md

Guardrails:
- do not recommend removing exact Workspace payload preservation
- do not recommend deleting external provider adapters that normalize third-party APIs
- do not recommend collapsing platform differences between web and iOS unless the contract can truly be unified cleanly
- optimize for architectural clarity and maintainability without sacrificing result quality
```

## SHIM-002 Planning Prompt

```text
You are planning a cleanup/refactor task for the Margot codebase.

Repo root:
/Users/user/Projects/Margot/margot

Ticket:
documentation/cleanup/adapters-and-shims/SHIM-002-retire-tool-summarizer-wrapper.md

Your job is to create a detailed implementation plan for SHIM-002 only. Do not implement code yet.

Goal:
- remove tool_summarizer.py as an architectural compatibility wrapper
- make context_launderer.py the only canonical tool-result shaping path
- preserve any real behavior that still matters, but remove duplicate architecture and confusion

Important context:
- tool_summarizer.py is already treated as a compatibility shim in docs
- the canonical service is margot-backend/app/services/context_launderer.py
- relevant runtime areas include chat, scheduled tasks, Deep Research V2, and any other tool-result reinjection paths
- exact-preservation behavior for Docs/Slides/Sheets must remain intact
- already_processed behavior for Deep Research V2 must remain intact

What I want from you:
1. find all imports, wrappers, helper calls, and indirect dependencies involving tool_summarizer.py
2. identify whether tool_summarizer.py still contains any behavior not already captured cleanly in context_launderer.py
3. propose the cleanest migration path to direct launderer usage
4. describe what should be deleted, inlined, moved, or left temporarily as a stub
5. identify test coverage that should be added or updated
6. identify rollout risks, especially around trace metadata and result shaping behavior

Please return your final answer in this structure:

1. Executive summary
2. Current-state map
3. Call-site inventory
4. Behavior-diff analysis between tool_summarizer and context_launderer
5. Proposed target architecture
6. Step-by-step implementation plan
7. Required test plan
8. Risks and guardrails
9. Proposed updates to documentation/cleanup/adapters-and-shims/SHIM-002-retire-tool-summarizer-wrapper.md

Guardrails:
- do not weaken exact preservation for Docs/Slides/Sheets
- do not regress Deep Research V2 already_processed behavior
- do not create a new wrapper with a different name that preserves the same architectural duplication
- prefer direct contracts over new compatibility layers
```

## SHIM-003 Planning Prompt

```text
You are planning a cleanup/refactor task for the Margot codebase.

Repo root:
/Users/user/Projects/Margot/margot

Ticket:
documentation/cleanup/adapters-and-shims/SHIM-003-web-trace-hydration-adapter-removal.md

Related tickets:
- documentation/cleanup/trace-and-conversations/TRACE-001-unify-live-and-persisted-trace-contract.md
- documentation/cleanup/trace-and-conversations/CONV-001-conversation-persistence-contract-cleanup.md

Your job is to create a detailed implementation plan for SHIM-003 only. Do not implement code yet.

Goal:
- reduce or remove web trace hydration adapters that exist because live traces and persisted traces have different shapes
- move toward a more direct persisted trace contract
- preserve the current high-quality live trace UX while making reload behavior simpler and cleaner

Important context:
- known web compatibility layers include:
  - margot-ui/src/utils/hydrateTraceEntries.ts
  - margot-ui/src/utils/legacyAdapter.ts
- relevant backend trace sources include:
  - margot-backend/app/services/trace.py
  - margot-backend/app/routers/chat.py
- relevant web trace/runtime files include:
  - margot-ui/src/hooks/useTrace.ts
  - margot-ui/src/components/trace/
- iOS has its own trace models and should be considered when proposing the target contract

What I want from you:
1. map the current live trace shape vs persisted trace shape vs hydrated web trace shape
2. identify exactly what each web adapter layer is compensating for
3. propose a target persisted trace contract that reduces adapter logic
4. identify the minimum backend changes needed to support that target contract
5. explain the migration path for web and any implications for iOS
6. identify where intentional differences between live and reloaded traces should remain
7. propose test coverage for live, persisted, and reloaded trace parity

Please return your final answer in this structure:

1. Executive summary
2. Current trace-shape comparison
3. Adapter responsibility breakdown
4. Proposed target persisted contract
5. Backend changes required
6. Web changes required
7. iOS impact notes
8. Test/verification plan
9. Risks and guardrails
10. Proposed updates to documentation/cleanup/adapters-and-shims/SHIM-003-web-trace-hydration-adapter-removal.md

Guardrails:
- do not degrade the live trace UX to make persistence easier
- do not introduce a new compatibility adapter unless there is a clearly defined temporary migration reason
- prefer fixing the persisted contract over piling on more hydration logic
- keep the plan focused on efficiency, clarity, and output quality together
```
