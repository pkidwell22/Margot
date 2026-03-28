# Margot Agent Architecture

> Legacy note: this file is no longer the system of record for project architecture.
> It is retained as a historical/compatibility reference and may contain stale paths,
> outdated counts, or superseded runtime assumptions. Use `agents.md`, `README.md`,
> and the docs under `documentation/` for current guidance.

> Current replacements:
> - `documentation/architecture/backend-runtime.md`
> - `documentation/architecture/client-surfaces.md`
> - `documentation/architecture/google-workspace-and-docs.md`
> - `documentation/architecture/memory-system.md`

Margot is an AI desktop assistant with multi-agent architecture and a Mem0-inspired four-layer memory system achieving 26% accuracy improvement over baseline.

A more detailed overview of the system architecture can be found here: /Users/user/Projects/Margot/margot/agents.md
## System Overview

**Coordinator Agent** (Grok 4.1 Fast, 2M token context) orchestrates all operations via ReAct loop, routing queries to 132+ tools across Google Cloud (68), GitHub (26), Desktop Commander (21), and specialized services. Memory Manager provides context from four memory layers. Active specialized systems now focus on browser automation, research, and media generation; the former Freya coding subagent is deprecated and removed from runtime.

---

## Core Agents

### Coordinator Agent

**Model**: `x-ai/grok-4.1-fast` via OpenRouter

**Specifications**:
- Context window: 2,000,000 tokens (virtually unlimited conversations)
- Pricing: $0.30/M input, $0.60/M output
- Max output tokens: 4096
- Temperature: 0.3 (optimized for tool calling)
- Max tool iterations: 15 (prevents loops while allowing complex workflows)
- Prompt caching: 5-minute TTL

**Key Responsibilities**:
- Route user queries to appropriate tools and services
- Execute ReAct loop for multi-step reasoning and tool use
- Assemble context from all memory layers
- Maintain conversation flow and coherence
- Handle tool calling with automatic retry logic

**Prompt Engineering**: Loaded from `margot-backend/prompts/coordinator.txt` with detailed instructions for tool selection, conversation history utilization, default property handling, and calculation synthesis.

**Decision Priority**:
1. Analytics/traffic queries → Google Cloud tools
2. GitHub/repository queries → GitHub MCP tools
3. File write/create operations → Desktop Commander
4. File paths mentioned → Desktop Commander
5. "my files/code/project" → Desktop Commander
6. Current info (2024+) → Web Search
7. General knowledge → Direct answer

**Parallel Tool Calling** (Implemented):
- Independent tools execute concurrently via `asyncio.gather()`
- Dependency detection prevents conflicts (e.g., write/read on same file)
- 30-50% reduction in API calls for multi-tool queries
- GitHub tools execute sequentially (stdio connection limitations)

---

## Memory System

**Architecture**: Mem0-inspired four-layer memory system with 26% accuracy improvement and 90% token cost reduction over baseline.

### Memory Manager

Orchestrates all memory layers with configurable similarity thresholds:
- Semantic threshold: 0.7
- Episodic threshold: 0.6
- Procedural threshold: 0.5

**Core Methods**:
- `get_context()` - Assemble context from all layers (<150ms target)
- `format_context_for_llm()` - Structured markdown with optional metadata
- `create_conversation()` - Create new conversation sessions
- `add_message()` - Add messages with auto-updating metadata
- `get_memory_stats()` - Get statistics for user
- `extract_and_store_memories()` - LLM-based extraction from conversations
- `process_conversation()` - Background task wrapper

**MemoryExtractor** (LLM-powered using Grok 4.1 Fast):
- `extract_semantic_memories()` - Facts, preferences, context, entities
- `create_episodic_summary()` - Conversation summaries with importance scoring
- `identify_workflow_patterns()` - Detect repeatable workflows from tool usage

### Memory Layers

#### 1. Short-Term Memory
- **Purpose**: Working memory for current conversation
- **Storage**: PostgreSQL (conversations + messages tables)
- **Retention**: Until conversation ends
- **Schema**: Conversations (id, user_id, title, preview_text, message_count, token_count, is_pinned, last_message_at) + Messages (role, content, metadata, tool_calls, tool_results)
- **Auto-Updates**: Database trigger updates message_count, last_message_at on insert

