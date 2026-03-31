# Active Surfaces Inventory

## Product Surfaces

- desktop/web chat
- iOS chat
- scheduled tasks
- skills library and skill injection — documented in `architecture/skills-and-generated-skills.md`
- Google Workspace integrations — documented in `architecture/google-workspace-and-docs.md`
- Light Research — documented in `architecture/research-runtimes.md`
- Deep Research V2 — documented in `architecture/research-runtimes.md`
- trace/reasoning UI — documented in `architecture/trace-and-reasoning.md`
- media generation (image, video, TTS) — documented in `architecture/media-generation.md`
- file uploads — documented in `architecture/uploads-and-files.md`
- notifications (WS + APNs) — documented in `architecture/auth-connections-and-notifications.md`

## Backend System Surfaces

- chat coordinator runtime — documented in `architecture/backend-runtime.md`
- model catalog and provider adapters — documented in `architecture/model-catalog-and-settings.md`
- context laundering — documented in `architecture/context-laundering.md`
- trace emission and learning telemetry — documented in `architecture/trace-and-reasoning.md`
- Google direct runtime — documented in `architecture/google-workspace-and-docs.md`
- scheduled task executor — documented in `architecture/scheduled-task-lifecycle.md`
- memory services — documented in `architecture/memory-system.md`
- browser automation plus recording compatibility routes — documented in `architecture/browser-and-recording.md`
- auth and Google connections — documented in `architecture/auth-connections-and-notifications.md`
- notification orchestration — documented in `architecture/auth-connections-and-notifications.md`

## Frontend System Surfaces

- parts-first chat rendering on desktop/web — documented in `architecture/trace-and-reasoning.md`
- native trace feed on iOS — documented in `architecture/trace-and-reasoning.md`
- conversation history and persistence — documented in `architecture/conversations-and-persistence.md`
- model/reasoning/provider selection surfaces — documented in `architecture/model-catalog-and-settings.md`
- scheduled task controls
- skills library and injection debugger — documented in `architecture/skills-and-generated-skills.md`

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

- `margot-backend/app/routers/specialized_research.py`
- `margot-backend/app/services/deep_research/`
- `margot-backend/app/routers/auth.py` (legacy single-connection OAuth)
- `margot-backend/app/services/google_oauth.py` (legacy desktop OAuth)
- `notification_queue` table (legacy, superseded by `notification_events`)
- `device_registrations` table (write-only, not used for delivery)
- historical conversation messages may still rely on `metadata.trace` fallback when `metadata.parts` is absent
- any old docs that still assume `default-user` or older Google runtime behavior

## Documentation Coverage Status

### Architecture + Operations

- backend runtime
- client surfaces
- conversations and persistence
- browser and recording
- Google Workspace
- memory system
- scheduled tasks
- auth, connections, and notifications

### Architecture Only

- skills and generated skills — ops covered by skill debug endpoints
- research runtimes — ops gotchas in architecture doc
- uploads and files — self-contained, no complex ops
- media generation — API key config is main ops concern
- model catalog and settings — read-only catalog, no ops procedures
- trace and reasoning — ops covered by trace components and backfill tooling
- context laundering — ops covered by `/admin/launderer-stats` endpoint
