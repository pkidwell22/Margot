# Active Surfaces Inventory

## Product Surfaces

- desktop/web chat
- iOS chat
- scheduled tasks
- skills library and skill injection
- Google Workspace integrations
- Light Research
- Deep Research V2
- trace/reasoning UI
- media generation (image, video, TTS)

## Backend System Surfaces

- chat coordinator runtime
- model catalog and provider adapters
- context laundering
- trace emission and learning telemetry
- Google direct runtime
- scheduled task executor
- memory services
- browser and recording routes

## Frontend System Surfaces

- parts-first chat rendering on desktop/web
- native trace feed on iOS
- conversation history and persistence
- model/reasoning/provider selection surfaces
- scheduled task controls

## Clearly Active Canonical Areas

- `margot-backend/app/routers/chat.py`
- `margot-backend/app/services/models/`
- `margot-backend/app/services/context_launderer.py`
- `margot-backend/app/services/google_cloud/`
- `margot-backend/app/workers/task_executor.py`
- `margot-ui/src/hooks/useChat.ts`
- `margot-ui/src/hooks/useTrace.ts`
- `IOS-APP/Margot/ViewModels/ChatViewModel.swift`

## Compatibility / Legacy Areas To Label Carefully

- `margot-backend/app/services/tool_summarizer.py`
- `margot-backend/app/routers/specialized_research.py`
- `margot-backend/app/services/deep_research/`
- compatibility hydration paths in `margot-ui/src/utils/legacyAdapter.ts`
- any old docs that still assume `default-user` or older Google runtime behavior

## Current Documentation Priorities

1. backend runtime map
2. client-surface map
3. Google Workspace and Docs architecture
4. local-dev runbook
5. stabilization and optimization backlog