#### 2. Semantic Memory
- **Purpose**: Long-term storage of facts, preferences, entities
- **Storage**: PostgreSQL with pgvector embeddings
- **Key Features**: Vector similarity search, automatic entity extraction, relationship detection, topic tracking, contradiction resolution
- **Embedding Model**: `text-embedding-3-small` (1536 dimensions)
- **Schema**: id, user_id, content, embedding, memory_type, confidence, importance, source_conversation_id, timestamps

#### 3. Episodic Memory
- **Purpose**: Summarized conversation history
- **Storage**: PostgreSQL with pgvector embeddings
- **Key Features**: Conversation summaries, importance scoring (0-1), topic tags, mood assessment, key insights
- **Schema**: id, user_id, conversation_id, summary, topics, importance_score, embedding, timestamps

#### 4. Procedural Memory
- **Purpose**: Learned workflows and patterns
- **Storage**: PostgreSQL with JSON pattern storage
- **Key Features**: Tool usage sequences, execution frequency tracking, success rate monitoring, automatic pattern detection
- **Schema**: id, user_id, pattern_name, tool_sequence (JSON), description, trigger_conditions, execution_count, success_rate, timestamps

---

## Tool Services

### 1. Web Search (Firecrawl)
- **API**: Firecrawl with 20,000 credits available
- **Features**: Web scraping, search, content extraction
- **Location**: `services/firecrawl_service.py`

### 2. Knowledge Sources (Deep Research)
Specialized APIs beyond web search:
- **arXiv** - Academic papers (physics, math, CS, biology)
- **PubMed** - Medical/biomedical literature
- **Wikipedia** - General encyclopedia
- **Stack Exchange** - Technical Q&A
- **Location**: `services/knowledge_services.py`

### 3. Desktop Commander MCP (21 tools)
File system and terminal operations:
- `read_file`, `write_file`, `edit_block` - File operations
- `list_directory`, `search_files`, `get_file_info` - File discovery
- `start_process`, `interact_with_process`, `read_process_output` - Terminal
- `start_search`, `get_more_search_results`, `stop_search` - Async search

### 4. GitHub MCP (26 tools)
Repository management:
- `search_repositories`, `get_file_contents`, `push_files` - Repo operations
- `list_commits`, `list_branches`, `create_branch` - Version control
- `search_issues`, `create_issue`, `update_issue` - Issue tracking
- `list_pull_requests`, `create_pull_request`, `merge_pull_request` - PRs
- `fork_repository`, `search_code`, `search_users` - Discovery

### 5. Google Cloud MCP (68 tools)

#### Multi-Connection Architecture
Two OAuth connections via `google_cloud_config.py`:

| Connection | Account | Properties |
|------------|---------|------------|
| **Mountain Meadow** | Primary productivity | GA4: 388485174, GSC, Gmail, Drive, Sheets |
| **Gate Depot** | Marketing analytics | GA4: [CLIENT_PROPERTY_ID] (Gate Depot), 346108691 (Light Exports), GMC |

**Default Resolution**: Gate Depot GA4 ([CLIENT_PROPERTY_ID]) for analytics queries without explicit property.

#### OAuth Connection Reestablishment

**When to Reestablish**: When OAuth tokens expire or authentication fails (typically every 7 days if unused).

**Critical Details**:
- **User ID**: `c1d707fd-3cee-4ad4-a20d-3ba4eda2258e` (from `margot-ui/src/utils/userManager.ts`)
- **Backend must be running**: `localhost:8000`
- **Browser will auto-open**: You must complete authentication in the browser for each connection
- **Timeout**: 120 seconds per connection - complete auth before timeout

**Step-by-Step Process**:

1. **Delete all expired connections**:
```bash
cd ~/Projects/Margot/margot/margot-backend
./venv/bin/python -c "
import asyncio
from app.database import get_db_session
from sqlalchemy import text

async def delete():
    async with get_db_session() as db:
        result = await db.execute(
            text('DELETE FROM google_cloud_connections WHERE user_id = :user_id'),
            {'user_id': 'c1d707fd-3cee-4ad4-a20d-3ba4eda2258e'}
        )
        await db.commit()
        print(f'Deleted {result.rowcount} connections')

asyncio.run(delete())
"
```

2. **Reestablish Mountain Meadow (productivity)**:
```bash
curl -X POST "http://localhost:8000/api/google-cloud/connections/oauth/start?user_id=c1d707fd-3cee-4ad4-a20d-3ba4eda2258e" \
  -H "Content-Type: application/json" \
  -d '{
    "connection_name": "Mountain Meadow Gmail",
    "connection_type": "productivity",
    "use_secondary_client": true
  }'
```
**Browser opens** → Sign in with `[REDACTED_EMAIL]` → Grant permissions → Returns success JSON

3. **Reestablish Gate Depot (marketing)**:
```bash
curl -X POST "http://localhost:8000/api/google-cloud/connections/oauth/start?user_id=c1d707fd-3cee-4ad4-a20d-3ba4eda2258e" \
  -H "Content-Type: application/json" \
  -d '{
    "connection_name": "Gate Depot Marketing",
    "connection_type": "marketing",
    "use_secondary_client": false
  }'
```
**Browser opens** → Sign in with `[REDACTED_EMAIL]` → Grant permissions → Returns success JSON

4. **Verify both connections are active**:
```bash
curl -X GET "http://localhost:8000/api/google-cloud/connections?user_id=c1d707fd-3cee-4ad4-a20d-3ba4eda2258e" | python3 -m json.tool
```

**Expected Output**:
```json
{
  "connections": [
    {
      "name": "Mountain Meadow Gmail",
      "connection_type": "productivity",
      "google_email": "[REDACTED_EMAIL]",
      "is_active": true,
      "is_default": true,
      "scopes": [12 scopes including gmail, drive, sheets, calendar]
    },
    {
      "name": "Gate Depot Marketing",
      "connection_type": "marketing",
      "google_email": "[REDACTED_EMAIL]",
      "is_active": true,
      "is_default": false,
      "scopes": [6 scopes including analytics, search console, merchant center]
    }
  ]
}
```

**Troubleshooting**:
- **"OAuth flow failed or timed out"**: Browser didn't complete auth in 120 seconds - run the curl command again
- **"duplicate key" error**: Connections already exist - run step 1 to delete them first
- **Browser doesn't open**: Check backend is running on `localhost:8000`
- **Wrong user_id**: Frontend uses UUID `c1d707fd-3cee-4ad4-a20d-3ba4eda2258e`, NOT "patrick" or "default-user"

**Client Secret Paths**:
- Productivity (Mountain Meadow): `/Users/user/Projects/Margot/margot/secrets/productivity.json`
- Marketing (Gate Depot): `/Users/user/Projects/Margot/margot/secrets/marketing/marketing.json`

**Files to Reference**:
- Backend OAuth service: `app/services/google_cloud/oauth_service.py`
- Connection manager: `app/services/google_cloud/connection_manager.py`
- Frontend user ID: `margot-ui/src/utils/userManager.ts` (PRIMARY_USER_ID constant)

#### GA4 Tools (Google Analytics 4)
- `run_report` - Custom reports with dimensions, metrics, filters
- `run_realtime_report` - Live visitor data
- `get_property_details` - Property configuration
- `list_key_events`, `list_conversion_events` - Event tracking
- `list_data_streams`, `list_custom_dimensions` - Setup info
- `report_top_pages`, `report_revenue_by_channel`, `report_landing_pages_vs_conversions` - Pre-built reports

#### GSC Tools (Google Search Console)
- `gsc_search_analytics_query` - Search performance data
- `top_queries`, `top_pages`, `queries_for_page` - SEO analysis
- `country_device_matrix` - Geographic/device breakdown
- `gsc_sitemaps_list`, `gsc_sites_list` - Site management

#### GMC Tools (Google Merchant Center)
- `gmc_products_list`, `gmc_products_get`, `products_find` - Product catalog
- `gmc_accounts_issues_list`, `report_issues_last_30d` - Issue tracking
- `product_status`, `product_status_aggregate`, `account_status` - Health monitoring

### 6. Gmail Tools
- `gmail_send` - Send emails with optional HTML/attachments
- `gmail_search` - Search inbox with query syntax
- `gmail_read` - Read message content
- `gmail_draft` - Create drafts
- `gmail_get_or_create_labels`, `gmail_add_labels`, `gmail_remove_labels` - Organization

### 7. Google Drive Tools
- `google_drive_search` - Search files with Drive query syntax
- `google_drive_fetch` - Fetch document content by ID
- Supports: Google Docs, Sheets, PDFs, images

### 8. Google Sheets Tools
- `sheets_get_values` - Read cell ranges
- `sheets_update_values` - Write to cells
- `sheets_append_values` - Append rows
- `sheets_create_spreadsheet` - Create new sheets
- `sheets_batch_update` - Multiple operations

### 9. Google Calendar Tools
- `calendar_list_events` - Get events with date filtering
- `calendar_create_event` - Create events with attendees
- `calendar_update_event` - Modify existing events
- `calendar_delete_event` - Remove events
- `calendar_list_calendars` - Available calendars

### 10. ElevenLabs TTS
- **Model**: eleven_multilingual_v2
- **Features**: Text-to-speech, multiple voices, streaming
- **Location**: `services/tts_service.py`

### 11. Nano Banana Pro (Image Generation)
- **Model**: FLUX.1-dev via Replicate
- **Features**: Text-to-image, multiple aspect ratios, prompt enhancement
- **Resolutions**: 512x512 to 1440x1440
- **Output**: PNG format, saved to `generated_images/`

### 12. Deprecated Coding Subagent
- Freya and its related coding runtime were removed from active product surfaces in March 2026.
- Historical planning and implementation records remain in deprecated ticket docs under `claude_tickets/coding-subagent/`.

### 13. Veo 3.1 Video Generation
- **Model**: Google Veo 3.1 via Vertex AI
- **Features**: Text-to-video, 6-30 second clips
- **Resolutions**: 720p, 1080p
- **Location**: `services/veo_service.py`

---

## Research Tiers

### Standard Chat
Single LLM response from Coordinator (Grok 4.1 Fast) for quick answers and simple queries.

### Light Research
Four-perspective parallel research with specialized roles:
- **Technical Expert** (Gemini Flash) - Technical depth and implementation
- **Analytical Researcher** (GPT-4.1-mini) - Data analysis and patterns
- **Critical Reviewer** (DeepSeek) - Skeptical analysis and counterpoints
- **Domain Specialist** (Claude Haiku) - Domain-specific expertise

Executes in parallel, synthesizes perspectives into unified response.

### Deep Research V2
Premium multi-agent research system:
1. **Four Independent Researchers** - Parallel exploration of different angles
2. **Cross-Pollination** - Researchers share findings, identify gaps
3. **Deep Dives** - Follow-up on promising threads
4. **Meta-Analysis** - Synthesis of all findings

**Cost Optimization**: Worker pattern achieves 70-85% token reduction via streaming workers.
**Location**: `services/deep_research_service.py`

---

## ReAct Loop Architecture

**Pattern**: Reason → Act → Observe → Repeat

**Implementation** (`services/llm_service.py`):
1. Format messages with system prompt and memory context
2. Call LLM with `tool_choice: "auto"`
3. If tool calls present:
   - Execute via `tool_executor.execute()` (parallel or sequential)
   - Append tool results to messages
   - Loop with `tool_choice: "auto"` (not "none")
4. Repeat until no tool calls or max iterations (15)

**Tool Execution**: Meta-router (`services/meta_router.py`) routes to appropriate MCP server or service based on tool name patterns.

---

## Context Window Management

**Automatic Summarization**: When context exceeds threshold, older messages are summarized while preserving recent exchanges and key information.

**Tool Result Handling**: Large tool results automatically summarized to preserve context budget. Tool-specific thresholds configured.

**Sliding Window**: Preserves most recent messages, summarizes older content, maintains conversation coherence.

**Database Tracking**: `message_summaries` table stores summarized content for retrieval.

---

## Prompt Caching (OpenRouter)

**How It Works**: System prompt marked with `cache_control: {"type": "ephemeral"}` cached for 5 minutes. Cache hits reduce latency and cost.

**Message Structure**:
```
[System prompt (cached)] → [Memory context] → [User messages] → [Tool results]
```

**Best Practices**:
- Static content at start (system prompt)
- Dynamic content at end (user messages, tool results)
- Avoid modifying cached portions

---

## Embeddings Service

- **Model**: `text-embedding-3-small` via OpenAI
- **Dimensions**: 1536
- **Storage**: PostgreSQL pgvector extension
- **Usage**: Semantic similarity for memory retrieval, document search
- **Location**: `services/embeddings_service.py`

---

## Database Architecture

**PostgreSQL with pgvector** for all persistence:

| Table | Purpose |
|-------|---------|
| `conversations` | Conversation metadata and organization |
| `messages` | Individual messages with role, content, tool data |
| `semantic_memories` | Facts/preferences with embeddings |
| `episodic_memories` | Conversation summaries with embeddings |
| `procedural_memories` | Workflow patterns as JSON |
| `message_summaries` | Context management summaries |

**Indexes**: Optimized for user-based queries, recency sorting, full-text search, vector similarity.

---

## Development

### Starting the Servers

**Frontend** (Terminal 1):
```bash
cd ~/Projects/Margot/margot/margot-ui
npm run tauri dev
```

**Backend** (Terminal 2):
```bash
cd ~/Projects/Margot/margot/margot-backend
./venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

---

## Configuration

### Environment Variables (`.env`)
```
OPENROUTER_API_KEY=     # LLM access
FIRECRAWL_API_KEY=      # Web search
ELEVENLABS_API_KEY=     # TTS
DATABASE_URL=           # PostgreSQL connection
OPENAI_API_KEY=         # Embeddings
REPLICATE_API_TOKEN=    # Image generation
GOOGLE_CLIENT_ID=       # OAuth
GOOGLE_CLIENT_SECRET=   # OAuth
```

### Key Files
| File | Purpose |
|------|---------|
| `prompts/coordinator.txt` | Main system prompt |
| `config/google_cloud_config.py` | Multi-connection OAuth setup |
| `services/llm_service.py` | Coordinator and ReAct loop |
| `services/tool_executor.py` | Tool execution routing |
| `services/meta_router.py` | MCP server routing |
| `memory/memory_manager.py` | Memory orchestration |

---

## Performance Targets

| Metric | Target |
|--------|--------|
| Simple query response | <2 seconds |
| Complex multi-tool workflow | <30 seconds |
| Memory context retrieval | <150ms |
| Tool calling accuracy | >95% |
| Parallel execution speedup | 30-50% |

---

## Error Handling

- **Tool Failures**: Graceful degradation with informative error messages
- **API Timeouts**: Configurable timeouts with retry logic
- **Context Overflow**: Automatic summarization triggers
- **OAuth Expiry**: Refresh token flow (re-auth required if expired)

---

## iOS App

**Location**: `IOS-APP/Margot/`

Native SwiftUI app for iOS 17+ with:
- Glass UI design (`.ultraThinMaterial` frosted effects)
- Real-time SSE streaming via `URLSessionDataDelegate`
- Markdown rendering with MarkdownUI
- Conversation management with search and pinning
- Attachment support (photos, camera, files)

**Architecture**:
```
Views/          - ChatView, ChatInput, MessageBubble, SidebarOverlay
ViewModels/     - ChatViewModel, ConversationListViewModel (@Observable)
Services/       - APIClient (SSE), SSEParser
Models/         - Message, Conversation
```

**Swift Patterns**: `@Observable` macro, `@MainActor`, `nonisolated` delegates, `@Bindable`

---

## Key Implementation Files

| Component | Location |
|-----------|----------|
| Coordinator/LLM Service | `margot-backend/services/llm_service.py` |
| Memory Manager | `margot-backend/memory/memory_manager.py` |
| Memory Extractor | `margot-backend/memory/memory_extractor.py` |
| Tool Executor | `margot-backend/services/tool_executor.py` |
| Meta Router | `margot-backend/services/meta_router.py` |
| Deep Research | `margot-backend/services/deep_research_service.py` |
| Light Research | `margot-backend/services/light_research_service.py` |
| Frontend | `margot-ui/src/` |
| iOS App | `IOS-APP/Margot/` |
| Prompts | `margot-backend/prompts/` |

---

## Architecture Principles

1. **LLM-Driven Routing**: Let the Coordinator decide tool selection - avoid hardcoded keyword/regex patterns
2. **Server-Side Calculations**: Pre-calculate metrics totals - LLMs make arithmetic errors
3. **Parallel When Safe**: Execute independent tools concurrently, sequential for GitHub (stdio conflicts)
4. **Memory-First Context**: Memory system provides foundational context for all interactions
5. **Graceful Degradation**: Handle tool failures without breaking conversation flow

---

*Version: 2.0 | Last Updated: 2025-12-14*
