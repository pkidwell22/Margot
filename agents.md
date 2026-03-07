# Margot Agent Architecture

Margot is an intelligent AI desktop assistant built on a multi-agent architecture with a sophisticated memory system inspired by Mem0.

## System Overview

```
┌─────────────────────────────────────────────────────────────┐
│ Coordinator Agent │
│ (Grok 4.1 Fast via OpenRouter) │
│ │
│ • ReAct loop orchestration (max 30 iterations) │
│ • Tool routing and execution │
│ • Context assembly from memory layers │
│ • Enhanced reasoning (2M token context) │
└──────────────────┬──────────────────────────────────────────┘
 │
 ┌───────────┼───────────────────────────────────┐
 │ │ │
┌──────▼─────┐ ┌───▼────────────┐ ┌────────────────────▼─────┐
│ Memory │ │ Tool Services │ │ Specialized Subagents │
│ Manager │ │ │ │ │
│ │ │ • Web Search │ │ • Nano Banana (Images) │
│ • Short │ │ • File Ops │ │ • Veo 3.1 (Video) │
│ • Semantic │ │ • GitHub │ │ • Freya (Coding) │
│ • Episodic │ │ • Google Cloud │ │ • Browser Agent (Web) │
│ • Procedur │ │ • Voice TTS │ │ • Light Research V2 │
└────────────┘ └────────────────┘ └──────────────────────────┘
```

---

## Runtime Dependency Note (2026-02-17)

- Backend `pydantic` is intentionally pinned to `<3.0.0` in `margot-backend/requirements.txt`.
- Reason: current `google-genai` (`1.47.0`) emits an upstream `PydanticDeprecatedSince212` warning from SDK internals on import.
- This is not an app-code bug; pinning `<3` prevents future breakage if Pydantic v3 removes deprecated behavior before Google ships a compatible SDK update.
- Do not remove the `<3` pin until `google-genai` release notes confirm Pydantic v3 compatibility and the full backend unit baseline is re-validated.

---

## Google Cloud Runtime Note (2026-03-04)

- Current repository runtime for Google tools is backend-local: `margot-backend/app/mcp/google_cloud_client.py` launches `margot-backend/app/mcp/google_cloud_mcp_server.py` as a local subprocess.
- Tool execution itself already calls Google APIs directly with server-side OAuth credentials from the multi-connection store (`app/services/google_cloud/connection_manager.py`).
- A dedicated Cloud Run MCP service is not required by this code path; any external deployment of that pattern is considered legacy/optional.
- Migration planning to remove Cloud Run dependency assumptions and move toward in-process direct runtime is tracked in `Ide-of-March-sprint/death-of-cloud-run/` (`DCR-001` through `DCR-006`).

---

## Core Agents

### 1. Coordinator Agent

**Model**: xAI Grok 4.1 Fast (via OpenRouter) - `x-ai/grok-4.1-fast`

**Purpose**: Primary orchestrator and decision-maker for the entire system.

**Key Specifications**:
- Context window: 2,000,000 tokens (12x larger than previous - virtually unlimited conversations)
- Pricing: Varies by OpenRouter/provider plan (check current dashboard rates)
- Max tokens: 4096 (extended for detailed responses)
- Temperature: 0.3 (optimized for tool calling accuracy)
- Prompt caching: Enabled (additional optimization)
- Reasoning: Optional via `enable_reasoning` request flag (default off)
- Purpose-built: Agentic tool calling, deep research, customer support

**Key Responsibilities**:
- Route user queries to appropriate tools and services
- Execute ReAct loop for multi-step reasoning and tool use
- Assemble context from all memory layers
- Maintain conversation flow and coherence
- Handle tool calling with automatic retry logic

**Configuration**:
- Max tool iterations: 30 (prevents infinite loops while allowing very complex multi-step workflows)
- Temperature: 0.3 (optimized for tool calling accuracy)
- Max tokens: 4096 (significantly increased from baseline)
- Context window: 2M tokens (handles extremely long conversations without truncation)
- Prompt caching: 5-minute TTL (additional optimization)

**Performance Improvements** (2025-01-20 - Grok 4.1 Fast Upgrade):
- **Significant cost reduction**: $0.30-0.60/M tokens vs $0.24/M blended previous cost
- **12x larger context window**: 2M tokens vs 163K (virtually unlimited conversation length)
- **Enhanced reasoning**: Available via Grok reasoning mode when `enable_reasoning=true`
- **Purpose-built for agents**: Optimized for tool calling and research tasks
- **Memory system compatible**: Tested and verified with Mem0-inspired architecture
- **Excellent tool calling accuracy**: >95% accuracy maintained in testing
- **Fast response times**: Sub-2s for simple queries, <30s for complex workflows

**Prompt Engineering**:
- Loaded from `margot-backend/prompts/coordinator.txt`
- Detailed instructions for:
 - Tool selection and usage
 - Conversation history utilization
 - Default property handling (Google Cloud)
 - Web search vs local file prioritization
 - Calculation and data synthesis

**Tool Selection Strategy** (LOBSTER-01):
1. **Tier 1 - Purpose-built tools first** (Google Cloud, GitHub, Desktop Commander file tools, research/image/video tools)
2. **Tier 2 - Shell fallback** via Desktop Commander (`execute_command` / `start_process`) with safety guardrails
3. **Tier 3 - Browser navigation** using Browser Lite tools for known-URL interaction; `browser_control` remains opt-in for full agentic workflows
4. **Tier 4 - Direct answer** only when tools are not the better path

**Parallel Tool Calling** **IMPLEMENTED** (2025-11-20):
- Independent tools execute concurrently via `asyncio.gather()`
- Dependency detection prevents conflicts (write/read on same file)
- 30-50% reduction in API calls for multi-tool queries
- See detailed documentation: [Parallel Tool Calling](#parallel-tool-calling)

---

## Memory System

### Memory Manager

**Architecture**: Mem0-inspired multi-layered memory (26% accuracy improvement over baseline OpenAI memory)

**Purpose**: Orchestrate all memory layers to provide comprehensive context to the Coordinator.

**Status**: **FULLY IMPLEMENTED** (2025-01-16)

**Core Methods**:
- `get_context()`: Assemble context from all layers with similarity threshold filtering (target: <150ms)
 - Semantic threshold: 0.7 (configurable)
 - Episodic threshold: 0.6 (configurable)
 - Procedural threshold: 0.5 (configurable)
 - Returns metadata including total context items
- `format_context_for_llm()`: Format memories for LLM consumption
 - Structured markdown with clear hierarchy
 - Optional metadata display (similarity, confidence, importance)
 - Optimized for prompt engineering best practices
- `create_conversation()`: Create new conversation sessions
- `add_message()`: Add messages to conversations
- `get_memory_stats()`: Get memory statistics for user
- `extract_and_store_memories()`: Extract insights from conversations
 - LLM-based semantic memory extraction
 - Episodic summary generation
 - Procedural workflow pattern detection
 - Returns extraction statistics
- `process_conversation()`: Background task wrapper for extraction

**Key Features**:
- Orchestrates all four memory layers (short-term, semantic, episodic, procedural)
- Similarity threshold filtering for relevance
- Configurable context assembly parameters
- Well-formatted LLM prompts with structured sections
- Memory statistics and monitoring
- LLM-based memory extraction (MemoryExtractor)
- Background processing support
- 11 comprehensive tests (3 passing, 8 require DB environment)

**Persistence vs Memory** (iOS-036):
- **Persistence**: Conversations and messages are ALWAYS saved when `user_id` is provided
- **Memory Features**: Context injection and memory extraction only occur when `enable_memory=true`
- This allows users to disable AI learning while still keeping conversation history

**MemoryExtractor**:
- LLM-powered extraction using Coordinator model (Grok 4.1 Fast)
- Three extraction methods:
 - `extract_semantic_memories()`: Extract facts, preferences, context, entities
 - `create_episodic_summary()`: Generate conversation summaries with importance scoring
 - `identify_workflow_patterns()`: Detect repeatable workflows from tool usage
- Structured JSON output with validation
- Robust error handling (invalid JSON, LLM failures)
- Smart extraction (skips short conversations, checks for tool usage)
- 15 comprehensive tests (all passing)

**Memory Layers**:

#### 1. Short-Term Memory

**Type**: Working memory for current conversation

**Storage**: PostgreSQL (conversations + messages tables)

**Retention**: Until conversation ends

**Status**: **ENHANCED** (2025-01-17) - Chat history metadata added

**Key Features**:
- Message history with role tracking (user/assistant/system/tool)
- Tool call and result storage
- Pagination support for long conversations
- Conversation metadata and titles
- **NEW**: Auto-updating conversation metadata (message count, timestamps)
- **NEW**: Pinning support for important conversations
- **NEW**: Preview text caching for quick list views
- **NEW**: Token usage tracking per conversation
- **NEW**: Optimized indexes for chat history library

**Schema**:
- **Conversations**:
 - Core: id, user_id, created_at, updated_at, metadata
 - Content: title, preview_text
 - Metrics: message_count, token_count, last_message_at
 - Organization: is_pinned
- **Messages**: id, conversation_id, role, content, metadata, tool_calls, tool_results, created_at

**Auto-Update Trigger**:
- Database trigger automatically updates conversation metadata on message insert:
 - `message_count`: Increments by 1
 - `last_message_at`: Updates to NOW()
 - `updated_at`: Updates to NOW()
- Zero application overhead (handled at database level)
- Transaction-safe and atomic

**Performance Indexes**:
- `idx_conversations_user_last_message`: User + recency sorting (default list view)
- `idx_conversations_user_pinned`: Pinned-first sorting
- `idx_conversations_title_search`: Full-text search on titles (GIN index)
- `idx_conversations_user_created`: User + creation date

**Usage**:
```python
# Create conversation
conversation_id = await memory_manager.create_conversation(db, title="Research Task")

# Add message (trigger auto-updates message_count and last_message_at)
await memory_manager.add_message(db, conversation_id, "user", "What's the weather?")

# Get recent messages
messages = await short_term.get_recent_messages(db, conversation_id, limit=20)

# List conversations (optimized with indexes)
conversations = await db.fetch("""
 SELECT id, title, preview_text, message_count, last_message_at, is_pinned
 FROM conversations
 WHERE user_id = $1
 ORDER BY is_pinned DESC, last_message_at DESC
 LIMIT 20
""", user_id)

# Search conversations by title (full-text search)
results = await db.fetch("""
 SELECT * FROM conversations
 WHERE user_id = $1
 AND to_tsvector('english', title) @@ to_tsquery('english', $2)
""", user_id, search_query)
```

#### 2. Semantic Memory

**Type**: Long-term knowledge and facts

**Storage**: PostgreSQL with pgvector (HNSW index)

**Retention**: Persistent (with confidence decay)

**Status**: **FULLY IMPLEMENTED** (2025-01-16)

**Categories** (MemoryCategory enum):
- **PREFERENCE**: User preferences and settings
- **FACT**: Factual knowledge about user
- **CONTEXT**: Work/project context
- **ENTITY**: People, places, organizations

**Key Features**:
- Type-safe MemoryCategory enum (prevents typos, enables IDE autocomplete)
- Vector embeddings for semantic search (OpenAI text-embedding-3-small, 1536 dims)
- Confidence scoring (0.0-1.0) with filtering
- Automatic metadata tracking (extracted_at, last_seen, source_conversation_id)
- Deduplication via similarity threshold (>0.95 updates existing memory)
- Batch upsert operations (efficient multi-fact insertion)
- HNSW vector similarity search (m=16, ef_construction=64)
- Category and confidence filtering
- Memory extraction placeholder (LLM-based extraction pending)

**Schema**:
- id, user_id, content, category, confidence, embedding (vector), created_at, updated_at, source_conversation_id, metadata

**Metadata Auto-Tracking**:
- `extracted_at`: When memory was created
- `last_seen`: When memory was last reinforced
- `source_conversation_id`: Origin conversation for provenance

**Usage**:
```python
from app.services.memory.types import MemoryCategory

# Add semantic memory (type-safe!)
await semantic.upsert(
 db,
 content="User prefers concise responses",
 category=MemoryCategory.PREFERENCE, # Enum - IDE autocomplete works!
 confidence=0.95,
 source_conversation_id=conversation_id
)

# Search with filters
results = await semantic.retrieve(
 query="user preferences",
 db=db,
 top_k=5,
 category_filter=MemoryCategory.PREFERENCE, # Only preferences
 min_confidence=0.7 # Filter low-quality memories
)

# Batch insert (efficient for multi-fact extraction)
memories = [
 {"content": "User prefers dark mode", "category": MemoryCategory.PREFERENCE},
 {"content": "User lives in Boston", "category": MemoryCategory.FACT}
]
ids = await semantic.upsert_batch(db, memories) # Batch embedding generation

# Get by category
preferences = await semantic.get_by_category(
 db=db,
 category=MemoryCategory.PREFERENCE,
 limit=50
)
```

**Deduplication**:
- Similarity threshold: 0.95 (cosine similarity)
- Similar facts update existing memory instead of creating duplicates
- Confidence updated to max(old, new)
- Example: "User likes Python" + "User loves Python" → Single memory updated

**Performance**:
- Target: <100ms retrieval (p95)
- HNSW index parameters: m=16, ef_construction=64
- Batch operations reduce API calls and latency

#### 3. Episodic Memory

**Type**: Past conversation summaries

**Storage**: PostgreSQL with pgvector (HNSW index)

**Retention**: Persistent (with importance decay)

**Status**: **FULLY IMPLEMENTED** (2025-01-16)

**Key Features**:
- Conversation summaries with vector embeddings (OpenAI text-embedding-3-small)
- Hybrid search (semantic + temporal + importance)
- Time filtering (after/before/days_ago)
- Importance scoring and management (0.1-1.0 scale)
- Weighted score ranking (similarity * importance)
- Topic-based retrieval (PostgreSQL array operators)
- Importance boost mechanism (+0.2 when user references)
- Importance decay for old conversations (-0.1/month)
- HNSW vector index (m=16, ef_construction=64)
- Composite indexes for temporal queries

**Schema**:
- id, user_id, conversation_id, summary, key_topics (ARRAY), importance_score (0.1-1.0), embedding (vector 1536), created_at, metadata (JSONB)

**Importance Management**:
- **Default**: 0.5 for new memories
- **Minimum**: 0.1 (prevents deletion, low priority)
- **Boost**: +0.2 when user references past conversation
- **Decay**: -0.1 for conversations older than threshold (cron job)
- **Range**: Automatically clamped to 0.1-1.0

**Usage**:
```python
# Create episodic memory
memory_id = await episodic.create_summary(
 db,
 conversation_id=conv_id,
 summary="Discussed memory architecture and implementation patterns",
 key_topics=["memory", "architecture", "implementation"],
 importance_score=0.8
)

# Hybrid search (semantic + temporal + importance)
results = await episodic.retrieve(
 query="database design discussions",
 db=db,
 top_k=5,
 time_filter={"days_ago": 30}, # Last month
 min_importance=0.7 # High importance only
)
# Returns memories ranked by weighted_score (similarity * importance)

# Retrieve by topic (fast exact-match)
python_convs = await episodic.retrieve_by_topic(
 topic="Python",
 db=db,
 limit=10
)

# Boost importance when user references
# User: "Remember when we talked about Python last week?"
await episodic.boost_importance(
 memory_id=found_memory_id,
 db=db,
 boost=0.2 # 0.6 → 0.8
)

# Periodic importance decay (cron job)
count = await episodic.decay_importance(
 db=db,
 days_threshold=30, # Month-old conversations
 decay_amount=0.1 # Reduce by 0.1
)

# Get recent important conversations
recent = await episodic.retrieve_temporal(
 db=db,
 days_ago=7, # Last week
 min_importance=0.5,
 limit=10
)
```

**Performance**:
- Target: <100ms retrieval (p95)
- HNSW index for semantic search
- Composite index (user_id, created_at) for temporal queries
- Importance index for fast filtering

#### 4. Procedural Memory

**Type**: Skills, workflows, and procedures

**Storage**: PostgreSQL with pgvector (HNSW + GIN indexes)

**Retention**: Persistent (usage-based ranking)

**Status**: **FULLY IMPLEMENTED** (2025-01-16)

**Key Features**:
- Workflow templates with JSONB (flexible structure)
- Tag-based retrieval with AND/OR logic
- Semantic search with success rate weighting
- Usage tracking and running average success rate
- Versioning for workflow evolution
- Global workflows (user_id=None) for shared procedures
- GIN index on tags for fast array operations
- HNSW vector index for semantic search
- Weighted scoring (similarity * success_rate)

**Schema**:
- id, user_id (nullable), name, description, workflow_template (JSONB), tags (ARRAY), usage_count, success_rate, version, embedding (vector 1536), created_at, updated_at, metadata (JSONB)

**Success Rate Tracking**:
- **Initial**: 1.0 (new workflows)
- **Running Average**: Automatically calculated from usage
- **Weighted Scoring**: `similarity * success_rate` prioritizes reliable workflows

**Usage**:
```python
# Create workflow
workflow_id = await procedural.create_workflow(
 db=db,
 name="Research and Report Workflow",
 description="Standard workflow for research tasks",
 workflow_template={
 "steps": [
 {
 "action": "tool_call",
 "tool": "web_search",
 "parameters": {"query": "{topic}"}
 },
 {
 "action": "analyze",
 "description": "Extract key facts"
 },
 {
 "action": "respond",
 "format": "markdown_report"
 }
 ],
 "variables": ["topic"],
 "expected_duration": "30s"
 },
 tags=["research", "reports", "web_search"]
)

# Semantic search for workflows (ranked by similarity * success_rate)
workflows = await procedural.retrieve_by_query(
 query="deploy application to production",
 db=db,
 top_k=2
)

# Tag-based search with OR logic (match ANY tag)
research_workflows = await procedural.retrieve_by_tags(
 db=db,
 tags=["research", "analysis"],
 match_all=False # OR logic
)

# Tag-based search with AND logic (match ALL tags)
deploy_prod = await procedural.retrieve_by_tags(
 db=db,
 tags=["deployment", "production"],
 match_all=True # AND logic
)

# Track workflow usage and success
await procedural.record_usage(
 memory_id=workflow_id,
 db=db,
 success=True # Updates usage_count and success_rate
)

# Update workflow with versioning
await procedural.update_workflow(
 memory_id=workflow_id,
 db=db,
 workflow_template=new_template,
 increment_version=True # Version 1 → 2
)

# Create global workflow (available to all users)
global_proc = ProceduralMemory(user_id=None)
await global_proc.create_workflow(
 db=db,
 name="Standard Code Review",
 description="Standard PR review workflow",
 workflow_template=review_template,
 tags=["code_review", "github"]
)
```

**Performance**:
- Target: <100ms retrieval (p95)
- GIN index for tag searches (both AND/OR)
- HNSW index for semantic search
- Weighted scoring balances relevance and reliability

---

## Tool Services

### 1. Web Search (Firecrawl)

**Purpose**: Access current information from the internet

**When to Use**:
- Current events (2024+)
- Real-time data (stocks, weather, sports)
- Recent news and product releases
- Queries with "latest", "recent", "2024", "2025"

**Configuration**:
- Default results: 10 comprehensive results
- Max results: 20
- Search limits (per query):
 - Simple queries: 1-2 searches maximum
 - Complex research topics: Up to 6 searches allowed for thorough analysis
- Includes: title, URL, snippet, publish date, source domain, confidence score

**API**:
```python
await search_service.search_web(query="latest AI news", num_results=10)
```

### 2. Knowledge Sources (Deep Research)

**Purpose**: Specialized knowledge APIs for research agents

**Available Sources**:

| Tool | Source | Best For | Credibility |
|------|--------|----------|-------------|
| `lookup_wikipedia` | Wikipedia API | Background facts, definitions, context | Tier 2 |
| `search_arxiv` | arXiv API | CS/physics/math preprints, cutting-edge research | Tier 1 |
| `search_pubmed` | PubMed/NCBI | Medical/biomedical peer-reviewed research | Tier 1 |
| `search_stackexchange` | Stack Exchange | Programming Q&A, code examples | Tier 3 |
| `search_news` | NewsAPI | Current events, recent developments (30 days) | Tier 2 |

**LLM-Driven Selection**: Research agents autonomously choose which sources to use based on query context. No hardcoded routing rules - Grok decides based on the research angle.

**Example Usage**:
- Medical query → `search_pubmed`, `lookup_wikipedia`
- ML/AI research → `search_arxiv`, `lookup_wikipedia`
- Python debugging → `search_stackexchange`, `lookup_wikipedia`
- Recent company news → `search_news`, `lookup_wikipedia`

**Rate Limits**:
- arXiv: 3 second delay between requests (strict)
- PubMed: 0.35s without API key, 0.1s with key
- NewsAPI: Requires API key

### 4. Desktop Commander MCP

**Purpose**: Local file system operations

**When to Use**:
- File paths mentioned (/Users/..., ~/, C:\)
- "my files/code/project/desktop"
- Read/write/search file operations
- Terminal command execution

**Available Operations**:
- `list_directory(path)`: List files in directory
- `read_file(path)`: Read file contents
- `search_files(path, pattern)`: Find files by pattern
- `write_file(path, content)`: Create/modify files
- `start_process(command)`: Execute terminal commands

**Safety Rules**:
- Always ask before writing/deleting files
- Use absolute paths (not relative)
- Verify directory existence before operations

### 3. GitHub MCP

**Purpose**: GitHub repository operations

**When to Use**:
- GitHub/repository queries
- Starred repositories
- Repository search and analysis
- Code search across GitHub

**Available Operations**:
- Repository search and listing
- Code search
- Issue and PR management
- Starred repository operations

### 4. Google Cloud Access

**Services**:
- Google Analytics 4 (GA4): Website traffic and user behavior
- Google Search Console (GSC): Search performance data
- Google Merchant Center (GMC): Product listings
- Gmail: Email access and management (via productivity connections)
- Google Drive: File storage and retrieval (via productivity connections)
- Google Sheets: Spreadsheet data access (via productivity connections)

**Default Properties**:
- **Gate Depot GA4**: Property ID `[CLIENT_PROPERTY_ID]`
- **Light Exports GA4**: Property ID `344682311`
- **Gate Depot GMC**: Merchant ID `5397681596`
- **Light Exports GSC**: Site URL `sc-domain:lightexports.com`

**Critical Rules**:
- NEVER validate default properties - use them directly!
- Only call `list_properties` when explicitly asked
- Use exact GA4 metric names (e.g., `totalRevenue`, not `revenue`)

**Available Operations**:
- `gcloud_run_report`: Run custom analytics reports
- `gcloud_list_properties`: List GA4 properties
- `gcloud_query_gsc_analytics`: Search performance data
- `gcloud_list_gmc_products`: Product listings

---

#### Multi-Connection Architecture

**Status**: **FULLY IMPLEMENTED** (2025-11-18)

**Purpose**: Enable multiple Google Cloud OAuth connections per user, supporting different services (marketing, productivity, custom) without losing access to existing connections.

**Architecture Overview**:
```
┌─────────────────────────────────────────────────────────────┐
│ Multi-Connection Manager │
│ │
│ • User-scoped connection management │
│ • Encrypted token storage (Fernet AES-128) │
│ • Default connection fallback │
│ • Connection type routing (marketing/productivity/custom) │
└──────────────────┬──────────────────────────────────────────┘
 │
 ┌──────────┴──────────┬────────────────────┐
 │ │ │
┌───────▼────────┐ ┌────────▼────────┐ ┌───────▼────────┐
│ Marketing │ │ Productivity │ │ Custom │
│ Connection │ │ Connection │ │ Connection │
│ │ │ │ │ │
│ • GA4 │ │ • Gmail │ │ • User- │
│ • GSC │ │ • Drive │ │ defined │
│ • GMC │ │ • Sheets │ │ scopes │
└────────────────┘ └─────────────────┘ └────────────────┘
```

**Connection Types**:

1. **Marketing** (Default for existing users)
 - Scopes:
 - `https://www.googleapis.com/auth/analytics.readonly`
 - `https://www.googleapis.com/auth/webmasters.readonly`
 - `https://www.googleapis.com/auth/content`
 - Use cases: GA4 reports, Search Console analytics, Merchant Center products
 - OAuth Client: Primary (Gate Depot/Light Exports)

2. **Productivity** (New capability)
 - Scopes:
 - `https://www.googleapis.com/auth/gmail.readonly`
 - `https://www.googleapis.com/auth/drive.readonly`
 - `https://www.googleapis.com/auth/spreadsheets.readonly`
 - Use cases: Email access, file management, spreadsheet data
 - OAuth Client: Secondary (Mountain Meadow Systems)

3. **Custom**
 - Scopes: User-defined
 - Use cases: Specialized Google API access
 - OAuth Client: Configurable

**Database Schema**:

Table: `google_cloud_connections`

```sql
CREATE TABLE google_cloud_connections (
 id UUID PRIMARY KEY,
 user_id VARCHAR(255) NOT NULL,

 -- Connection metadata
 name VARCHAR(100) NOT NULL, -- User-defined name
 description TEXT,
 connection_type VARCHAR(50) NOT NULL, -- 'marketing', 'productivity', 'custom'

 -- OAuth credentials (encrypted)
 refresh_token TEXT NOT NULL, -- Fernet encrypted
 access_token TEXT, -- Cached (short-lived)
 token_expiry TIMESTAMP,

 -- Google account info
 google_email VARCHAR(255) NOT NULL,
 google_user_id VARCHAR(100),

 -- Permissions
 scopes TEXT[] NOT NULL,

 -- State
 is_active BOOLEAN DEFAULT TRUE,
 is_default BOOLEAN DEFAULT FALSE, -- One per user
 last_used_at TIMESTAMP,

 -- Audit
 created_at TIMESTAMP DEFAULT NOW(),
 updated_at TIMESTAMP DEFAULT NOW(),

 -- Constraints
 UNIQUE(user_id, name),
 UNIQUE(user_id, google_email),
 UNIQUE(user_id) WHERE is_default = TRUE -- Partial unique index
);
```

**API Endpoints** (`/api/google-cloud`):

1. **List Connections**
 ```http
 GET /api/google-cloud/connections?user_id={user_id}
 ```
 Returns all connections with metadata (sorted by default, then recent)

2. **Create Connection** (OAuth Flow)
 ```http
 POST /api/google-cloud/connections/oauth/start
 {
 "user_id": "user-123",
 "connection_name": "Personal Gmail",
 "connection_type": "productivity",
 "use_secondary_client": true
 }
 ```
 Starts OAuth flow, opens browser, creates connection on success

3. **Get Connection**
 ```http
 GET /api/google-cloud/connections/{id}?user_id={user_id}
 ```

4. **Update Connection**
 ```http
 PATCH /api/google-cloud/connections/{id}?user_id={user_id}
 {
 "name": "Updated Name",
 "is_default": true
 }
 ```

5. **Delete Connection** (soft delete)
 ```http
 DELETE /api/google-cloud/connections/{id}?user_id={user_id}
 ```

6. **Set Default Connection**
 ```http
 POST /api/google-cloud/connections/{id}/set-default?user_id={user_id}
 ```

7. **Get Default Connection**
 ```http
 GET /api/google-cloud/connections/default/{user_id}
 ```

8. **System Status**
 ```http
 GET /api/google-cloud/status?user_id={user_id}
 ```
 Returns connection statistics and system health

**Usage Examples**:

```python
# Create new productivity connection
response = await client.post("/api/google-cloud/connections/oauth/start", json={
 "user_id": "patrick",
 "connection_name": "Personal Gmail",
 "connection_type": "productivity",
 "description": "Personal email and documents",
 "use_secondary_client": True # Mountain Meadow Systems OAuth app
})
# Opens browser, user authenticates, connection created automatically

# List all connections
connections = await client.get("/api/google-cloud/connections?user_id=patrick")
# Returns:
# [
# {
# "id": "uuid-1",
# "name": "Digital Marketing",
# "connection_type": "marketing",
# "google_email": "patrick@lightexports.com",
# "is_default": True,
# "scopes": ["analytics.readonly", "webmasters.readonly", "content"],
# "last_used_at": "2025-11-18T10:30:00Z"
# },
# {
# "id": "uuid-2",
# "name": "Personal Gmail",
# "connection_type": "productivity",
# "google_email": "patrick@gmail.com",
# "is_default": False,
# "scopes": ["gmail.readonly", "drive.readonly", "spreadsheets.readonly"],
# "last_used_at": "2025-11-18T09:15:00Z"
# }
# ]

# Use specific connection in chat (future)
await client.post("/api/chat", json={
 "message": "Check my Gmail inbox",
 "user_id": "patrick",
 "connection_id": "uuid-2" # Explicitly use Gmail connection
})

# Default connection fallback
await client.post("/api/chat", json={
 "message": "Show me Gate Depot revenue",
 "user_id": "patrick"
 # No connection_id → uses default (Digital Marketing)
})
```

**Security Features**:

1. **Token Encryption**
 - Fernet symmetric encryption (AES-128 CBC + HMAC)
 - Encryption key from environment: `ENCRYPTION_KEY`
 - Refresh tokens encrypted at rest
 - Access tokens cached in memory (short-lived)

2. **User Scoping**
 - All connections scoped to `user_id`
 - Cross-user access prevented at database level
 - Authorization checks on all endpoints

3. **Audit Trail**
 - `created_at`, `updated_at`, `last_used_at` tracking
 - Soft deletes (`is_active=FALSE`) preserve audit history
 - Connection usage tracked per query

4. **OAuth Security**
 - State parameter for CSRF protection
 - Refresh token rotation support
 - Access token expiry management
 - Scope validation and enforcement

**Connection Manager Service**:

Located: `app/services/google_cloud/connection_manager.py`

Core Methods:
- `create_connection()`: Create new connection with encrypted token
- `get_connection()`: Retrieve specific connection
- `get_default_connection()`: Get user's default connection
- `list_connections()`: List all connections (active/all)
- `update_connection()`: Update metadata (name, description, default status)
- `delete_connection()`: Soft delete connection
- `get_credentials()`: Retrieve decrypted credentials for API use
- `update_tokens()`: Update cached access token
- `_encrypt_token()`: Fernet encryption
- `_decrypt_token()`: Fernet decryption

**OAuth Service**:

Located: `app/services/google_cloud/oauth_service.py`

Features:
- Desktop OAuth flow (opens browser, temporary localhost server)
- Connection-specific scopes based on type
- Multiple OAuth clients support (primary + secondary)
- User info retrieval from Google
- Token refresh with exponential backoff

**Configuration**:

Environment Variables (`.env`):
```bash
# Primary OAuth client (existing - Gate Depot/Light Exports)
GOOGLE_CLIENT_SECRET_PATH=/path/to/client_secret_1.json

# Secondary OAuth client (new - Mountain Meadow Systems)
GOOGLE_CLIENT_SECRET_PATH_2=/path/to/client_secret_2.json

# Multi-connection settings
ENCRYPTION_KEY=<32-byte-fernet-key>
DEFAULT_USER_ID=default-user # For migration
```

**Migration from Single Connection**:

Existing keychain tokens can be migrated using:
```bash
python scripts/migrate_keychain_to_db.py
```

This creates a default "Digital Marketing" connection from the existing keychain token, preserving backward compatibility.

**Default Connection Behavior**:

- First connection created → automatically set as default
- Tools without explicit `connection_id` → use default connection
- User can change default via API
- Only one default per user (enforced by partial unique index)

**Performance**:

- Connection lookup: <10ms (indexed by user_id)
- Token decryption: <5ms (in-memory cipher)
- OAuth flow: ~10-30s (user interaction time)
- Database queries: Optimized with composite indexes

**MCP Server Integration** **COMPLETED** (2025-11-19):

Connection-aware operations fully implemented with `connection_id` routing.

All 68 Google Cloud tools now support multi-connection through automatic routing.

**Limitations**:

- Maximum recommended connections per user: 5
- OAuth clients must be pre-configured (no dynamic registration)
- Scopes cannot be changed after connection creation (requires re-auth)
- Token refresh failures require re-authentication

**Implementation Status** (Updated 2025-11-19):

** Phase 1-3: Infrastructure** (Completed 2025-11-18)
- Database schema with encryption
- OAuth service with multi-connection support
- API endpoints (8 routes)

** Phase 4: Chat Integration** (Completed 2025-11-19)
- Added `connection_id` field to ChatRequest
- Updated tool execution to pass connection context
- Connection-specific logging implemented

** Phase 5: MCP Server Integration** (Completed 2025-11-19)
- Thread-local context storage
- Database-backed credential loading (replaced Keychain)
- Automatic connection routing in MCP server
- **All 68 Google Cloud tools** now support multi-connection (63 active, 5 banned for safety)
- Backward compatible with default connection fallback

** Phase 6: Automatic Connection Routing** (Completed 2025-11-19)
- Tool-to-connection mapping system
- Auto-selection logic in MCP client
- Database-backed connection lookup
- Prevents scope errors (Gmail on marketing account, GA4 on productivity account)
- **Implementation**:
 - `TOOL_CONNECTION_MAPPING` dictionary maps 60+ tools to connection types
 - `_auto_select_connection()` method queries database for appropriate connection
 - Automatically injects `connection_id` into tool arguments
 - User can still override with explicit `connection_id` parameter
- **Connection Routing**:
 - Gmail/Drive/Sheets/Calendar tools → Productivity connection ([REDACTED_EMAIL])
 - GA4/GSC/GMC tools → Marketing connection ([REDACTED_EMAIL])
- **Benefits**:
 - Zero configuration required - works automatically
 - Prevents "insufficient authentication scopes" errors
 - Maintains backward compatibility
 - Transparent operation with detailed logging

**Active Connections**:
1. **Mountain Meadow Gmail** (productivity) - [REDACTED_EMAIL] - DEFAULT
2. **Gate Depot Marketing** (marketing) - [REDACTED_EMAIL]

**Future Enhancements**:

1. ~~Connection-aware MCP tool execution~~ **COMPLETED**
2. ~~Automatic tool-to-connection routing~~ **COMPLETED** (2025-11-19)
3. Automatic token refresh on expiry
4. Connection health monitoring
5. Scope upgrade flows (add permissions without re-auth)
6. Team/organization-level shared connections
7. Connection usage analytics
8. Rate limiting per connection
9. OAuth client dynamic registration

### 5. Gmail Tools

**Purpose**: Email management and operations

**Status**: **FULLY IMPLEMENTED** (2025-11-19) - **REFACTORED TO MODULAR ARCHITECTURE**

**Architecture**:
- **Module**: `app/mcp/tools/gmail_tools.py`
- **Class**: `GmailTools` - Encapsulates all Gmail API operations
- **Integration**: MCP server uses `get_gmail_tools()` helper for tool execution
- **Testing**: Comprehensive unit tests (40+ cases) and integration tests
- **Coverage**: >80% test coverage with mocked API responses

**When to Use**:
- Email search and retrieval
- Message reading and sending
- Thread management
- Label operations
- Attachment handling

**Connection**: Uses Mountain Meadow Systems productivity connection (`[REDACTED_EMAIL]`)

**Available Tools** (14 total):

**Search & Listing (3 tools)**:
- `gmail_search_messages`: Search using Gmail query syntax (from:, subject:, is:unread, etc.)
 - Uses `GmailTools.search_messages()`
 - Returns messages with metadata, snippets, and labels
- `gmail_list_messages`: List messages by label or mailbox
 - Uses `GmailTools.list_messages()`
 - Supports pagination with next_page_token
- `gmail_list_threads`: List email threads with conversation context
 - Uses `GmailTools.list_threads()`
 - Returns thread summaries with participant lists

**Message Reading (3 tools)**:
- `gmail_get_message`: Get full message with body, headers, attachments
 - Uses `GmailTools.get_message()`
 - Parses email addresses, extracts text/HTML bodies
- `gmail_get_thread`: Get all messages in a thread
 - Uses `GmailTools.get_thread()`
 - Returns full conversation history
- `gmail_get_attachment`: Download email attachments
 - Uses `GmailTools.get_attachment()`
 - Returns base64-encoded attachment data

**Message Sending (2 tools)**:
- `gmail_send_message`: Send new emails (supports CC, BCC, HTML)
 - Uses `GmailTools.send_message()`
 - Creates properly formatted MIME messages
- `gmail_reply_to_message`: Reply to messages with proper threading
 - Uses `GmailTools.reply_to_message()`
 - Maintains thread context with In-Reply-To headers

**Organization (4 tools)**:
- `gmail_list_labels`: List all labels (system and custom)
 - Uses `GmailTools.list_labels()`
- `gmail_modify_labels`: Add/remove labels from messages
 - Uses `GmailTools.modify_labels()`
 - Batch operations for multiple messages
- `gmail_mark_as_read`: Mark messages as read
 - Uses `GmailTools.mark_as_read()`
 - Wrapper around modify_labels
- `gmail_mark_as_unread`: Mark messages as unread
 - Uses `GmailTools.mark_as_unread()`
 - Adds UNREAD label

**Batch Operations (2 tools)**:
- `gmail_batch_delete`: Delete multiple messages (trash or permanent)
 - Uses `GmailTools.batch_delete()`
 - Supports both trash and permanent deletion
- `gmail_batch_archive`: Archive multiple messages
 - Uses `GmailTools.batch_archive()`
 - Removes INBOX label efficiently

**Gmail Query Syntax Examples**:
- `from:support@example.com` - From specific sender
- `subject:invoice` - Subject contains "invoice"
- `is:unread` - Unread messages
- `has:attachment` - Messages with attachments
- `after:2025/11/01` - After specific date
- `from:support is:unread has:attachment` - Combined filters

**Implementation Details**:
- **Helper Methods**:
 - `_get_message_metadata()` - Fetch message headers only
 - `_parse_message()` - Extract full message structure
 - `_parse_email_address()` - Parse "Name <email>" format
 - `_extract_body()` - Extract text/HTML from multipart messages
 - `_extract_attachments()` - Get attachment metadata
 - `_decode_body()` - Base64url decoding with error handling
 - `_create_message()` - Build RFC 2822 compliant emails

**OAuth Scopes** (configured in `oauth_service.py`):
- `gmail.readonly` - Read emails
- `gmail.send` - Send emails
- `gmail.modify` - Modify labels and read state
- `gmail.labels` - Manage labels

**Safety Rules**:
- Always require `user_id` for connection lookup
- Use `connection_id` to select specific Gmail account (defaults to Mountain Meadow)
- Never send emails without explicit user confirmation
- Respect user privacy - don't access sensitive emails without reason
- Permanent deletion requires explicit user intent
- All exceptions properly logged and raised to MCP layer

**Multi-Connection Support**:
- Automatically uses productivity connection (Mountain Meadow)
- Marketing connection (api.prolutions) does NOT have Gmail access
- Connection routing prevents cross-account email access
- Credentials loaded via `load_credentials()` with thread-local context

**Error Handling**:
- All methods raise `HttpError` on Gmail API failures
- MCP server wraps errors in `{"success": false, "error": str(e)}` format
- Comprehensive logging for debugging
- Graceful degradation for malformed email data

---

### 6. Google Drive Tools

**Purpose**: File and folder management in Google Drive

**Status**: **FULLY IMPLEMENTED** (2025-01-19)

**When to Use**:
- User needs to search for files in Drive
- User wants to read document content
- User needs to upload/download files
- User wants to organize files with folders
- User asks about recent file activity

**Architecture**:
- **Module**: `app/mcp/tools/drive_tools.py`
- **Class**: `DriveTools`
- **MCP Integration**: `app/mcp/google_cloud_mcp_server.py`
- **Helper**: `get_drive_tools(user_id, connection_id)` for instantiation
- **Testing**: Unit tests (`tests/test_drive_tools.py`) + Integration tests (`tests/integration/test_gmail_integration.py`)
- **Coverage**: 20+ test cases covering all operations

**Core Methods** (10 tools):

**File Search & Discovery**:
- `search_files(query, max_results, order_by)`: Advanced Drive search
 - Query syntax: "name contains 'report'", "mimeType='application/pdf'", "starred = true"
 - Date filters: "modifiedTime > '2024-01-01T00:00:00'"
 - Combination queries with 'and'
 - Max 1-100 results, auto-clamped
 - Returns: files list, count, next_page_token
- `list_files_in_folder(folder_id, max_results, order_by)`: List folder contents
 - Auto-filters for non-trashed files
 - Returns all files within specified folder
- `list_recent_files(max_results, days)`: Recently modified files
 - Default: last 7 days
 - Sorted by modification time descending
- `list_folders(parent_folder_id, max_results)`: List folders
 - Optional parent filtering
 - Returns folder structure

**File Reading & Export**:
- `get_file_metadata(file_id, include_permissions)`: Detailed file info
 - Includes: id, name, size, MIME type, dates, owners
 - Optional: sharing permissions
- `read_file_content(file_id, mime_type)`: Read file content
 - Plain text files: direct download
 - Google Docs: auto-exports to text/CSV
 - Binary files: base64 encoded
 - Returns: content, mime_type, file_name, size
- `export_google_doc(file_id, format)`: Export Google Docs
 - Formats: text, html, pdf, docx
 - Binary formats returned as base64

**File Operations**:
- `download_file(file_id, destination_path)`: Download to filesystem
 - Google Workspace files: auto-exports as PDF
 - Regular files: direct download
 - Progress logging
 - Returns: file_path, size, mime_type
- `upload_file(file_path, name, parent_folder_id, mime_type)`: Upload to Drive
 - Auto-detects MIME type
 - Optional custom name
 - Optional parent folder
 - Resumable uploads
 - Returns: id, name, webViewLink, size

**Folder Management**:
- `create_folder(name, parent_folder_id)`: Create new folder
 - Optional parent folder
 - Returns: id, name, webViewLink

**Implementation Details**:

**Helper Methods**:
```python
def get_drive_tools(user_id: str, connection_id: Optional[str] = None) -> DriveTools:
 """Get DriveTools instance for specific user/connection"""
 credentials = load_credentials(
 user_id=user_id,
 connection_id=connection_id
 )
 return DriveTools(credentials=credentials)
```

**Drive Query Syntax Examples**:
```python
# Search by name
"name contains 'report'"
"name = 'Q4 Budget.pdf'"

# Search by type
"mimeType='application/pdf'"
"mimeType='application/vnd.google-apps.document'"

# Search by date
"modifiedTime > '2024-01-01T00:00:00'"
"createdTime < '2025-01-01T00:00:00'"

# Search by status
"starred = true"
"trashed = false"

# Combination queries
"name contains 'invoice' and mimeType='application/pdf'"
"modifiedTime > '2024-01-01T00:00:00' and starred = true"
```

**Common MIME Types**:
- Folder: `application/vnd.google-apps.folder`
- Google Doc: `application/vnd.google-apps.document`
- Google Sheet: `application/vnd.google-apps.spreadsheet`
- Google Slides: `application/vnd.google-apps.presentation`
- PDF: `application/pdf`
- Text: `text/plain`
- CSV: `text/csv`

**MCP Server Integration**:
- All 10 tools registered in `TOOL_FUNCTIONS` dictionary
- All 10 tools defined in `TOOL_DEFINITIONS` array
- Thin wrapper functions call DriveTools methods
- Error wrapping: `{"success": false, "error": str(e)}`
- Success response: `{"success": true, ...data}`

**OAuth Scopes** (Productivity Connection):
```python
"https://www.googleapis.com/auth/drive.readonly",
"https://www.googleapis.com/auth/drive.file",
"https://www.googleapis.com/auth/drive.metadata.readonly"
```

**Safety Rules**:
- Always require `user_id` for connection lookup
- Use `connection_id` to select specific Drive account
- File operations (upload/download) require explicit paths
- Binary files auto-encoded as base64
- Google Workspace files auto-export in appropriate formats
- All exceptions properly logged and raised to MCP layer

**Multi-Connection Support**:
- Automatically uses productivity connection (Mountain Meadow)
- Marketing connection does NOT have Drive access
- Connection routing prevents cross-account file access
- Credentials loaded via `load_credentials()` with thread-local context

**Error Handling**:
- All methods raise `HttpError` on Drive API failures
- MCP server wraps errors in `{"success": false, "error": str(e)}` format
- Comprehensive logging for debugging
- File not found errors handled gracefully
- Invalid MIME type conversions logged

**File Operation Patterns**:
```python
# Download with auto-export
result = drive_tools.download_file(
 file_id='doc_id',
 destination_path='/path/to/folder'
)
# Google Docs auto-exported as PDF

# Upload with folder organization
result = drive_tools.upload_file(
 file_path='/path/to/file.pdf',
 name='Custom Name.pdf',
 parent_folder_id='folder_id'
)

# Search and read workflow
files = drive_tools.search_files("name contains 'Q4 Budget'")
content = drive_tools.read_file_content(files['files'][0]['id'])
```

---

### 7. Google Sheets Tools

**Purpose**: Read and write Google Sheets data

**Status**: **FULLY IMPLEMENTED** (2025-01-19)

**When to Use**:
- User needs to read spreadsheet data
- User wants to write/update spreadsheet values
- User asks about tabular data
- User mentions "spreadsheet", "Sheets", "Google Sheets"
- Data analysis or reporting needs

**Architecture**:
- **Module**: `app/mcp/tools/sheets_tools.py`
- **Class**: `SheetsTools`
- **MCP Integration**: `app/mcp/google_cloud_mcp_server.py`
- **Helper**: `get_sheets_tools()` for instantiation
- **Testing**: Unit tests (`tests/test_sheets_tools.py`) + Integration tests (`tests/integration/test_gmail_integration.py`)
- **Coverage**: 20+ test cases covering all operations

**Core Methods** (8 tools):

**Spreadsheet Reading**:
- `get_sheet_values(spreadsheet_id, range, value_render_option)`: Read values from range
 - A1 notation: "Sheet1!A1:C10", "Sheet1", "A:A", "1:1"
 - Value options: FORMATTED_VALUE, UNFORMATTED_VALUE, FORMULA
 - Returns: range, values (2D array), row_count, column_count
- `get_multiple_ranges(spreadsheet_id, ranges, value_render_option)`: Read multiple ranges
 - Single efficient request
 - Returns array of range results
- `get_sheet_metadata(spreadsheet_id)`: Get spreadsheet metadata
 - Sheet names, dimensions, frozen rows/columns
 - Locale and timezone information

**Data Writing**:
- `update_values(spreadsheet_id, range, values, value_input_option)`: Update range
 - 2D array: [[row1], [row2], ...]
 - Value input: RAW (as-is) or USER_ENTERED (formulas, dates)
- `append_values(spreadsheet_id, range, values, value_input_option)`: Append rows
 - Automatically finds next empty row
 - Returns where data was appended
- `batch_update_values(spreadsheet_id, updates, value_input_option)`: Batch update
 - Multiple range updates in one request
 - List of {range, values} objects

**Range Operations**:
- `clear_range(spreadsheet_id, range)`: Clear values (keeps formatting)
- `copy_paste_range(spreadsheet_id, source_range, destination_range, paste_type)`: Copy data
 - Paste types: NORMAL, VALUES, FORMAT

**Implementation Details**:

**Helper Methods**:
```python
def get_sheets_tools() -> SheetsTools:
 """Get SheetsTools instance with current connection credentials"""
 credentials = load_credentials()
 return SheetsTools(credentials=credentials)
```

**A1 Notation Examples**:
```python
# Single cell
"A1"

# Range
"Sheet1!A1:C10"

# Entire column
"A:A"

# Entire row
"1:1"

# Entire sheet
"Sheet1"

# Multiple columns
"A:C"
```

**Value Options**:
```python
# Reading options (value_render_option)
"FORMATTED_VALUE" # "1,234.56", "Jan 1, 2025" (default)
"UNFORMATTED_VALUE" # 1234.56, date serial numbers
"FORMULA" # "=SUM(A1:A10)"

# Writing options (value_input_option)
"RAW" # Store as-is: "100" → text (default)
"USER_ENTERED" # Parse: "100" → number, "=SUM(A1:A10)" → formula
```

**MCP Server Integration**:
- All 8 tools registered in `TOOL_FUNCTIONS` dictionary
- All 8 tools defined in `TOOL_DEFINITIONS` array
- Thin wrapper functions call SheetsTools methods
- Error wrapping: `{"success": false, "error": str(e)}`
- Success response: `{"success": true, ...data}`

**OAuth Scopes** (Productivity Connection):
```python
"https://www.googleapis.com/auth/spreadsheets"
```

**Safety Rules**:
- Always require valid spreadsheet_id
- Values must be 2D arrays (list of lists)
- Range validation prevents invalid A1 notation
- Use USER_ENTERED carefully (parses formulas)
- All exceptions properly logged and raised to MCP layer

**Multi-Connection Support**:
- Automatically uses productivity connection (Mountain Meadow)
- Marketing connection does NOT have Sheets access
- Connection routing prevents cross-account spreadsheet access
- Credentials loaded via `load_credentials()` with thread-local context

**Error Handling**:
- All methods raise `HttpError` on Sheets API failures
- MCP server wraps errors in `{"success": false, "error": str(e)}` format
- Comprehensive logging for debugging
- Spreadsheet not found errors handled gracefully
- Invalid range format errors logged

**Common Use Cases**:
```python
# Reading data
result = sheets_tools.get_sheet_values('spreadsheet_id', 'Sheet1!A1:E100')

# Writing formulas
sheets_tools.update_values(
 'spreadsheet_id',
 'Sheet1!A10',
 values=[['=SUM(A1:A9)']],
 value_input_option='USER_ENTERED'
)

# Appending rows
sheets_tools.append_values(
 'spreadsheet_id',
 'Sheet1!A:C',
 values=[['John Doe', '2025-01-19', 1500]]
)

# Batch updates
sheets_tools.batch_update_values(
 'spreadsheet_id',
 updates=[
 {'range': 'Sheet1!B10', 'values': [[1500]]},
 {'range': 'Sheet1!D10', 'values': [[2300]]}
 ]
)

# Getting metadata
metadata = sheets_tools.get_sheet_metadata('spreadsheet_id')
# Returns: sheet names, row/column counts, frozen rows, etc.
```

**Rate Limiting**:
- Sheets API: 100 requests per 100 seconds quota
- Use batch operations for efficiency
- Avoid individual updates in loops

**Cell Limits**:
- Maximum 5 million cells per spreadsheet
- Maximum 50,000 characters per cell
- Batch requests more efficient than individual updates

---

### 8. Google Calendar Tools

**Purpose**: Calendar management, event scheduling, and availability checking

**Status**: **FULLY IMPLEMENTED** (2025-11-22)

**When to Use**:
- User wants to view their calendar or upcoming events
- User needs to create, update, or delete calendar events
- User asks about scheduling or availability
- User mentions "calendar", "meeting", "appointment", "schedule"
- User wants to find available time slots
- User needs recurring events or freebusy queries

**Architecture**:
- **Module**: `app/mcp/tools/calendar_tools.py`
- **Class**: `CalendarTools`
- **MCP Integration**: `app/mcp/google_cloud_mcp_server.py`
- **Helper**: `get_calendar_tools(user_id, connection_id)` for instantiation
- **Testing**: Integration tests via Python scripts (all 13 tools verified)

**Core Methods** (13 tools):

**Calendar Discovery (2 tools)**:
- `gcal_list_calendars`: List all accessible calendars
 - Uses `CalendarTools.list_calendars()`
 - Returns: calendars list with id, summary, timeZone, accessRole
- `gcal_get_primary_calendar`: Get user's primary calendar details
 - Uses `CalendarTools.get_primary_calendar()`
 - Returns: id, summary, timeZone, accessRole

**Event Listing & Search (3 tools)**:
- `gcal_list_events`: List events within a time range
 - Uses `CalendarTools.list_events(calendar_id, time_min, time_max, max_results, order_by)`
 - RFC3339 datetime format: `2025-11-22T09:00:00-08:00`
 - Default: next 7 days, up to 100 events
 - Returns: events with id, summary, start, end, attendees, status
- `gcal_get_event`: Get detailed event by ID
 - Uses `CalendarTools.get_event(calendar_id, event_id)`
 - Returns: full event object including description, location, attendees, reminders
- `gcal_search_events`: Search events by text query
 - Uses `CalendarTools.search_events(calendar_id, query, time_min, time_max, max_results)`
 - Searches summary, description, location, attendee names
 - Returns: matching events list

**Event Creation (3 tools)**:
- `gcal_create_event`: Create a new calendar event
 - Uses `CalendarTools.create_event(summary, start, end, calendar_id, description, location, attendees, reminders, color_id, visibility, send_updates)`
 - Supports: attendees list, custom reminders, Google Meet links
 - Returns: created event with id, htmlLink
- `gcal_quick_add`: Create event using natural language
 - Uses `CalendarTools.quick_add(text, calendar_id)`
 - Example: "Meeting with John tomorrow at 3pm for 1 hour"
 - Google parses the text automatically
- `gcal_create_recurring_event`: Create recurring events with RRULE
 - Uses `CalendarTools.create_recurring_event(summary, start, end, recurrence_rule, calendar_id, ...)`
 - Simple patterns: DAILY, WEEKLY, MONTHLY, YEARLY
 - Custom RRULE: "RRULE:FREQ=WEEKLY;BYDAY=MO,WE,FR;COUNT=10"
 - Supports: count, until, timezone

**Event Management (2 tools)**:
- `gcal_update_event`: Update existing event
 - Uses `CalendarTools.update_event(calendar_id, event_id, summary, start, end, description, location, attendees, reminders, color_id, visibility, send_updates)`
 - Only provided fields are updated (patch semantics)
- `gcal_delete_event`: Delete an event
 - Uses `CalendarTools.delete_event(calendar_id, event_id, send_updates)`
 - Optional attendee notifications

**Recurring Event Management (1 tool)**:
- `gcal_list_recurring_instances`: List instances of a recurring event
 - Uses `CalendarTools.list_recurring_instances(calendar_id, event_id, time_min, time_max, max_results)`
 - Returns: individual event instances

**Availability (2 tools)**:
- `gcal_check_freebusy`: Check busy periods for calendars
 - Uses `CalendarTools.check_freebusy(time_min, time_max, calendar_ids)`
 - Returns: busy periods with start/end times per calendar
- `gcal_find_available_slots`: Find available meeting slots
 - Uses `CalendarTools.find_available_slots(time_min, time_max, duration_minutes, calendar_id, working_hours_start, working_hours_end)`
 - Intelligent algorithm respects working hours (default 9-17)
 - Returns: list of available slots with start/end times

**Connection**: Uses Mountain Meadow Systems productivity connection (`[REDACTED_EMAIL]`)

**OAuth Scopes** (Productivity Connection):
```python
"https://www.googleapis.com/auth/calendar"
```

**DateTime Format**:
- All datetimes use RFC3339 format with timezone
- Example: `2025-11-22T14:00:00-08:00` (Pacific time)
- For all-day events, use date only: `2025-11-22`

**Recurrence Rule Examples**:
```python
# Simple patterns (auto-expanded)
"DAILY" # Every day
"WEEKLY" # Every week
"MONTHLY" # Every month
"YEARLY" # Every year

# With count/until
recurrence_rule="WEEKLY", count=10 # 10 occurrences
recurrence_rule="DAILY", until="20251231T235959Z" # Until date

# Custom RRULE
"RRULE:FREQ=WEEKLY;BYDAY=MO,WE,FR" # Mon/Wed/Fri
"RRULE:FREQ=MONTHLY;BYMONTHDAY=15" # 15th of each month
```

**Safety Rules**:
- Always require `user_id` for connection lookup
- Use `connection_id` to select specific Calendar account
- Default to user's primary calendar when calendar_id not specified
- Never delete recurring events without explicit user confirmation
- All exceptions properly logged and raised to MCP layer

**Multi-Connection Support**:
- Automatically uses productivity connection (Mountain Meadow)
- Marketing connection does NOT have Calendar access
- Connection routing via `TOOL_CONNECTION_MAPPING` in `google_cloud_client.py`
- Credentials loaded via `load_credentials()` with thread-local context

**Error Handling**:
- All methods raise `HttpError` on Calendar API failures
- MCP server wraps errors in `{"success": false, "error": str(e)}` format
- Comprehensive logging for debugging
- Event not found errors handled gracefully

**Typical Workflows**:
```python
# List upcoming events
events = gcal_list_events(time_min="2025-11-22T00:00:00-08:00")

# Create a meeting
event = gcal_create_event(
 summary="Team Standup",
 start="2025-11-25T10:00:00-08:00",
 end="2025-11-25T10:30:00-08:00",
 attendees=["alice@example.com", "bob@example.com"]
)

# Find available slots for a 1-hour meeting
slots = gcal_find_available_slots(
 time_min="2025-11-25T00:00:00-08:00",
 time_max="2025-11-29T00:00:00-08:00",
 duration_minutes=60,
 working_hours_start=9,
 working_hours_end=17
)

# Create weekly recurring meeting
recurring = gcal_create_recurring_event(
 summary="Weekly 1:1",
 start="2025-11-25T14:00:00-08:00",
 end="2025-11-25T14:30:00-08:00",
 recurrence_rule="WEEKLY",
 count=12,
 timezone="America/Los_Angeles"
)
```

---

### 9. PageSpeed Insights Tools

**Purpose**: Website performance analysis and Core Web Vitals monitoring

**Status**: **FULLY OPERATIONAL** (2025-11-20)

**When to Use**:
- User asks about website performance
- User wants Core Web Vitals analysis
- User mentions "PageSpeed", "Lighthouse", "performance audit"
- SEO optimization needs
- Mobile vs desktop performance comparison

**Architecture**:
- **Module**: `app/mcp/tools/pagespeed_tools.py`
- **Class**: `PageSpeedTools`
- **MCP Integration**: `app/mcp/google_cloud_mcp_server.py`
- **Credentials**: Uses `load_credentials()` with thread-local context (no parameters needed)
- **Testing**: Unit tests (`tests/test_pagespeed_tools.py`)
- **Coverage**: 14 test cases covering all operations (100% passing)

**Implementation Notes**:
- MCP client timeout: 90 seconds (Lighthouse analysis can take 60+ seconds)
- API method: `service.pagespeedapi().runpagespeed()` (v5 resource structure)
- None-safety: Audits with `score: null` are filtered to prevent comparison errors
- Wrapper functions use thread-local context (user_id/connection_id handled by MCP server)

**Deterministic Backend Workflow (PageSpeed -> Sheets)**:
- Primary runtime use is scheduled-task recovery (not chat fast-path). When a PageSpeed->Sheets scheduled execution fails verification/timeout, executor can invoke deterministic backend writeback in the same execution pass.
- Entry points:
 - `app/workers/task_executor.py`: `_run_pagespeed_sheet_fallback(...)`
 - `app/mcp/tools/browser_control.py`: `run_pagespeed_sheets_backend_workflow(...)`
- Strict execution steps:
 1. Run PageSpeed mobile+desktop for all URLs
 2. Save normalized payload JSON to `/tmp/...json`
 3. Resolve spreadsheet + tab via Drive/Sheets metadata
 4. Write rows via Sheets API
 5. Verify exact readback via Sheets API
- Failure format is standardized as: `FAIL_AT_STEP + exact reason + last successful step`.
- For prompts using `select tab: current month ... timezone`, tab selection is timezone-aware (defaults to `America/New_York` when unspecified).
- If destination tab uses Template v2 headers (`A1:V1`), write range auto-expands to Template v2 width (example: `A2:G6` -> `A2:V6`) and rows are generated from the Template v2 reference shape.

**Core Methods** (2 tools):

**Performance Analysis**:
- `run_analysis(url, strategy, categories, locale)`: Run PageSpeed analysis
 - Strategies: "mobile" (default), "desktop"
 - Categories: PERFORMANCE, ACCESSIBILITY, BEST_PRACTICES, SEO
 - Returns: Scores (0-100), Core Web Vitals, opportunities, diagnostics
 - Includes CrUX real user experience data when available
- `compare_mobile_desktop(url, categories)`: Mobile vs desktop comparison
 - Parallel execution of both strategies
 - Side-by-side metric comparison
 - Score differences for identifying platform gaps

**Key Metrics Returned**:
- **Core Web Vitals**: LCP, FID, CLS
- **Performance Metrics**: FCP, TTI, Speed Index, TBT
- **Category Scores**: Performance, Accessibility, Best Practices, SEO (0-100)
- **Opportunities**: Top 10 optimization recommendations with potential savings
- **Diagnostics**: Failed audits with actionable insights
- **CrUX Data**: Real user experience metrics (when available)

**OAuth Scopes** (Productivity Connection):
```python
"openid" # PageSpeed API is public, requires only basic authentication
```

**Rate Limiting**:
- **Limit**: 25 queries per 100 seconds per user
- **Strategy**: Built-in error handling for 429 responses
- **Recommendation**: Use sparingly for high-traffic analysis

**Safety Rules**:
- URLs must be publicly accessible (no localhost, private networks)
- URLs must start with http:// or https://
- Invalid URLs raise ValueError with clear message
- Rate limit errors provide retry guidance
- All exceptions properly logged and raised to MCP layer

**Multi-Connection Support**:
- Automatically uses productivity connection (Mountain Meadow)
- Connection routing prevents cross-account access
- Credentials loaded via `load_credentials()` with thread-local context

**Error Handling**:
- All methods raise `HttpError` on PageSpeed API failures
- MCP server wraps errors in `{"success": false, "error": str(e)}` format
- Comprehensive logging for debugging
- Invalid URL/category/strategy validation
- Rate limit detection and messaging

**Common Use Cases**:
```python
# Basic performance analysis
result = pagespeed_tools.run_analysis(
 url="https://lightexports.com",
 strategy="mobile",
 categories=["PERFORMANCE", "SEO"]
)

# Full audit (all categories)
result = pagespeed_tools.run_analysis(
 url="https://example.com",
 categories=["PERFORMANCE", "ACCESSIBILITY", "BEST_PRACTICES", "SEO"]
)

# Mobile vs desktop comparison
comparison = pagespeed_tools.compare_mobile_desktop(
 url="https://example.com",
 categories=["PERFORMANCE"]
)

# Check score differences
perf_diff = comparison["comparison"]["categories"]["PERFORMANCE"]["difference"]
# Positive = desktop better, Negative = mobile better
```

**Typical Response Structure**:
```json
{
 "url": "https://example.com/",
 "strategy": "mobile",
 "lighthouse_version": "10.0.0",
 "fetch_time": "2025-01-20T12:00:00Z",
 "categories": {
 "PERFORMANCE": 85,
 "SEO": 92
 },
 "metrics": {
 "first_contentful_paint": {
 "value": 1.8,
 "display_value": "1.8 s",
 "score": 90
 },
 "largest_contentful_paint": {
 "value": 2.5,
 "display_value": "2.5 s",
 "score": 75
 }
 },
 "opportunities": [
 {
 "id": "unused-css-rules",
 "title": "Reduce unused CSS",
 "description": "Remove unused CSS to reduce network payload",
 "score": 45,
 "display_value": "Potential savings of 180 KB"
 }
 ],
 "crux_metrics": {
 "first_contentful_paint": {
 "category": "FAST",
 "percentile": 1200
 }
 }
}
```

---

### 10. ElevenLabs TTS

**Purpose**: Text-to-speech conversion

**Model**: `eleven_turbo_v2_5` (default)

**When to Use**:
- Voice output requested
- Audio generation

**Features**:
- Multiple voice options
- Streaming support
- Quality control

---

### 11. Sora Video Generation

**Purpose**: AI video generation using OpenAI Sora 2

**Status**: **IMPLEMENTED**

**Models**:
- `sora-2` (default) - Standard quality
- `sora-2-pro` - Higher quality, slower, more expensive

**When to Use**:
- Text-to-video generation requested
- Image-to-video conversion (first frame reference)
- Video remixing

**Features**:
- Resolutions: 720p (1280x720), 1080p (1920x1080)
- Duration: configurable in seconds
- Base64-encoded MP4 output

**Location**: `margot-backend/app/services/sora_service.py`

---

### 12. Nano Banana Pro Image Generation

**Purpose**: AI image generation, editing, and blending using Google's Gemini 3 Pro Image model

**Status**: **FULLY IMPLEMENTED** (2025-11-23)

**Model**: `gemini-3-pro-image-preview` (Nano Banana Pro) via Google AI Studio

**When to Use**:
- User toggles "Nano Banana" mode in chat input
- User asks to create, generate, or make an image
- User wants to edit an existing image (attach image + toggle Nano Banana)
- User needs to blend multiple images (attach multiple images + toggle Nano Banana)
- User requests diagrams, posters, infographics with text

**Architecture**:
- **Backend Service**: `app/services/image_service.py` - `ImageService` class
- **Chat Routing**: `app/routers/chat.py` - Direct routing when `use_nano_banana=true`
- **REST API**: `app/routers/images.py` - Standalone endpoints for testing/external use
- **Frontend Toggle**: `ChatInput.tsx` - Nano Banana toggle button
- **Image Display**: `ChatMessage.tsx` - Renders generated images in chat

**Core Methods** (3 operations):

**Image Generation** (`generate_image`):
- Create images from text prompts
- Resolutions: 1080p ($0.139), 2K ($0.139), 4K ($0.240)
- Aspect ratios: 1:1, 16:9, 9:16, 4:3, 3:4
- Multiple images: 1-4 per request
- Reference images: Up to 14 for style guidance
- Search grounding: Real-time data via Google Search

**Image Editing** (`edit_image`):
- Modify existing images with natural language
- Triggered when: Nano Banana ON + 1 image attached
- Change colors, lighting, atmosphere
- Add/remove objects
- Modify backgrounds

**Image Blending** (`blend_images`):
- Merge 2-14 images into one
- Triggered when: Nano Banana ON + 2+ images attached
- Create panoramas
- Combine design elements
- Style transfer

**Key Features**:
- Text rendering in images (posters, logos, diagrams)
- Multiple languages support
- Google Search grounding for real-time data
- Professional camera controls (lighting, focus, depth)
- SSE streaming for real-time image delivery

**API Endpoints** (REST access):
- `POST /api/images/generate` - Generate image(s) from prompt
- `POST /api/images/edit` - Edit existing image
- `POST /api/images/blend` - Blend multiple images
- `GET /api/images/capabilities` - Get model info and pricing

**Chat Integration** (Primary usage):
```
User enables Nano Banana toggle
 ↓
Types prompt: "Create a mountain sunset"
 ↓
Backend routes to ImageService (bypasses Grok)
 ↓
Image generated and streamed to chat
 ↓
Toggle auto-resets (one-shot mode)
```

**Image Editing Flow**:
```
User attaches image via file upload
 ↓
User enables Nano Banana toggle
 ↓
Types edit: "Make the sky purple"
 ↓
Backend detects: 1 image + Nano Banana = edit_image()
 ↓
Edited image streamed to chat
```

**Pricing**:
- 1080p/2K: $0.139 per image
- 4K: $0.240 per image
- Default: 2K (best quality/cost balance)

**Configuration** (`.env`):
```bash
GOOGLE_AI_STUDIO_API_KEY=your_key_here
IMAGE_MODEL=gemini-3-pro-image-preview
IMAGE_DEFAULT_RESOLUTION=2K
IMAGE_ENABLE_SEARCH_GROUNDING=true
```

**Safety Rules**:
- Validate file types (JPG, PNG, GIF, WebP only)
- Enforce 10MB file size limit
- Limit reference images to 14 maximum
- Default to 2K resolution (cost-effective)

**Error Handling**:
- `ImageGenerationError` raised on failures
- API endpoints return proper HTTP status codes
- Comprehensive logging with `[NANO_BANANA]` prefix
- Graceful degradation on API failures

**Tests**: 47+ tests covering:
- ImageService unit tests (22 tests)
- API endpoint tests (17 tests)
- Image upload/routing integration tests (8 tests)

**Conversation Persistence** ( Added 2025-11-26):
- IMAGE conversation type added (`ConversationType.IMAGE`)
- User messages saved with attached image metadata
- Assistant responses saved with image URLs, resolution, cost
- `X-Conversation-ID` header returned for frontend state
- Enables chat history for image generation sessions

---

### 13. Freya Coding Subagent

**Purpose**: Specialized coding agent with RAG-enhanced best practices for code generation, refactoring, debugging, and test writing.

**Status**: **COMPLETE** - All tickets implemented (001-006 + Sandbox)

**Model**: MiniMax-M2 via OpenRouter - `minimaxai/minimax-m2`

**Why MiniMax-M2**:
- **Performance**: Ranked #1 among open-source models for coding
- **Cost**: ~$0.003 per task (vs $0.05 for Claude Sonnet = 17x cheaper)
- **Architecture**: 230B parameters (10B active) with MoE design
- **Context**: 128K tokens (handles large codebases)
- **Reasoning**: Interleaved thinking with `<think>` tags for transparency

**When to Use**:
- User explicitly selects Freya mode in the UI (use_freya toggle)
- User asks to write or generate code
- User needs to refactor existing code
- User wants to debug code issues
- User requests test generation
- Complex multi-file code modifications

**Routing** (User-Selected):
- Freya is **NOT** auto-delegated by Grok - users explicitly select Freya mode
- Similar pattern to Nano Banana (`use_nano_banana` → `use_freya`)
- Request flows directly to `CodingChatService`, bypassing Grok entirely
- Provides cleaner UX with no unexpected handoffs

**Architecture**:
```
┌─────────────────────────────────────────────────────────────┐
│ Frontend UI │
│ User selects "Freya" mode (use_freya=true) │
└──────────────────┬──────────────────────────────────────────┘
 │ (bypasses Grok entirely)
 │
┌──────────────────▼──────────────────────────────────────────┐
│ Freya Coding Agent (MiniMax-M2) │
│ │
│ ┌────────────┐ ┌────────────────┐ ┌──────────────────────┐ │
│ │ ReAct Loop │ │ RAG System │ │ Tool Services │ │
│ │ │ │ │ │ │ │
│ │ • Reasoning│ │ • Best │ │ • read_file │ │
│ │ • Tool Use │ │ Practices │ │ • write_file │ │
│ │ • Self- │ │ • Patterns │ │ (auto-lint!) │ │
│ │ correct │ │ • Examples │ │ (auto-commit!) │ │
│ │ │ │ │ │ • list_directory │ │
│ │ │ │ PostgreSQL + │ │ • search_files │ │
│ │ │ │ pgvector │ │ • execute_command │ │
│ │ │ │ HNSW index │ │ • git_* tools │ │
│ └────────────┘ └────────────────┘ └──────────────────────┘ │
└─────────────────────────────────────────────────────────────┘
```

**RAG System** ( Complete - Ticket 001):

**Database Schema** (`coding_practices` table):
- Vector embeddings (pgvector with HNSW index)
- 18 practice categories (React, FastAPI, Testing, Security, etc.)
- Language/framework filtering
- Usage tracking and success metrics
- User-specific + global practices support

**Practice Categories**:
```python
# Architecture & Design
SOFTWARE_ENGINEERING, ARCHITECTURE, DESIGN_PATTERNS

# Frontend
FRONTEND_DESIGN, REACT_PATTERNS, TAILWIND_DESIGN, ACCESSIBILITY

# Backend
BACKEND_PATTERNS, FASTAPI_PATTERNS, ASYNC_PATTERNS, DATABASE_PATTERNS

# Quality
TESTING, SECURITY, PERFORMANCE, ERROR_HANDLING

# Tools
GIT_WORKFLOW, CI_CD
```

**RAG API Endpoints**:
| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/coding-practices/` | Create practice |
| `POST` | `/api/coding-practices/search` | Semantic search |
| `GET` | `/api/coding-practices/` | List all practices |
| `GET` | `/api/coding-practices/{id}` | Get by ID |
| `PATCH` | `/api/coding-practices/{id}` | Update practice |
| `DELETE` | `/api/coding-practices/{id}` | Delete practice |
| `POST` | `/api/coding-practices/{id}/feedback` | Record usage metrics |
| `GET` | `/api/coding-practices/categories/list` | List categories |

**Key Features** (RAG):
- Vector similarity search using pgvector with HNSW index
- Hybrid filtering by category, language, framework, confidence
- Deduplication (>95% similarity updates existing practice)
- Usage tracking with success rate metrics
- Full-text search index on title + content

**Files**:
- `alembic/versions/006_add_coding_practices_table.py` - Migration
- `app/models/coding_practice.py` - Pydantic models
- `app/services/coding_rag.py` - RAG service
- `app/routers/coding_practices.py` - REST API

**Completed Tickets**:
- Ticket 001: RAG Foundation (coding_practices table, vector search, API)
- Ticket 002: Subagent Core (MiniMax-M2 integration, reasoning preservation, ReAct loop)
- Ticket 003: Direct UI (coding mode toggle, SSE streaming, reasoning block display)
- Ticket 004: Coordinator Integration (historical); routing later standardized to explicit user-selected Freya mode
- Ticket 005: Best Practices Corpus (20 curated docs, ingestion scripts)
- Ticket 006: End-to-End Testing (automated test suite, manual checklist)
- Sandbox Configuration (path validation, security hardening)
- Harness Phase 1: Lint-on-Save Middleware (auto-linting, self-correction)

**Sandbox Configuration** (Security):
- **Purpose**: Restrict Freya's file access to designated directories only
- **Default Path**: `/Users/user/Desktop/Freya`
- **Config Settings**:
 - `coding_agent_sandbox_enabled`: bool (default: True)
 - `coding_agent_allowed_paths`: list[str] (configurable)
- **Path Validation**:
 - Validates before ANY file operation (read, write, list, search)
 - Blocks path traversal attacks (`../` sequences resolved and checked)
 - Expands home directory shortcuts (`~`)
 - Clear error messages on sandbox violations
- **System Prompt**: Freya is informed of workspace restrictions and required to use absolute paths

**UI Access**:
- **Menu Item**: Lightning bolt icon () + "Coding Agent" in the + menu
- **Indicator**: Purple "Coding Agent" text when active (transparent background)
- **Placeholder**: "Ask Freya to write code..." when coding mode enabled
- **Persistence**: Mode stays active until manually disabled (unlike Nano Banana's one-shot)
- **Routing**: Messages go to `/api/chat/coding` instead of `/api/chat/completions`

**ReAct Loop** (Agentic Execution):
- **Max Iterations**: 10 (safety limit)
- **Flow**: LLM call → tool execution → add results to context → repeat until final response
- **Tool Results**: Added to conversation as `role: "tool"` messages with `tool_call_id`
- **Exit Condition**: LLM returns response without tool calls

---

#### Freya Harness Upgrades

The Freya Harness is a series of upgrades to transform Freya from a chat-bot with file access to an autonomous software engineer with professional-grade capabilities.

**Roadmap**: `claude_tickets/coding-subagent/harness-roadmap/freya-harness-roadmap.md`

| Phase | Feature | Status | ROI |
|-------|---------|--------|-----|
| 1 | Lint-on-Save Middleware | Complete | HIGHEST |
| 2 | Git Integration | Complete | HIGH |
| 3 | Test Runner Integration | Planned | HIGH |
| 4 | Code Intelligence (LSP + Tree-sitter) | Planned | MEDIUM |
| 5 | Containerization (Docker) | Future | MEDIUM |

**Phase 1: Lint-on-Save Middleware** ( Complete - 2025-11-25)

Automatic linting of written files with self-correction capability.

**How It Works**:
1. Freya writes a file via `write_file` tool
2. Middleware detects file extension and runs appropriate linter
3. Lint results merged into tool response (`lint_status`, `lint_errors`, `lint_summary`)
4. Freya sees errors and immediately self-corrects

**Supported Linters**:
| Extension | Linter | Install Command |
|-----------|--------|-----------------|
| `.py` | flake8 | `pip install flake8` |
| `.ts`, `.tsx` | tsc | `npm install -g typescript` |
| `.js`, `.jsx` | eslint | `npm install -g eslint` |
| `.json` | Python built-in | (always available) |
| `.yaml`, `.yml` | yamllint | `pip install yamllint` |

**Files**:
- `app/services/lint_middleware.py` - LintMiddleware class, parsers, convenience functions
- `tests/test_lint_middleware.py` - 16 test cases

**Key Features**:
- Async linter execution with 30s timeout protection
- Automatic linter availability detection on startup
- Structured error output (line, column, code, message, severity)
- Graceful skip for unsupported file types or missing linters

**Example Tool Response with Lint Errors**:
```json
{
 "success": true,
 "path": "/Users/patrick/Desktop/Freya/app.py",
 "bytes_written": 1234,
 "lint_status": "ERROR",
 "lint_errors": [
 {"line": 12, "column": 5, "code": "E302", "message": "expected 2 blank lines, found 1"}
 ],
 "lint_summary": "1 error(s) found. Fix before proceeding."
}
```

**System Prompt Update**: Freya is instructed to read lint errors and immediately re-write files with corrections before declaring task complete.

**Phase 2: Git Integration** ( Complete - 2025-11-26)

Branch-based task isolation with auto-commit and rollback capabilities.

**How It Works**:
1. User starts a task → `git_start_task` creates dedicated branch (`freya/task-name-timestamp`)
2. Freya writes files → lint passes → auto-commit with `[Freya] Add/Update filename` message
3. User says "undo" → `git_undo_last_change` performs hard reset to HEAD~1
4. Task complete → `git_finish_task` optionally merges to original branch

**Git Tools**:
| Tool | Description |
|------|-------------|
| `git_start_task` | Create dedicated branch for task |
| `git_commit` | Commit current changes with message |
| `git_undo_last_change` | Rollback last commit (hard reset) |
| `git_status` | Get branch info, modified files, commits ahead |
| `git_diff` | Show diff from reference point |
| `git_finish_task` | Complete task, optionally merge to original branch |

**Files**:
- `app/services/git_service.py` - GitService class, GitTaskContext, tool wrappers
- `tests/test_git_service.py` - 25 test cases

**Key Features**:
- Async git command execution
- Branch name sanitization (spaces → dashes, special chars removed)
- Stash/unstash for uncommitted changes when starting task
- Auto-commit integrated with write_file (after lint passes)
- Non-blocking: git failures don't break file operations

**Example Auto-Commit Flow**:
```
write_file("app.py", content)
 ↓
lint_after_write("app.py") → PASSED
 ↓
git_commit("Update app.py") → {"commit_hash": "abc123", "success": true}
 ↓
Tool response includes: {"git_commit": "abc123", ...}
```

---

**Ticket 004 Details (User-Selected Routing)**:

> **Note**: Auto-delegation from Grok was removed in favor of user-selected routing (2025-11-26).
> The `execute_coding_task` tool no longer exists. Users explicitly select Freya mode.

**Current Routing** (`app/routers/chat.py`):
```python
# Route 1: Nano Banana (use_nano_banana=true)
# Route 2: Freya (use_freya=true) ← NEW
# Route 3: Standard Grok chat

if request.use_freya:
 # Direct to CodingChatService, bypasses Grok entirely
 return StreamingResponse(freya_stream(), ...)
```

**ChatRequest Flags**:
```python
class ChatRequest:
 use_freya: bool = False # Route to Freya coding agent
 language: Optional[str] = None # Target programming language
 framework: Optional[str] = None # Target framework
```

---

**Ticket 005 Details (Best Practices Corpus)**:
- **20 Curated Practices** ingested across 6 categories
- **Categories**: React (6), FastAPI (6), Testing (4), Security (2), Database (2)
- **Format**: Markdown with YAML frontmatter (title, category, language, framework, confidence)
- **Location**: `margot-backend/best-practices/`

**Practice Categories**:
| Category | Count | Languages |
|----------|-------|-----------|
| React Patterns | 4 | TypeScript |
| Accessibility | 1 | TypeScript |
| Tailwind Design | 1 | TypeScript |
| FastAPI Patterns | 3 | Python |
| Async Patterns | 1 | Python |
| Error Handling | 1 | Python |
| Testing | 4 | Python |
| Security | 2 | Python |
| Database Patterns | 3 | Python, SQL |

**Ingestion Scripts**:
- `scripts/ingest_practices.py` - Parse and ingest practices
- `scripts/validate_practices.py` - Test RAG retrieval

**Usage**:
```bash
# Dry run (parse only)
python scripts/ingest_practices.py --dry-run

# Full ingestion
python scripts/ingest_practices.py

# Clear and re-ingest
python scripts/ingest_practices.py --clear

# Validate RAG system
python scripts/validate_practices.py --verbose
```

**Ticket 006 Details (Testing Status)**:
- Current automated coverage is maintained primarily in unit-level suites:
 - `tests/test_coding_agent.py`
 - `tests/test_coding_rag.py`
- Existing manual validation checklist remains at:
 - `tests/e2e/MANUAL_TEST_CHECKLIST.md`
- Legacy coding-subagent e2e test module (`tests/e2e/test_coding_subagent.py`) was removed during test-suite cleanup and is no longer the source of truth.

**Running Tests**:
```bash
# Core coding-agent coverage
./venv/bin/pytest tests/test_coding_agent.py tests/test_coding_rag.py -q
```

**Implementation Plan**: See `claude_tickets/coding-subagent/README.md`

---

### 14. Veo 3.1 Video Generation

**Purpose**: AI video generation using Google's Veo 3.1 model for text-to-video, image-to-video, and video extension

**Status**: **FULLY IMPLEMENTED** (2025-11-28)

**Model**: `veo-3.1-generate-preview` (Veo 3.1) via Google AI Studio

**When to Use**:
- User toggles "Veo 3.1" mode in chat input (play button icon)
- User asks to create, generate, or make a video
- User wants to animate an existing image (attach image + toggle Veo)
- User wants to interpolate between two images (attach 2 images + toggle Veo)
- User needs video content with native AI-generated audio

**Architecture**:
- **Backend Service**: `app/services/video_service.py` - `VideoService` class
- **Chat Routing**: `app/routers/chat.py` - Direct routing when `use_veo=true`
- **Frontend Toggle**: `ChatInput.tsx` - Veo 3.1 toggle button (Play icon)
- **Video Display**: `ChatMessage.tsx` - Renders generated videos with download button

**Core Methods** (3 operations):

**Text-to-Video Generation** (`generate_video`):
- Create videos from text prompts with native audio
- Resolutions: 720p ($0.35/8s), 1080p ($0.50/8s)
- Aspect ratios: 16:9, 9:16
- Durations: 4, 6, or 8 seconds
- Default: 1080p, 8 seconds (highest quality)
- Fast model option: ~20% cheaper, optimized for speed

**Image-to-Video** (`generate_video_from_image`):
- Animate a single image into video
- Triggered when: Veo ON + 1 image attached
- Control animation with text prompt
- Same resolution/duration options

**Frame Interpolation** (`generate_video_from_image` with last_frame):
- Create video between two keyframes
- Triggered when: Veo ON + 2 images attached
- First image = start frame, second image = end frame
- Smooth interpolation with prompt guidance

**Video Extension** (`extend_video`):
- Extend existing Veo-generated videos by 7 seconds
- Input video must be <= 141 seconds
- Output can be up to 148 seconds total
- Only supports 720p resolution

**Key Features**:
- Native audio generation (Veo 3.1 generates audio alongside video)
- High-quality 1080p output at 24fps
- Person generation controls (allow_all, allow_adult, dont_allow)
- Negative prompts for content exclusion
- SSE streaming for real-time status updates
- Download button on generated videos

**Chat Integration** (Primary usage):
```
User enables Veo 3.1 toggle
 ↓
Types prompt: "A cat walking through a garden"
 ↓
Backend routes to VideoService (bypasses Grok)
 ↓
Video generated with audio (1-3 minutes)
 ↓
Video streamed to chat with download option
```

**Image-to-Video Flow**:
```
User attaches image via file upload
 ↓
User enables Veo 3.1 toggle
 ↓
Types prompt: "Make the clouds move slowly"
 ↓
Backend detects: 1 image + Veo = generate_video_from_image()
 ↓
Animated video streamed to chat
```

**Pricing**:
- 720p (8s): $0.35 per video
- 1080p (8s): $0.50 per video
- Fast model: ~20% discount
- Shorter durations: Proportionally cheaper

**Configuration** (`.env`):
```bash
GOOGLE_AI_STUDIO_API_KEY=your_key_here
```

**Safety Rules**:
- Person generation controls for content safety
- Negative prompts to exclude unwanted content
- 10-minute timeout for generation (60 polls at 10s intervals)
- Graceful error handling with user-friendly messages

**Error Handling**:
- `VideoGenerationError` raised on failures
- SSE error events for real-time feedback
- Comprehensive logging with `[VEO]` prefix
- Automatic timeout handling

**Frontend Features**:
- Blue indicator when Veo mode active
- Video player with native controls
- Download button (top-right, appears on hover)
- Clean UI without metadata overlays

---

### 15. Browser Agent - Agentic Browser Control

**Purpose**: Intelligent browser automation using the Ralph Loop pattern for reliable multi-step web tasks. Controls the user's Chrome browser via Playwright MCP with fresh context each iteration.

**Status**: **MAJOR REFACTOR** (2025-01-12) + **Deterministic Easy Apply** (2026-02-03) + **Modal-Only DOM Snapshot + Location Autofill** (2026-02-04)

**Model**: Browser loop model is runtime-configured via `settings.browser_model` (default `google/gemini-3-flash-preview`) with `settings.browser_model_fallback` (default `google/gemini-2.5-flash`), while orchestration/decomposition uses `x-ai/grok-4.1-fast`.

**When to Use**:
- User toggles "Browser Control" mode in chat input (globe icon)
- User's message starts with `[BROWSER CONTROL MODE]`
- User asks to do something on a website (navigate, click, fill forms, search)
- Multi-step web workflows like LinkedIn job applications

**When NOT to Use**:
- Task requires native Mac apps (use `mac_control` instead)
- An API tool exists for the task (use `gmail_send` instead of opening Gmail)
- Simple information lookup (use `web_search`)

**Runtime Routing**:
- `app/mcp/tools/browser_control.py` routes LinkedIn and Google Drive/Sheets tasks to `RalphBrowserAgent`.
- Non-LinkedIn/non-Google browser tasks route to `BrowserAgentV2`.

**Scheduled Task Recovery (PageSpeed -> Sheets)**:
- Chat no longer auto-routes PageSpeed prompts to deterministic backend writeback.
- For scheduled tasks, executor applies write-verification guardrails first; when PageSpeed workflows fail verification/timeout, it invokes deterministic backend workflow in the same pass.
- Deterministic workflow steps remain: PageSpeed fetch -> JSON save -> Drive/Sheet resolve -> Sheets write -> Sheets readback verification.
- On failure it returns: `FAIL_AT_STEP + exact reason + last successful step`.
- If target tab uses `Template v2` headers (`A1:V1`), write range auto-expands from `A2:G6` to `A2:V6` and uses `Template v2` row shape/reference (`'Template v2'!A2:V2`).

**Architecture** - Ralph Wiggum Loop Pattern (BROWSER-015):
```
┌─────────────────────────────────────────────────────────────┐
│ BrowserOrchestrator │
│ │
│ OrchestrationPlan: "Apply to 3 jobs" │
│ ├─ Cycle 1: [find_job] → [apply] → [return_to_list] │
│ ├─ Cycle 2: [find_job] → [apply] → [return_to_list] │
│ └─ Cycle 3: [find_job] → [apply] → [return_to_list] │
│ │
│ Progress: completed=2, total=3 │
└──────────────────────────┬──────────────────────────────────┘
 │
 ▼
┌─────────────────────────────────────────────────────────────┐
│ RalphLoop │
│ (Fresh context each iteration) │
│ │
│ ┌──────────────────────────────────────────────────────┐ │
│ │ 1. OBSERVE: Get page snapshot (NO HISTORY) │ │
│ │ • Modal-aware filtering (extracts dialog only) │ │
│ │ • Strips console noise, truncates to 40K chars │ │
│ └──────────────────────────────────────────────────────┘ │
│ │ │
│ ▼ │
│ ┌──────────────────────────────────────────────────────┐ │
│ │ 2. VERIFY: Check success criteria │ │
│ │ • LLM-based verification (YES/NO) │ │
│ │ • Exit loop early if criteria met │ │
│ └──────────────────────────────────────────────────────┘ │
│ │ │
│ ▼ │
│ ┌──────────────────────────────────────────────────────┐ │
│ │ 3. DECIDE: LLM picks ONE action │ │
│ │ • Fresh reasoning (no message history) │ │
│ │ • Skill context injected │ │
│ │ • Blacklisted elements excluded (BROWSER-016) │ │
│ └──────────────────────────────────────────────────────┘ │
│ │ │
│ ▼ │
│ ┌──────────────────────────────────────────────────────┐ │
│ │ 4. EXECUTE: Run action with verification │ │
│ │ • ActionVerifier checks effect │ │
│ │ • LoopDetector catches repetition │ │
│ │ • FallbackStrategy tries alternatives │ │
│ └──────────────────────────────────────────────────────┘ │
│ │ │
│ ▼ │
│ Repeat until success or limits │
└─────────────────────────────────────────────────────────────┘
```

**Key Components**:
- **Ralph Loop**: `app/services/browser_control/ralph_loop.py` - Core stateless loop implementation
- **Orchestrator**: `app/services/browser_control/orchestrator.py` - Multi-loop orchestration with progress tracking
- **Agent**: `app/services/browser_control/agent.py` - `BrowserAgent` class, task decomposition, tool execution
- **Tool Definition**: `app/mcp/tools/browser_control.py` - Coordinator tool interface (default count: 1)
- **Connection**: `app/services/browser_control/connection.py` - Chrome CDP connection check
- **Playwright Client**: `app/mcp/playwright_client.py` - MCP server communication
- **Skills Registry**: `app/services/browser_control/skills/registry.py` - Skill discovery & directory
- **Internal Tools**: `app/services/browser_control/tools.py` - load_browser_skill, read_local_file
- **Verification**: `app/services/browser_control/verification.py` - Action verification layer (BROWSER-016 click trust, with explicit Easy Apply dialog verification)
- **Loop Detector**: `app/services/browser_control/loop_detector.py` - Detects repetitive patterns
- **Fallbacks**: `app/services/browser_control/fallbacks.py` - Alternative action strategies
- **Frontend Toggle**: `ChatInput.tsx` - Browser control mode toggle

**Core Classes**:

**RalphLoop** (`ralph_loop.py`):
```python
@dataclass
class LoopConfig:
 task: str # What to do
 success_criteria: str # How to verify success
 max_iterations: int = 15 # Loop limit
 timeout_seconds: int = 300 # Overall timeout
 model: str = settings.browser_model
 fallback_model: Optional[str] = settings.browser_model_fallback
 skill_context: Optional[str] = None
```
- Fresh context each iteration (browser IS the memory)
- Modal-only snapshot extraction using live DOM (LinkedIn Easy Apply)
- Deterministic Easy Apply click path (LLM bypass when button is visible)
- DOM-first Easy Apply click with iframe + shadow DOM scan + scroll retry
- Automatic LinkedIn "Location (city)" autofill from `user_config.USER_PROFILE["location"]`
- LinkedIn tab selection pinning per iteration to avoid wrong-tab actions
- Element blacklisting after repeated failures (BROWSER-016)
- Integrates ActionVerifier, LoopDetector, FallbackStrategy

**BrowserOrchestrator** (`orchestrator.py`):
```python
@dataclass
class OrchestrationPlan:
 goal: str
 loops: List[LoopTask]
 repeat_count: int = 1 # For "apply to N jobs"
 failure_mode: FailureMode # FAIL_FAST, SKIP_CYCLE, CONTINUE
 min_success_rate: float # 0.5 = 50% success acceptable
```
- Manages sequences of Ralph Loops
- Tracks `completed_cycles` / `total_cycles` for application counting
- Pre-built plans: `linkedin_apply_plan()`, `pagespeed_audit_plan()`

**Modal-Only Filtering** (BROWSER-015 fix):
```python
# In _truncate_snapshot():
# Extracts ONLY modal content when LinkedIn Easy Apply dialog is open
modal_match = re.search(
 r'(dialog\s+"[^"]+".*?Dialog content start\..*?Dialog content end\.)',
 text, re.DOTALL | re.IGNORECASE
)
```
- Prevents LLM confusion from seeing background elements
- Primary extraction uses live DOM dialog scraping; snapshot regex is a fallback
- LinkedIn modal markers: `Dialog content start.` → `Dialog content end.`
- Filters 60K+ chars of background, passes ~5-10K of modal content

**Deterministic Easy Apply Click** (2026-02-03):
- When LinkedIn job pages show "Easy Apply" and no dialog is open, the loop bypasses the LLM and forces an Easy Apply click.
- DOM-first click path searches top-level DOM, same-origin iframes, shadow DOM, and right-panel candidates (score-based selection).
- If no candidates found, a built-in scroll + rescan is attempted.
- Verification requires an Easy Apply dialog marker; failure triggers visual fallback.

**LinkedIn Modal Autofill** (2026-02-04):
- If the Easy Apply modal is open and "Location (city)" is empty, the loop auto-fills from `user_config.USER_PROFILE["location"]` (default: "Bradenton, Florida").
- Autofill occurs before LLM action selection to reduce form stalls.

**LinkedIn Tab Pinning** (2026-02-04):
- Orchestrator re-selects the LinkedIn Jobs tab each loop iteration (if present).
- Prevents actions on background tabs after OAuth/login popups or new tabs.

**Job Count Extraction** (`agent.py`):
```python
def _extract_job_count(self, task: str) -> int:
 # Parses "apply to one job", "apply to 5 jobs", etc.
 # Returns 1 as safe default
```

**Available Browser Tools** (via Playwright MCP):
- `browser_navigate`: Go to a URL
- `browser_click`: Click element (requires `ref` and `element` params)
- `browser_type`: Type into field (requires `ref`, `element`, `text` params)
- `browser_press_key`: Press keyboard key (Enter, Tab, Escape, etc.)
- `browser_select_option`: Select from dropdown
- `browser_snapshot`: Get page accessibility tree
- `browser_take_screenshot`: Take visual screenshot (used by visual fallback)
- `browser_wait_for`: Wait for text/element to appear
- `browser_tab_*`: Tab management (new, close, list, select)

**Configuration**:
- Loop iterations: 15 max per loop (configurable)
- Loop timeout: 300 seconds (5 minutes)
- Snapshot size: 40K chars max (modal filtering reduces further)
- Element blacklist limit: 5 (hard break after too many failures)
- Default job count: 1 (safe default, extracts from task text)

**Skills Framework V2** (BROWSER-006, SKILLS-001):

A unified, intelligent skill selection system with weighted scoring, token budget management, and agent-aware filtering. Skills provide site-specific knowledge (selectors, workflows, gotchas) that are automatically selected based on task content and URL context.

**Current Runtime Notes**:
- Canonical skill root is `margot-backend/skills/` (configured by `settings.skills_dir`, default `"skills"`).
- February browser skills were migrated into backend canonical `skills/` (31 added skill folders).
- Skills V2 remains feature-flagged via `enable_skills_v2` (default: `False` in code); when enabled, selection/injection can run in coordinator chat, browser-control flows, and scheduled-task execution.

**Architecture**:
- **Types**: `app/services/skills/types.py` - Core dataclasses and enums
- **Selector**: `app/services/skills_selector.py` - Weighted scoring and selection
- **Manager**: `app/services/skills_manager.py` - Skill discovery and loading
- **API**: `app/routers/skills.py` - REST endpoints for management

**Agent Types**:
```python
class AgentType(Enum):
 BROWSER = "browser" # Browser automation tasks
 COORDINATOR = "coordinator" # General orchestration
 DESKTOP = "desktop" # Desktop file operations
 RESEARCH = "research" # Research tasks
```

**Scoring Weights**:
| Match Type | Weight | Description |
|------------|--------|-------------|
| trigger_exact | 100 | Full phrase match in task |
| trigger_partial | 40 | 60%+ words match |
| domain_match | 80 | URL domain matches skill domain |
| url_pattern | 60 | URL matches glob pattern |
| tag_match | 20 | Tag word appears in task |

**Skill Selection Flow**:
```
Task + URL → Score all skills → Filter by agent type →
Sort by score → Apply token budget → Return SelectedSkills
```

**Skill Frontmatter** (`skills/<name>/SKILL.md`):
```yaml
---
name: linkedin-jobs
description: LinkedIn job search and Easy Apply automation
homepage: https://www.linkedin.com/jobs/
primary_env:
requires:
 env: []
 bins: []
 any_bins: []
 os: []
 connections: []
install: []
agent_types: [browser]
triggers:
 - search for jobs
 - find jobs on linkedin
 - apply to jobs
domains:
 - linkedin.com
url_patterns:
 - /jobs/**
 - /in/*/jobs
tags:
 - employment
 - job-search
max_context_tokens: 1500
allowed_tools:
 - browser_navigate
 - browser_click
 - browser_type
force_inject: false
available_only: false
---
```

**Metadata & Validation**:
- Unknown frontmatter fields are rejected; use `metadata` for vendor-specific data.
- `homepage` and `primary_env` must be strings.
- `requires.bins` = all required binaries; `requires.any_bins` = at least one required binary.
- `requires.connections` values: `marketing`, `productivity`, `custom` (source: `margot-backend/app/mcp/google_cloud_client.py`).
- Nested lists are strict (no implicit string → list coercion for nested fields).

**Skill Scaffolding**:
- Init script: `python scripts/init_skill.py my-skill --resources scripts,references,assets`
- Template: `margot-backend/scripts/templates/skill/SKILL.md`
- Defaults to `settings.skills_dir` when available; otherwise `margot-backend/skills`
- Validation runs by default; use `--no-validate` to skip
- Package for sharing: `python scripts/package_skill.py skills/my-skill --out dist`

**Token Budget Management**:
- Selector default budget constant: 2000 tokens
- Backend configured injection budget (`skill_inject_budget_tokens`): 3000 tokens
- Max per skill: 1500 tokens (configurable via `max_context_tokens`)
- Automatic truncation at paragraph/sentence boundaries
- Skills selected in score order until budget exhausted

**Re-evaluation Policy** (in BrowserAgent):
```python
@dataclass
class SkillReevalPolicy:
 on_domain_change: bool = True # Re-eval when URL domain changes
 on_consecutive_failures: int = 3 # Re-eval after N failures
 on_tool_not_found: bool = True # Re-eval when tool not in allowed_tools
```

**API Endpoints**:
- `GET /skills` - List all skills (optional `?agent_type=` filter)
- `GET /skills/{name}` - Get skill details
- `POST /skills` - Create new skill
- `PUT /skills/{name}` - Update skill content
- `DELETE /skills/{name}` - Delete skill
- `POST /skills/debug-select` - Debug skill selection with scoring details
- `POST /skills/refresh` - Rediscover skills from disk

**Integration** (Browser Agent):
```python
# In BrowserAgent.__init__
self._current_skill_selection = self._select_skills_for_task(task, url)

# During execution - re-evaluate on domain change
if self._should_reeval_skills(url):
 self.reeval_skills(task, url)

# Skill context injected into loop prompt
skill_context = self._build_skill_context(self._current_skill_selection)
```

**Reliability Layers** (BROWSER-007/008/016):
- **ActionVerifier**: Checks if actions worked (returns `{verified, assumed, details}` dict)
- **LoopDetector**: Detects `same_action` (3x), triggers element blacklisting
- **FallbackStrategy**: Tries alternatives when actions fail (Enter key, different selector)
- **Element Blacklisting** (BROWSER-016): Tracks failed element refs, tells LLM to avoid them
- **Modal Filtering**: Extracts only dialog content when LinkedIn Easy Apply modal is open
- **Deterministic Easy Apply**: LLM bypass + DOM-first click for Easy Apply when visible

**Application Tracking**:

The orchestrator tracks successful applications:
```
Logs show:
[BROWSER] LinkedIn apply plan: count=1, query='junior AI developer'
[ORCHESTRATOR] ✓ Cycle 1 completed successfully (1/1 applications)
[ORCHESTRATOR] === FINAL RESULT: 1/1 applications completed ===
[BROWSER] Task result: success=True, completed=1/1
```

Return value includes:
```python
{
 "success": True,
 "result": "Completed 1/1 cycles. Loops: 3 succeeded, 0 failed.",
 "completed": 1, # Number of successful applications
 "total": 1, # Target count
 "details": [...] # Per-loop breakdown
}
```

**Chrome Connection**:
- Requires Chrome with CDP enabled on port 9222
- Launch command: `margot-chrome` (alias)
- Or: `/Applications/Google\ Chrome.app/Contents/MacOS/Google\ Chrome --remote-debugging-port=9222 --user-data-dir="$HOME/.margot-chrome"`
- Separate profile preserves user's main Chrome session

**Example Flow** - LinkedIn Job Application:
```
User enables Browser Control toggle
 ↓
Types: "Apply to one junior AI developer job with easy apply"
 ↓
Backend routes to BrowserAgent
 ↓
_extract_job_count() → returns 1
linkedin_apply_plan() → creates OrchestrationPlan with 3 loops:
 - find_job: Find Easy Apply job
 - apply: Complete application form
 - return_to_list: Close modal, return to results
 ↓
BrowserOrchestrator.execute_plan() starts Cycle 1:
 ↓
 RalphLoop "find_job" (max 5 iterations):
 Iteration 1: browser_navigate → linkedin.com/jobs
 Iteration 2: browser_type → "junior AI developer"
 Iteration 3: browser_press_key → Enter
 Iteration 4: browser_click → first Easy Apply job
 → Success criteria met ✓
 ↓
 RalphLoop "apply" (max 20 iterations):
 [RALPH] Modal detected, focusing on 8432 chars of modal content
 Iteration 1: browser_click → "Next" button
 Iteration 2: browser_click → "Next" button
 Iteration 3: browser_click → "Submit application"
 → Success criteria met ✓
 ↓
 RalphLoop "return_to_list" (max 3 iterations):
 Iteration 1: browser_click → "Dismiss" button
 → Success criteria met ✓
 ↓
[ORCHESTRATOR] ✓ Cycle 1 completed successfully (1/1 applications)
 ↓
Return: {"success": true, "completed": 1, "total": 1}
```

**Error Handling**:
- Chrome not connected: Returns instructions to launch Chrome
- Max iterations: Loop exits, orchestrator handles failure mode
- Element blacklisting: After 5 failed elements, loop gives up
- Timeout: `asyncio.wait_for` enforces 5-minute timeout per loop

**Frontend Features**:
- Globe icon toggle for browser control mode
- `[BROWSER CONTROL MODE]` prefix auto-added to messages
- Progress callbacks for real-time updates
- Chrome connection status indicator

**Safety Rules**:
- Only controls user's own Chrome browser
- User sees all actions happening in real-time
- No hidden automation - full transparency
- Respects site login states (uses user's sessions)
- Default to 1 job application (safe default)

**Model Selection Strategy**:
| Component | Model | Reason |
|-----------|-------|--------|
| Loop iterations | `settings.browser_model` (default: `google/gemini-3-flash-preview`) | Runtime-configurable browser control model |
| Success verification | `settings.browser_model` / fallback | Keeps verification aligned with loop model |
| Task decomposition | `x-ai/grok-4.1-fast` | Complex reasoning |
| Cover letter | claude-sonnet-4 | Quality matters |

**Cost Estimate**: Variable by configured models and provider pricing; use OpenRouter usage logs for current cost.

---

## Research Tiers

Margot offers three research capabilities:

| Feature | Standard Margot | Light Research V2 | Deep Research V2 |
|---------|-----------------|-------------------|------------------|
| Architecture | 1 (Grok) | Subtopic-based pipeline | 4 independent researchers |
| Research depth | Single perspective | Subtopic decomposition | Angle-based complete research |
| Qualifying questions | No | No | Yes (when needed) |
| Cross-pollination | N/A | No | Yes (Round 2) |
| Source credibility | Basic | Basic | Required (4-tier) |
| Criticism search | Optional | Optional | Required |
| Report format | Varies | Built-in `to_markdown()` | Structured with consensus |
| Synthesis | N/A | Automatic | Consensus/disagreement analysis |
| Est. time | 5-15s | 30-90s | 90-180s |
| Est. cost | ~$0.001 | ~$0.01 | ~$0.016 |
| Best for | Quick questions | Comprehensive subtopic research | Thorough research |

### Standard Chat
- Single model (Grok 4.1 Fast)
- Tool access for real-time data
- Best for: Quick questions, tasks, conversations

### Light Research V2
- Subtopic-based pipeline: Planning → Research → Synthesis
- Parallel subtopic researchers with granular progress events
- ~$0.01 per query
- Best for: Comprehensive research with automatic report formatting

### Deep Research V2
- 4 independent researchers with dynamic angle assignment
- Qualifying questions for ambiguous queries
- Cross-pollination between agents (Round 2)
- Required criticism searches and source credibility (4-tier)
- Real-time streaming of agent reports
- ~2-3 minutes, ~$0.016 per query
- Best for: Thorough research, academic topics, complex questions

---

### 16. Deep Research V2 - Premium Multi-Agent Research System

**Purpose**: Premium tier research with 4 independent researcher agents, qualifying questions, dynamic angle assignment, cross-pollination between agents, and comprehensive synthesis with consensus/disagreement analysis.

**Status**: **IMPLEMENTED** (2025-11-30)

> **Note**: Deep Research V2 is the premium tier, above Light Research V2. It provides the most thorough research with required criticism searches, source credibility assessment, and cross-pollination between agents.

**Architecture**: Four independent researchers with dynamic angle assignment:

```
┌─────────────────────────────────────────────────────────────────────────┐
│ Deep Research V2 Orchestrator │
│ (x-ai/grok-4.1-fast) │
│ │
│ Phase 1: Query Analysis → Clarification Questions (if ambiguous) │
│ Phase 2: Generate 4 Research Angles → Assign to Agents │
│ Phase 3: Round 1 - Independent Research (parallel) │
│ Phase 4: Summary Extraction │
│ Phase 5: Round 2 - Cross-Pollination (parallel) │
│ Phase 6: Final Synthesis │
└────────────────────────────────┬────────────────────────────────────────┘
 │
 ┌────────────────────────┼────────────────────────────────────────┐
 │ │ │ │
┌───────▼───────┐ ┌──────────────▼──────────────┐ ┌───────▼───────┐ ┌─────▼─────────┐
│ Researcher │ │ Researcher │ │ Researcher │ │ Researcher │
│ Alpha │ │ Beta │ │ Gamma │ │ Delta │
│ (Grok 4.1) │ │ (Grok 4.1) │ │ (Grok 4.1) │ │ (Grok 4.1) │
│ │ │ │ │ │ │ │
│ Balanced │ │ Fast iteration │ │ Efficient │ │ Fast │
│ research │ │ Broad coverage │ │ analysis │ │ comprehensive │
└───────────────┘ └──────────────────────────────┘ └───────────────┘ └───────────────┘
 │
 ┌────────────▼────────────┐
 │ x-ai/grok-4.1-fast │
 │ (Final Synthesis) │
 │ │
 │ • Consensus points │
 │ • Key insights │
 │ • Disagreements │
 │ • Final report │
 └──────────────────────────┘
```

**Research Phases**:

| Phase | Name | Description | Duration |
|-------|------|-------------|----------|
| 1 | Qualifying | Analyze query complexity, ask clarifying questions if needed | ~5s |
| 2 | Angle Generation | Generate 4 distinct research angles tailored to the query | ~10s |
| 3 | Round 1 | 4 agents research their angles independently in parallel | ~60-90s |
| 4 | Summary Extraction | Extract key findings from each agent for cross-pollination | ~10s |
| 5 | Round 2 | Agents review each other's summaries, find connections | ~30s |
| 6 | Synthesis | Combine all findings into final report with analysis | ~15s |

**Agent Specifications**:

| Agent | Model | Role | Strengths |
|-------|-------|------|-----------|
| **Alpha** | `x-ai/grok-4.1-fast` | Balanced Research | Strong reasoning, structured analysis |
| **Beta** | `x-ai/grok-4.1-fast` | Fast Iteration | Broad coverage, quick exploration |
| **Gamma** | `x-ai/grok-4.1-fast` | Efficient Analysis | Strong reasoning, comprehensive |
| **Delta** | `x-ai/grok-4.1-fast` | Fast Comprehensive | Deep analysis, expert synthesis |
| **Orchestrator** | `x-ai/grok-4.1-fast` | Query Analysis & Synthesis | 2M context, angle generation |
| **Synthesis** | `x-ai/grok-4.1-fast` | Final Report | Consensus/disagreement analysis |

**Model Requirements for Tool Calling**:
Research agents require models that reliably execute (not simulate) tool calls via OpenRouter:
- **Reliable**: Grok, OpenAI (GPT-4o, GPT-4o-mini), Anthropic Claude, Google Gemini, some Mistral variants
- **Unreliable**: DeepSeek (simulates tool calls instead of executing), many open-source models

DeepSeek models tend to "role-play" tool usage - generating fake placeholder results like `https://www.example.com/article1` instead of actually calling the web_search function. This produces hallucinated research data.

**Research Requirements**:
- **Searches**: 5-12 per agent
- **Criticism Search**: Required (at least 1 counterargument search)
- **Source Credibility**: Required (4-tier assessment)
- **Report Length**: 500-1500 words per agent
- **Cross-References**: Round 2 connections between agents

**Source Credibility Tiers**:

| Tier | Name | Examples | Weight |
|------|------|----------|--------|
| 1 | Primary/Official | Official docs, research papers, gov sites | 1.0 |
| 2 | Expert/Reputable | Technical blogs, industry reports, reputable news | 0.8 |
| 3 | Community/Secondary | Forums, social media, user content | 0.5 |
| 4 | Unreliable/Unknown | Unknown sources, suspected bias, outdated | 0.2 |

**When to Use**:
- User selects "Deep Research" option in chat menu
- Complex research topics requiring thorough analysis
- Academic or technical questions needing multiple perspectives
- Topics where consensus/disagreement analysis is valuable
- Queries that benefit from qualifying questions

**Integration**:
- Deep research is triggered via the main chat endpoint (`/api/chat/completions`) with `use_deep_research_v2: true`
- Progress events stream via SSE alongside normal chat responses
- `useChat` hook tracks progress state (`deepResearchV2Progress`)
- `DeepResearchV2Progress` component renders between user query and assistant response
- Real-time streaming of agent reports under each research angle
- Final report includes synthesis with consensus points and disagreements

**Performance Targets**:

| Metric | Target |
|--------|--------|
| Total research time | 90-180 seconds |
| Per-agent timeout | 120 seconds |
| Total timeout | 300 seconds (5 min) |
| Searches per agent | 5-12 |
| Report words per agent | 500-1500 |
| Criticism searches | ≥1 per agent |

**Cost Estimates** (per research query):

| Component | Model | Est. Tokens | Cost |
|-----------|-------|-------------|------|
| Orchestrator | Grok 4.1 Fast | ~10K | ~$0.005 |
| Agent Alpha | Grok 4.1 Fast | ~15K | ~$0.008 |
| Agent Beta | Grok 4.1 Fast | ~15K | ~$0.008 |
| Agent Gamma | Grok 4.1 Fast | ~15K | ~$0.008 |
| Agent Delta | Grok 4.1 Fast | ~15K | ~$0.008 |
| Synthesis | Grok 4.1 Fast | ~20K | ~$0.010 |
| Worker (compression) | GPT-4o-mini | ~30K | ~$0.005 |
| **Total** | | ~120K | **~$0.05** |

**API Endpoints**:
- `POST /api/deep-research-v2/start` - Start research (returns research_id)
- `POST /api/deep-research-v2/continue` - Continue after clarification (research_id, user_response)
- `GET /api/deep-research-v2/{id}/stream` - SSE progress stream
- `GET /api/deep-research-v2/{id}/status` - Current status
- `GET /api/deep-research-v2/{id}/report` - Final report
- `GET /api/deep-research-v2/health` - Health check
- Via chat: `POST /api/chat/completions` with `use_deep_research_v2: true`

**SSE Event Types**:

| Event | Description | Data |
|-------|-------------|------|
| `deep_v2_qualifying` | Query analysis starting | research_id, query |
| `deep_v2_clarification` | Clarification questions needed | research_id, questions[], message |
| `deep_v2_angles_generated` | Research angles created | angles array, reasoning |
| `deep_v2_round1_started` | Round 1 beginning | agent count |
| `deep_v2_agent_started` | Agent began research | agent_id, model, angle_title |
| `deep_v2_agent_search` | Agent performed search | agent_id, query, search_count, source_count |
| `deep_v2_agent_source` | Agent found source | agent_id, url, title, credibility |
| `deep_v2_agent_finding` | Agent extracted finding | agent_id, claim, confidence |
| `deep_v2_agent_report_chunk` | Report streaming chunk | agent_id, chunk, total_length |
| `deep_v2_agent_complete` | Agent finished | agent_id, searches, sources, word_count |
| `deep_v2_round1_complete` | All agents finished Round 1 | summary stats |
| `deep_v2_summaries_extracted` | Summaries ready for Round 2 | summaries |
| `deep_v2_round2_started` | Cross-pollination starting | - |
| `deep_v2_round2_agent_started` | Agent starting Round 2 | agent_id |
| `deep_v2_round2_agent_complete` | Agent finished Round 2 | connections |
| `deep_v2_round2_complete` | Cross-pollination done | cross_refs |
| `deep_v2_synthesizing` | Final synthesis starting | - |
| `deep_v2_complete` | Research finished | full report, agent_reports |
| `deep_v2_error` | Error occurred | error message |

**Clarification Questions Flow**:
When the orchestrator determines a query is ambiguous, it sends clarification questions:
1. Backend emits `deep_v2_qualifying` → `deep_v2_clarification` with questions
2. Frontend displays questions with input textarea and "Continue Research" button
3. User responds via `POST /api/deep-research-v2/continue` with research_id and user_response
4. Backend continues with `deep_v2_angles_generated` and proceeds to Round 1

**Backend Files**:
- `app/services/deep_research_v2/config.py` - Agent and orchestrator configuration
- `app/services/deep_research_v2/models.py` - Pydantic models for state, events, reports
- `app/services/deep_research_v2/main_orchestrator.py` - Phase orchestration, parallel execution
- `app/services/deep_research_v2/orchestrator.py` - Query analysis and angle generation
- `app/services/deep_research_v2/researcher_agent.py` - Independent researcher with ReAct loop
- `app/services/deep_research_v2/tool_access.py` - Read-only tool filter and execution guard
- `app/services/deep_research_v2/search_strategy.py` - Search query generation strategies
- `app/services/deep_research_v2/source_assessor.py` - Source credibility assessment
- `app/services/deep_research_v2/insight_generator.py` - Insight extraction
- `app/services/deep_research_v2/summary_extractor.py` - Summary extraction for cross-pollination
- `app/services/deep_research_v2/cross_pollination.py` - Round 2 cross-reference logic
- `app/services/deep_research_v2/synthesis_service.py` - Final synthesis generation
- `app/services/deep_research_v2/worker_service.py` - GPT-4o-mini compression for all search tools (70-85% token savings)
- `app/services/deep_research_v2/prompt_manager.py` - Prompt templates
- `app/routers/deep_research_v2.py` - API router
- `app/routers/chat.py` - Chat endpoint with deep research V2 integration

**Frontend Files**:
- `src/hooks/useChat.ts` - Main chat hook with deep research V2 progress state and `continueDeepResearchV2()`
- `src/components/DeepResearchV2Progress.tsx` - Real-time progress display with clarification input
- `src/components/DeepResearchV2Progress.css` - Progress component styling
- `src/components/research/v2/types.ts` - TypeScript types and model display names

**Real-Time Progress Display**:
When deep research V2 is active, `DeepResearchV2Progress` component shows:
- **Header**: Query being researched, total sources/findings/elapsed time
- **Phase Progress**: Current phase with progress bar and description
- **Research Angles Overview**: Compact 4-column grid with angle titles, descriptions, and status indicators
- **Agent Research Reports**: 4 vertical columns showing full Round 1 reports from each agent:
 - Column header with status indicator, angle title, and model name
 - Metrics bar showing searches, sources, and word count
 - Full markdown-rendered report content (scrollable)
 - Placeholder states for pending/running/error agents
- Status indicators: pending (gray dot), running (green spinner), complete (green checkmark), error (red X)
- Unified logo green color (`rgb(34, 197, 94)`)
- Glass aesthetic with backdrop blur
- Responsive layout: 4 cols → 2 cols (≤1400px) → 1 col (≤768px)

**Researcher Agent Behavior**:
Each researcher follows a 5-phase methodology:
1. **Orientation** (~10%): Understand the angle, plan approach
2. **Discovery** (~30%): Broad searches to map the landscape
3. **Deep Dive** (~40%): Targeted searches on key findings
4. **Critical Analysis** (~15%): Required counterargument/criticism search
5. **Synthesis** (~5%): Generate report with findings, sources, gaps

**Cross-Pollination (Round 2)**:
After Round 1, agents receive summaries of other agents' findings and:
- Look for connections (supports, contradicts, extends, questions)
- Perform up to 3 additional searches to verify connections
- Add cross-references to their reports
- Identify contradictions that need resolution

**Worker Service (Token Compression)**:

The worker service uses GPT-4o-mini to compress search results before they reach the main researcher agents (Grok). This reduces input tokens by 70-85% while preserving key information.

**How it works**:
```
Search Tool Result → GPT-4o-mini (compression) → Compressed JSON → Grok (researcher)
 ~$0.001 per result 300-500 tokens Saves 5,000-15,000 tokens
```

**Compressed output structure**:
```json
{
 "title": "Page title",
 "url": "https://...",
 "date": "2024-01-15",
 "source_tier": "tier_1",
 "credibility_notes": "Peer-reviewed journal article",
 "stance": "Supports the hypothesis with strong evidence",
 "key_claims": ["Specific claim 1", "Claim with data: 85% success rate"],
 "entities": ["Organization X", "Dr. Smith", "Technology Y"],
 "relevance_score": 0.85
}
```

**Source-Specific Extraction**:

All 6 search tools are compressed with tailored extraction prompts:

| Tool | Default Tier | Extraction Focus |
|------|--------------|------------------|
| `web_search` | tier_2/tier_3 | General factual claims with evidence |
| `search_arxiv` | tier_1 | Methodology, results, p-values, limitations, baselines |
| `search_pubmed` | tier_1 | Study design, sample size, effect sizes, clinical implications |
| `search_stackexchange` | tier_3 | Accepted answers, vote counts, code examples |
| `lookup_wikipedia` | tier_2 | Definitions, citations, citation-needed flags |
| `search_news` | tier_2 | Publication date, original reporting, outlet credibility |

**Code flow**:
```python
# researcher_agent.py
if tool_name in SEARCH_TOOLS: # All 6 tools
 result = await self._compress_search_results(result, query, tool_name)

# _compress_search_results passes source_type to worker
compressed = await self.worker.compress_web_results_batch(
 results=items,
 query_context=query_context,
 source_type=tool_name, # Triggers source-specific prompt
)
```

**Token savings example** (single research session with 40 searches):
- Without compression: ~200,000 input tokens to Grok (~$0.06)
- With compression: ~40,000 input tokens to Grok (~$0.012) + ~$0.04 worker costs
- Net savings: ~$0.008 per session + faster response times

**Configuration** (`worker_service.py`):
```python
@dataclass
class WorkerConfig:
 model: str = "openai/gpt-4o-mini"
 max_tokens: int = 800
 temperature: float = 0.2
 enabled: bool = True
 compress_threshold: int = 2000 # Skip if content < threshold
 max_content_chars: int = 15000 # Truncate before sending
 parallel_limit: int = 5 # Max concurrent worker calls
```

---

### 17. Light Research V2 - Subtopic-Based Research System

**Purpose**: Fast, cost-effective research (~$0.01 per query) using a subtopic-based approach that decomposes queries into focused research areas, researches them in parallel, and synthesizes findings into a comprehensive report.

**Status**: **V2 IMPLEMENTED** (2025-01-20)

> **Note**: Light Research V2 replaces the previous 4-agent system (Explorer, Analyst, Synthesizer, Specialist) with a simpler subtopic-based pipeline that provides granular progress events and built-in report formatting.

**Architecture**: Three-phase pipeline with parallel subtopic research:

```
┌─────────────────────────────────────────────────────────────────────────┐
│ Light Research Orchestrator V2 │
│ (LightResearchOrchestrator) │
└────────────────────────────────┬────────────────────────────────────────┘
 │
 ┌────────────▼────────────┐
 │ PLANNING PHASE │
 │ (Grok 4.1 Fast) │
 │ │
 │ • Query decomposition │
 │ • Subtopic generation │
 │ • Search query planning │
 └────────────┬────────────┘
 │
 ┌────────────────────────┼────────────────────────────────────┐
 │ │ │
┌───────▼───────┐ ┌──────────────▼──────────────┐ ┌──────────────────▼────┐
│ Subtopic 1 │ │ Subtopic 2 │ │ Subtopic N │
│ Researcher │ │ Researcher │ │ Researcher │
│ │ │ │ │ │
│ • Search │ │ • Search │ │ • Search │
│ • Scrape │ │ • Scrape │ │ • Scrape │
│ • Compress │ │ • Compress │ │ • Compress │
└───────────────┘ └─────────────────────────────┘ └───────────────────────┘
 │
 ┌────────────▼────────────┐
 │ SYNTHESIS PHASE │
 │ (Grok 4.1 Fast) │
 │ │
 │ • Combine findings │
 │ • Generate sections │
 │ • Format citations │
 │ • to_markdown() output │
 └─────────────────────────┘
```

**Research Pipeline**:

| Phase | Component | Description |
|-------|-----------|-------------|
| **Planning** | ResearchCoordinator | Decomposes query into 2-4 focused subtopics with search queries |
| **Research** | SubtopicResearcher | For each subtopic: search → scrape → compress (fact extraction) |
| **Synthesis** | ReportSynthesizer | Combines all findings into FinalReport with `to_markdown()` |

**When to Use**:
- User selects "Light Research" option in chat menu (chat bar toggle)
- Complex research queries requiring comprehensive coverage
- Topics that benefit from subtopic decomposition
- Research with citation requirements

**Integration**:
- Light research is triggered via the main chat endpoint (`/api/chat/completions`) with `use_light_research: true`
- Progress events stream via SSE with granular subtopic updates
- `useChat` hook tracks research progress state (`lightResearchProgress`)
- `LightResearchProgress` component renders progress between user query and assistant response
- Final report uses V2's built-in `FinalReport.to_markdown()` method

**Slash Command Menu**:
- Typing "/" in chat input opens command menu
- Options: Light Research, Enable Reasoning, Coding Agent, Nano Banana, Veo 3.1, Add Files
- Keyboard navigation: Arrow keys, Enter/Tab to select, Escape to close
- Glass aesthetic matching chat-input-menu styling
- Filters as you type (e.g., "/light" shows only Light Research)

**Configuration** (`LightResearchConfig`):
| Parameter | Default | Description |
|-----------|---------|-------------|
| `planner_model` | grok-4.1-fast | Model for query decomposition |
| `researcher_model` | grok-4.1-fast | Model for fact extraction |
| `synthesis_model` | grok-4.1-fast | Model for final report |
| `max_subtopics` | 4 | Maximum subtopics to research |
| `min_subtopics` | 2 | Minimum subtopics to research |
| `search_results_per_subtopic` | 5 | URLs found per subtopic |
| `max_urls_to_scrape` | 3 | URLs scraped per subtopic |
| `max_facts_per_subtopic` | 8 | Facts extracted per subtopic |
| `max_concurrent_researchers` | 4 | Parallel researcher limit |

**SSE Event Types** (V2):
- `research_progress` - Unified progress event with nested data:
 - `state`: "exploring" | "generating_report" | "complete" | "error"
 - `progress_percent`: 0-100
 - `sources_found`: cumulative count
 - `facts_extracted`: cumulative count
 - `message`: human-readable status
 - `event_type`: granular event name

**Granular Event Types** (in `event_type` field):
- `planning_started` - Query decomposition begun
- `planning_complete` - Subtopics identified
- `subtopic_started` - Subtopic research begun
- `subtopic_search_complete` - URLs found for subtopic
- `subtopic_scrape_complete` - Pages scraped for subtopic
- `subtopic_compress_complete` - Facts extracted for subtopic
- `subtopic_complete` - Subtopic research finished
- `synthesis_started` - Report generation begun
- `research_complete` - Final report ready
- `error` - Error occurred

**Backend Files** (V2):
- `app/services/light_research/orchestrator_v2.py` - Main orchestrator with `run_parallel()`
- `app/services/light_research/models_v2.py` - Data models (SubtopicFindings, FinalReport, ResearchEvent, etc.)
- `app/services/light_research/research_agents_v2.py` - ResearchCoordinator and SubtopicResearcher
- `app/services/light_research/synthesis_v2.py` - ReportSynthesizer with `to_markdown()`
- `app/routers/chat.py` - Light research via main chat endpoint (SSE streaming)

**Frontend Files**:
- `src/hooks/useChat.ts` - Main chat hook with light research progress state
- `src/components/LightResearchProgress.tsx` - Real-time progress display
- `src/components/LightResearchProgress.css` - Progress component styling

**Real-Time Progress Display**:
When light research is active, `LightResearchProgress` component shows:
- Current phase indicator (Planning → Researching → Synthesizing)
- Progress bar with percentage
- Cumulative metrics: sources found, facts extracted
- Current subtopic being researched
- Glass aesthetic matching chat-input-menu (backdrop blur, layered shadows)
- Header updates based on phase completion
- Positioned between user query and assistant response

**Report Output** (`FinalReport.to_markdown()`):
```markdown
# Research Report: {query}

## Executive Summary
{executive_summary}

## Key Findings
- {finding_1}
- {finding_2}
...

## {Section Title}
{section_content}

## Methodology
{methodology}

## Limitations
{limitations}

## Sources
[1] [Title](url) - domain
[2] [Title](url) - domain
...
```

**V1 vs V2 Comparison**:

| Aspect | V1 (4-Agent) | V2 (Subtopic-Based) |
|--------|--------------|---------------------|
| Architecture | 4 specialized agents | Subtopic decomposition |
| Agents | Explorer, Analyst, Synthesizer, Specialist | Single researcher per subtopic |
| Models | Mixed (Gemini, DeepSeek, Grok) | Unified (Grok 4.1 Fast) |
| Progress Events | Agent-based | Subtopic-based (granular) |
| Report Formatting | Manual (~100 lines) | Built-in `to_markdown()` |
| Report Fields | `agent_outputs`, `contradictions`, `gaps` | `sections`, `limitations`, `citations` |
| Metadata | `research_mode: "light_4agent"` | `research_mode: "light_v2"` |

---

### 18. Conversation Service

**Purpose**: Chat history management and conversation operations

**Status**: **FULLY IMPLEMENTED** (2025-01-17)

**When to Use**:
- Managing conversation metadata (titles, pinning)
- Listing and searching past conversations
- Exporting conversation history
- Auto-generating conversation titles

**Core Methods**:
- `generate_title()`: Auto-generate conversation titles using LLM
 - Analyzes first 1-2 messages
 - Generates concise, descriptive title (max 50 chars)
 - Fallback to truncated user message if LLM fails
- `update_conversation()`: Update title and pinning status
- `list_conversations()`: Paginated conversation listing
 - Sort by: recent, created, pinned
 - Filter by: pinned_only
 - Full pagination support
- `search_conversations()`: Full-text search
 - Searches titles and message content
 - PostgreSQL GIN indexes for performance
 - Ranked by relevance
- `get_conversation()`: Get single conversation details
- `get_conversation_messages()`: Retrieve all messages for a conversation (2025-01-18)
 - Returns messages with role, content, and timestamp
 - Ordered chronologically (oldest to newest)
 - Authorization via user_id
 - Used for loading past conversations in UI
- `export_conversation()`: Export in JSON or Markdown
 - JSON: Structured data with metadata
 - Markdown: Human-readable document

**API Endpoints** (`/api/conversations`):
- `POST /{id}/generate-title`: Auto-generate title from messages
- `PATCH /{id}`: Update title or pinning status
- `GET /`: List conversations with pagination and filters
- `GET /search`: Full-text search across conversations
- `GET /{id}`: Get single conversation
- `GET /{id}/export`: Export conversation (JSON/Markdown)
- `DELETE /{id}`: Delete conversation and messages

**Usage**:
```python
# Generate title automatically
title = await conversation_service.generate_title(db, conversation_id)

# Update conversation
updated = await conversation_service.update_conversation(
 db=db,
 conversation_id=conv_id,
 updates=ConversationUpdate(title="Custom Title", is_pinned=True),
 user_id=user_id
)

# List conversations with filters
result = await conversation_service.list_conversations(
 db=db,
 user_id=user_id,
 page=1,
 limit=20,
 sort="pinned", # pinned first, then recent
 pinned_only=False
)

# Search conversations
results = await conversation_service.search_conversations(
 db=db,
 user_id=user_id,
 query="memory architecture"
)

# Export conversation
json_export = await conversation_service.export_conversation(
 db=db,
 conversation_id=conv_id,
 user_id=user_id,
 format="json"
)
```

**Performance**:
- Generate title: <2s (async, non-blocking)
- List conversations: <100ms (with pagination)
- Search conversations: <200ms (GIN index)
- Export conversation: <500ms (up to 1000 messages)
- Update conversation: <50ms

---

## LLM Service

**Purpose**: Unified interface to language models via OpenRouter

**Supported Operations**:
- Streaming completions
- Non-streaming completions
- Tool calling support
- Token usage tracking

**Configuration**:
- Base URL: https://openrouter.ai/api/v1
- Model: Configurable per request (default: coordinator model)
- Temperature: Configurable per request
- Max tokens: Configurable per request

**API Methods**:
- `stream_completion()`: Stream text responses
- `stream_completion_with_tools()`: Stream with tool call detection
- `get_completion()`: Non-streaming completion with tool support

---

## ReAct Loop Architecture

The Coordinator uses a ReAct (Reasoning + Acting) loop for complex multi-step tasks:

**Max Iterations**: 30 iterations total

**Pattern Examples**:
- Simple: 1-2 tool calls + response = 2-3 iterations
- Medium: 3-5 tool calls + response = 4-6 iterations
- Complex: 6-10 tool calls + response = 7-11 iterations
- Very Complex: 11-29 tool calls + response = up to 30 iterations

**Workflow**:
```
1. User query received
2. Check conversation history for existing data
3. If data exists → Calculate/synthesize directly
4. If data missing → Call appropriate tool
5. Receive tool result
6. If more info needed → Call next tool (up to configured iteration limit)
7. Synthesize final response
8. Return to user
```

**Anti-Patterns (Prevented)**:
- Validation loops (checking same property multiple times)
- Redundant tool calls (re-fetching data already in conversation)
- Calculation tool calls (do math directly instead)
- Over-validation (trusting default configurations)

---

## Parallel Tool Calling

**Status**: **FULLY OPERATIONAL** (2025-11-20)

**Purpose**: Execute multiple independent tool calls simultaneously to reduce latency and improve response times.

**Architecture**:
- **LLM Service**: Accepts multiple tool calls in one model turn (no explicit `parallel_tool_calls` request parameter)
- **Dependency Detection**: Heuristic-based analysis to identify tool dependencies
- **Execution Engine**: asyncio.gather() for concurrent execution
- **Metrics Tracking**: ToolExecutionMetrics class for monitoring performance

**How It Works**:

1. **LLM Request**: Model is allowed to request multiple tools in a single response
 ```python
 # Example: Model requests 2 tools at once
 tool_calls = [
 {"function": {"name": "search_web", "arguments": {...}}},
 {"function": {"name": "github_search_repos", "arguments": {...}}}
 ]
 ```

2. **Dependency Analysis**: System checks if tools can run in parallel
 - Independent tools (read operations): Execute in parallel
 - Dependent tools (write → read same file): Execute sequentially
 - Simple heuristics: Check for write operations and path conflicts

3. **Execution**:
 ```python
 if dependencies["parallel_safe"]:
 # Execute all tools concurrently
 results = await asyncio.gather(*tasks)
 else:
 # Execute sequentially to preserve dependencies
 results = [await execute_tool(call) for call in tool_calls]
 ```

4. **Performance Tracking**:
 - Execution mode logged (PARALLEL vs SEQUENTIAL)
 - Duration measured
 - Metrics recorded for monitoring

**Performance Benefits**:
- **30-50% reduction** in API calls for multi-tool queries
- **20-40% improvement** in response time for parallel-eligible queries
- **Token usage reduction** matches API call reduction (fewer round-trips)

**Example Scenarios**:

**Parallel Execution** (Independent):
```
Query: "Search for quantum computing on web and GitHub"
→ Tool 1: search_web("quantum computing")
→ Tool 2: github_search_repos("quantum")
→ Both execute simultaneously
→ Results returned in ~2 seconds instead of ~4 seconds
```

**Sequential Execution** (Dependent):
```
Query: "Read config.yaml, modify timeout to 30, and save it"
→ Tool 1: read_file("config.yaml")
→ Tool 2: write_file("config.yaml", modified_content)
→ Must execute in order (write depends on read)
→ Results returned sequentially
```

**Monitoring**:
- Admin endpoint: `GET /api/admin/tool-metrics`
- Metrics include:
 - `parallel_executions`: Number of parallel tool batches
 - `sequential_executions`: Number of sequential tool batches
 - `parallel_percentage`: % of executions that were parallel
 - `avg_parallel_time`: Average duration for parallel execution
 - `time_saved_estimate`: Estimated time saved

**Implementation Notes**:
- OpenRouter path does not require or accept a `parallel_tool_calls` request parameter
- Dependency detection uses path-based heuristics
- Write operations always checked for read conflicts
- Execution metrics logged for each tool batch
- No special configuration needed - enabled by default

**Future Enhancements**:
- ML-based dependency prediction
- More sophisticated conflict detection
- Tool execution priorities
- Adaptive parallel thresholds

---

## Real-Time Status Indicators

**Status**: **FULLY OPERATIONAL** (2025-11-21)

**Purpose**: Provide real-time visibility into what Margot is doing during the ReAct loop, replacing generic "thinking..." messages with specific status updates.

**Architecture**:
- **Backend**: Status event emission via SSE (Server-Sent Events)
- **Frontend**: `LoadingIndicator` component with animated status display
- **Tool Display Names**: Human-friendly mapping for 65+ tools

**Status Types**:

| Status | Icon | When Emitted | Example Detail |
|--------|------|--------------|----------------|
| `analyzing` | Spinner | Start of request | "Understanding your request..." |
| `thinking` | Spinner | Subsequent ReAct iterations | "Considering next steps..." |
| `tool_call` | Spinner | Before tool execution | "Using Web Search..." |
| `processing` | Spinner | After tool execution | "Analyzing results..." |
| `generating` | Spinner | First content chunk | "Writing response..." |

**Backend Implementation** (`chat.py`):

```python
# Status emission helper
def emit_status(status: str, detail: str = "") -> str:
 event_data = {
 "type": "status",
 "status": status,
 "detail": detail,
 "timestamp": datetime.now(timezone.utc).isoformat()
 }
 return f"data: {json.dumps(event_data)}\n\n"

# Tool display names for user-friendly messages
TOOL_DISPLAY_NAMES = {
 "search_web": "Web Search",
 "read_file": "File Reader",
 "github_search_repositories": "GitHub Search",
 "gcloud_run_ga4_report": "Analytics Report",
 # ... 65+ tools mapped
}
```

**Status Emission Points in ReAct Loop**:
1. **Start**: `emit_status("analyzing", "Understanding your request...")`
2. **Subsequent iterations**: `emit_status("thinking", "Considering next steps...")`
3. **Before tool execution**: `emit_status("tool_call", f"Using {display_name}...")`
4. **After tool execution**: `emit_status("processing", "Analyzing results...")`
5. **First content chunk**: `emit_status("generating", "Writing response...")`

**Frontend Implementation**:

```typescript
// useChat.ts - Status state
const [statusInfo, setStatusInfo] = useState<StatusInfo | null>(null);

// SSE event handler
if (parsed.type === 'status') {
 setStatusInfo({
 status: parsed.status,
 detail: parsed.detail || ''
 });
}

// Clear on content
if (content) {
 setStatusInfo(null);
}
```

**LoadingIndicator Component**:
- Displays spinner animation
- Shows status label (Analyzing, Working, Processing, etc.)
- Shows detail text (tool name, action description)
- Animated dots for visual feedback
- Clean white-only design

**Example Status Sequences**:

**Simple Query (Web Search)**:
```
1. Analyzing... "Understanding your request..."
2. Working... "Using Web Search..."
3. Processing... "Analyzing results..."
4. Writing... "Writing response..."
5. [Response streams]
```

**Complex Query (Multi-Tool)**:
```
1. Analyzing... "Understanding your request..."
2. Working... "Using Web Search..."
3. Processing... "Analyzing results..."
4. Thinking... "Considering next steps..."
5. Working... "Using GitHub Search..."
6. Processing... "Analyzing results..."
7. Writing... "Writing response..."
8. [Response streams]
```

**Performance**:
- Status events are lightweight (<100 bytes each)
- No blocking operations
- Minimal overhead (<5ms per event)
- SSE already established (no new connections)

---

## Context Window Management & Tool Result Summarization

**Status**: **FULLY OPERATIONAL** (2025-11-20)

**Performance Benefits**:
- **80-95% token reduction** on large tool results (GA4 reports, web searches, file reads)
- **Automatic context pruning** to stay within model limits (50K tokens, 30 messages)
- **Intelligent sliding window** that preserves recent messages and system prompt
- **LLM-based summarization** using gpt-4o-mini via OpenRouter (fast_model config)
- **Granular tracking** of tokens saved per conversation

### Architecture

**Two-Component System**:

1. **ContextWindowManager** (`app/services/context_manager.py`)
 - Implements sliding window strategy
 - Uses tiktoken for accurate token counting
 - Enforces max 50K tokens and 30 messages
 - Always preserves system message (index 0)
 - Adds messages from newest to oldest until limit

2. **ToolResultSummarizer** (`app/services/tool_summarizer.py`)
 - Summarizes large tool results before adding to context
 - Uses gpt-4o-mini (fast_model) for cheap, fast summarization
 - Tool-specific thresholds (3K-10K characters)
 - Custom prompts for different tool types

### When It Activates

**Context Pruning** (before each LLM call):
```python
if context_manager.should_prune(messages):
 # Prune to 50K tokens or 30 messages
 messages = context_manager.apply_sliding_window(messages)
 # Track: context_pruned_count += 1, tokens_saved += N
```

**Tool Result Summarization** (after each tool execution):
```python
if len(result_json) > threshold: # 3K-10K chars depending on tool
 # Summarize using configured fast_model (default: gpt-4o-mini)
 summary = await summarizer.summarize(tool_name, result)
 # Add summary instead of full result to context
```

### Tool-Specific Thresholds

| Tool Type | Threshold | Typical Size | Reduction |
|-----------|-----------|--------------|-----------|
| `gcloud_run_ga4_report` | 10,000 chars | 20-50K chars | 90-95% |
| `search_web` | 5,000 chars | 10-15K chars | 80-90% |
| `read_file` | 5,000 chars | Varies | 70-85% |
| `github_search_repos` | 5,000 chars | 8-12K chars | 75-85% |
| `gcloud_gmail_search_messages` | 3,000 chars | 5-8K chars | 70-80% |
| `gcloud_drive_search_files` | 3,000 chars | 4-6K chars | 65-75% |
| Default | 5,000 chars | Varies | 70-85% |

### Sliding Window Strategy

**Priority Order**:
1. **System message** (always keep - index 0)
2. **Recent messages** (newest first, up to 30 messages)
3. **Token budget** (50K tokens max)

**Example**:
```
Before Pruning: 45 messages, 75K tokens
After Pruning: 30 messages, 48K tokens
Tokens Saved: 27K tokens
```

### Database Tracking

**Conversations Table Columns**:
- `token_count`: Total tokens in conversation
- `tokens_saved`: Cumulative tokens saved via pruning/summarization
- `context_pruned_count`: Number of times context was pruned

**Updated on Each Prune**:
```python
UPDATE conversations
SET tokens_saved = tokens_saved + 27000,
 context_pruned_count = context_pruned_count + 1
WHERE id = :conversation_id
```

### Monitoring

**Admin Endpoint**: `GET /api/admin/context-stats`

**Returns**:
```json
{
 "total_conversations": 1247,
 "total_tokens_saved": 18453921,
 "total_context_prunes": 3891,
 "avg_tokens_saved_per_conversation": 14793.2,
 "conversations_with_pruning": 892,
 "pruning_percentage": 71.53
}
```

**Per-Conversation Stats**: Available in conversation response:
```json
{
 "id": "...",
 "token_count": 52341,
 "tokens_saved": 23491,
 "context_pruned_count": 7,
 ...
}
```

### Summarization Prompts

**GA4 Reports**:
```
Summarize this GA4 analytics report. Include:
- Date range analyzed
- Total revenue and key metrics
- Number of data points
- Notable trends or peaks
- Average daily values
Keep under 250 words.
```

**Web Search Results**:
```
Summarize these web search results. Include:
- Number of results found
- Key findings (2-3 main points)
- Notable sources/domains
- Important dates or statistics
Keep under 300 words.
```

### Implementation Details

**Context Manager Configuration**:
- Max tokens: 50,000 (GPT-4 safe limit)
- Max messages: 30 (recent conversation window)
- Encoding: cl100k_base (GPT-4 tokenizer)
- Fallback: 1 token ≈ 4 characters

**Summarizer Configuration**:
- Model: `settings.fast_model` (default: `openai/gpt-4o-mini`)
- Cost: Provider/model dependent (check current OpenRouter pricing)
- Temperature: 0.3 (factual, deterministic)
- Max summary tokens: 500
- Truncation limit: 20K chars (before summarization)

**Error Handling**:
- Tiktoken failure → fallback to character-based estimation
- Summarization failure → return truncated original (5K chars)
- Database update failure → logged but non-blocking
- Invalid JSON → use original string content

### Performance Metrics (Expected)

**Token Reduction**:
- **Large GA4 queries**: 90-95% reduction (50K → 2.5K tokens)
- **Web search queries**: 80-90% reduction (15K → 1.5K tokens)
- **File reading**: 70-85% reduction (20K → 3K tokens)
- **Long conversations**: 40-60% reduction (75K → 30-45K tokens)

**Cost Savings**:
- Prompt-token savings remain substantial for large tool outputs.
- Exact net savings depend on active coordinator + fast model pricing in OpenRouter.
- Operationally, summarization still reduces context bloat and improves response consistency on long workflows.

**Latency Impact**:
- Context pruning: <50ms (token counting + filtering)
- Summarization: low-latency fast-model call (typically sub-second)
- Database update: <20ms (async, non-blocking)
- **Total overhead**: modest and only incurred for large tool payloads

### Technical Notes

- Context pruning happens BEFORE each LLM call (in ReAct loop)
- Summarization happens AFTER each tool execution
- Both are transparent to the model (sees summarized context)
- System prompt always preserved (critical for behavior)
- Pruning respects message boundaries (no partial messages)
- Token counting includes role overhead (4 tokens per message)
- Multipart content (images) handled separately
- Thread-safe singleton instances for both services

**Future Enhancements**:
- Adaptive thresholds based on model context limits
- User-configurable summarization aggressiveness
- Semantic clustering for smarter message pruning
- Hybrid summarization (extractive + abstractive)
- Conversation compression checkpoints

---

## Prompt Caching (OpenRouter)

**Status**: **FULLY OPERATIONAL** (2025-11-20)

**Performance Benefits**:
- **500ms+ faster responses** on cache hits (even with free Grok)
- **Automatic caching** by OpenRouter (no configuration needed)
- **5-minute TTL** (time-to-live) per cache entry
- **Future-proof** for paid model migrations (50% cost savings potential)
- **Message structure optimized** for maximum cache hit rates

### How It Works

OpenRouter automatically caches prompts for Grok 4.1 Fast with zero configuration:

**Cache Miss** (first request):
```
┌─────────────────────────────────────┐
│ System prompt (500 tokens) │ ← Cached for 5 min
│ User context (2000 tokens) │ ← Cached for 5 min
│ Conversation (1500 tokens) │ ← Cached for 5 min
│ User query (50 tokens) │ ← Not cached (unique)
└─────────────────────────────────────┘
Processing: Full prompt (4050 tokens)
```

**Cache Hit** (within 5 minutes):
```
┌─────────────────────────────────────┐
│ System prompt (500 tokens) │ ← CACHE HIT! 
│ User context (2000 tokens) │ ← CACHE HIT! 
│ Conversation (1500 tokens) │ ← CACHE HIT! 
│ New user query (50 tokens) │ ← Process only
└─────────────────────────────────────┘
Processing: Only new content (50 tokens)
Speedup: ~50x faster prompt processing!
```

### Message Structure Optimization

**Key Principle**: Keep the initial portion of message arrays consistent between requests.

**Optimized Structure** (Margot implementation):
```python
messages = [
 # ──────────────────────────────────────────
 # STATIC PREFIX (100% cacheable)
 # ──────────────────────────────────────────
 {
 "role": "system",
 "content": system_prompt, # Same every time
 },

 # ──────────────────────────────────────────
 # SEMI-STATIC CONTEXT (80-90% cacheable)
 # ──────────────────────────────────────────
 {
 "role": "system",
 "content": f"## User Context\n{memory_context}" # Separate message!
 },

 # ──────────────────────────────────────────
 # DYNAMIC SUFFIX (never cached)
 # ──────────────────────────────────────────
 *recent_conversation[-10:], # Last 10 messages
 {
 "role": "user",
 "content": user_query, # Always unique
 }
]
```

**Before Optimization** (bad for caching):
```python
# BAD: Appending to system prompt breaks caching
messages[0]["content"] += f"\n\n{memory_context}"
# System prompt changes every time memory updates → no cache hits
```

**After Optimization** (good for caching):
```python
# GOOD: Separate system messages preserve main prompt
messages.insert(1, {"role": "system", "content": f"## User Context\n{memory_context}"})
# Main system prompt stays static → cache hits on every request!
```

### Cache Performance Monitoring

**Admin Endpoint**: `GET /api/admin/cache-performance`

**Returns**:
```json
{
 "period": "last_1000_requests",
 "total_requests": 847,
 "requests_with_cache_hits": 721,
 "cache_hit_request_rate": 85.12,
 "total_prompt_tokens": 3421938,
 "total_cached_tokens": 2894847,
 "overall_cache_hit_rate": 84.6,
 "avg_cache_hit_rate": 83.2,
 "last_10_requests": [...]
}
```

**Per-Request Tracking**:
```json
{
 "timestamp": "2025-11-20T12:34:56.789Z",
 "model": "x-ai/grok-4.1-fast",
 "prompt_tokens": 4050,
 "cached_tokens": 4000,
 "completion_tokens": 120,
 "cache_hit_rate": 98.77
}
```

### Expected Performance

**Target Cache Hit Rates**:
```
Request sequence within 5-minute window:

Request 1: 0% cache hit (cold start)
Request 2: 85% cache hit (system + context cached)
Request 3: 90% cache hit (stable prefix)
Request 4: 90% cache hit (stable prefix)
Request 5: 90% cache hit (stable prefix)

Average: ~71% cache hit rate 
```

**Response Time Improvement**:
- Cache hit on 4K tokens: ~400ms faster
- Cache hit on 10K tokens: ~900ms faster
- **Typical Margot request**: 500-800ms faster on cache hits

### Implementation Details

**Automatic by OpenRouter**:
- No `cache_control` breakpoints needed
- No explicit configuration required
- Works automatically for Grok 4.1 Fast
- 5-minute TTL (fixed)

**Usage Tracking**:
```python
# OpenRouter returns cached_tokens in response
response.usage.cached_tokens # Tokens served from cache
response.usage.prompt_tokens # Total prompt tokens
response.usage.completion_tokens # Generated tokens

# Margot automatically tracks and logs
logger.info(f"[CACHE] Cache hit: {cached_tokens}/{prompt_tokens} tokens ({hit_rate}%)")
```

**Cache Stats Storage**:
- In-memory deque (last 1000 requests)
- Lightweight (no database overhead)
- Real-time aggregation
- Automatic rotation

### Known Limitations

**Date in System Prompt**:
- System prompt includes current date (`{date}` placeholder)
- Changes daily → breaks daily caching
- **Future Optimization**: Move date to separate message or end of array
- **Current Impact**: Minor (still cache hits within same day)

**Cache Invalidation**:
- 5-minute TTL (OpenRouter fixed)
- No manual cache control
- Conversation pauses > 5 min = cache miss

**OpenRouter Opaque Caching**:
- Can't force cache hits
- Can't see cache keys
- Best effort: optimize message structure

### Cost Savings (Future Models)

**Current (Grok 4.1 Fast)**:
- Pricing can vary by OpenRouter/provider plan.
- If input is uncached, prompt caching still improves latency and may reduce billed tokens depending on provider policy.
- **Benefit**: Response time improvement and potential cost reduction.

**Future (Example: Claude Sonnet 3.5)**:
- Input: $3/M tokens
- Output: $15/M tokens
- Cache read: $0.30/M tokens (10x cheaper!)
- Cache write: $3.75/M tokens

**Savings** (10 queries, 70% cache hit rate):
- Without cache: $0.15
- With cache: $0.07425
- **Savings: 50%** 

### Best Practices

1. **Keep system prompt static** (except for date - future optimization)
2. **Use separate messages** for dynamic context (memory, user data)
3. **Fixed conversation window** (last N messages) improves cache alignment
4. **Monitor cache performance** via `/api/admin/cache-performance`
5. **Accept 5-minute TTL** (no configuration needed)

### Technical Notes

- System prompt cached automatically (5 min)
- Memory context cached when unchanged (separate message)
- Recent conversation window cached (fixed size)
- User queries never cached (always unique)
- Streaming responses still benefit from cached prompts
- Tool calls don't affect cache behavior
- Parallel tool calling compatible with caching

**Future Enhancements**:
- Remove date from system prompt (move to end or separate message)
- Experiment with conversation window sizes
- Add cache warmup for common queries
- ML-based cache hit prediction

---

## Embeddings Service

**Model**: OpenAI text-embedding-3-small

**Dimensions**: 1536

**Cost**: $0.00002 per 1K tokens (very affordable)

**Performance**: ~200ms per embedding

**Features**:
- In-memory caching for repeated queries
- Batch embedding generation (more efficient)
- Cosine similarity calculation
- pgvector format conversion

**Quality**:
- Excellent quality-to-cost ratio
- Sufficient for most semantic search use cases
- Can upgrade to text-embedding-3-large if needed

---

## Database Architecture

**Database**: PostgreSQL 18 with pgvector 0.8.1

**Extensions**:
- pgvector: Vector similarity search
- HNSW indexes: Fast approximate nearest neighbor search

**Tables**:
1. `conversations`: Conversation sessions ( Enhanced 2025-01-17)
 - Chat history metadata: is_pinned, last_message_at, message_count, token_count, preview_text
 - Auto-update trigger for metadata
 - Performance indexes for listing, pinning, and search
2. `messages`: Message history
3. `semantic_memories`: Facts and preferences
4. `episodic_memories`: Past conversation summaries
5. `procedural_memories`: Workflows and procedures
6. `memory_operations`: Operation audit log
7. `scheduled_tasks`: Task definitions with scheduling, preset, and lease columns
8. `task_executions`: Execution history with status, duration, and tool call counts
9. `task_execution_slices`: V2 slice-based execution records with checkpoints
10. `task_execution_state`: V2 continuation state (messages, counters, runtime) for resumable tasks
11. `alembic_version`: Migration tracking

**Performance Optimizations**:
- HNSW vector indexes (m=16, ef_construction=64)
- Composite indexes on user_id + timestamp
- GIN indexes for full-text search on conversation titles
- Auto-update triggers for zero-overhead metadata tracking
- JSONB for flexible metadata storage
- Connection pooling for concurrent requests

---

## Communication Flow

### Standard Query Flow

```
1. User sends query
 ↓
2. Coordinator receives query
 ↓
3. MemoryManager assembles context:
 - Short-term: Last 20 messages
 - Semantic: Top 5 relevant facts
 - Episodic: Top 3 related conversations
 - Procedural: Top 2 applicable workflows
 ↓
4. Coordinator analyzes query + context
 ↓
5. If tool needed:
 - Call appropriate tool
 - Receive result
 - Synthesize with context
 ↓
6. Generate response
 ↓
7. Store message in short-term memory
 ↓
8. Extract memories (async background task):
 - Update semantic facts
 - Create episodic summary
 - Identify workflow patterns
 ↓
9. Return response to user
```

### Multi-Tool Workflow Example

```
User: "Research quantum computing and save report to ~/Desktop/quantum.md"

1. Parse intent: Research + File Write
2. Call search_web("quantum computing latest 2025")
3. Receive 10 search results
4. Synthesize research findings
5. Call write_file("~/Desktop/quantum.md", [report])
6. Confirm completion to user
7. Store conversation in short-term
8. Extract "research workflow" to procedural memory

Total iterations: 2 tool calls + 1 response = 3 iterations
```

---

## Configuration

**Environment Variables**:
- `OPENROUTER_API_KEY`: OpenRouter API access
- `OPENAI_API_KEY`: OpenAI embeddings API access
- `COORDINATOR_MODEL`: Main model (default: x-ai/grok-4.1-fast)
- `DEFAULT_TEMPERATURE`: Sampling temperature (default: 0.3)
- `DEFAULT_MAX_TOKENS`: Max completion tokens (default: 4096)
- `GOOGLE_CLOUD_CREDENTIALS`: OAuth credentials
- `ELEVENLABS_API_KEY`: TTS service access
- `FIRECRAWL_API_KEY`: Web search service access
- `DATABASE_URL`: PostgreSQL connection string
- `DEBUG`: Enable debug logging
- `GOOGLE_AI_STUDIO_API_KEY`: Google AI Studio API key (for image generation)
- `IMAGE_MODEL`: Image generation model (default: gemini-3-pro-image-preview)
- `IMAGE_DEFAULT_RESOLUTION`: Default image resolution (default: 2K)
- `IMAGE_ENABLE_SEARCH_GROUNDING`: Enable search grounding for images (default: true)

**Configured Models** (in `app/config.py`):
| Model Config | Default Value | Purpose | Status |
|--------------|---------------|---------|--------|
| `coordinator_model` | `x-ai/grok-4.1-fast` | Main chat agent | Active |
| `fast_model` | `gpt-4o-mini` | Tool result summarization | Active |
| `writer_model` | `gpt-oss-120b` | Reserved for future writing tasks | Configured, not used |
| `image_model` | `gemini-3-pro-image-preview` | Image generation (via Google AI Studio) | Configured |

---

## Performance Targets

**Memory System**:
- Context assembly: <150ms
- Semantic search: <50ms (HNSW index)
- Episodic search: <50ms
- Procedural search: <30ms
- Total context retrieval: <150ms

**Coordinator**:
- Simple query (no tools): <1s
- Single tool call: <2s
- Multi-tool workflow (3-5 tools): <5s
- Complex workflow (6-10 tools): <10s
- Very complex workflow (11-14 tools): <15s

**Embeddings**:
- Single embedding: ~200ms
- Batch embeddings: ~500ms for 10 texts (amortized)

---

## Error Handling

**Memory System**:
- Graceful degradation if memory layers unavailable
- Continue with available context
- Log errors for debugging

**Tool Services**:
- Retry logic for transient failures
- Fallback to alternative tools when possible
- Clear error messages to user

**Coordinator**:
- Max iteration limit prevents infinite loops
- Tool call timeouts
- Malformed response handling

---

## Future Enhancements

**Completed Recently**:
1. Episodic memory implementation (ticket 006) - 2025-01-16
2. Procedural memory implementation (ticket 007) - 2025-01-16
3. Memory Manager orchestration (ticket 008) - 2025-01-16
4. Memory Extraction Pipeline (ticket 009) - 2025-01-16
5. Chat Integration with memory system (ticket 010) - 2025-01-16
6. Testing & Validation (ticket 011) - 2025-01-16
7. Chat History Backend Schema Enhancements (chat-history-001) - 2025-01-17
 - Added conversation metadata (is_pinned, last_message_at, message_count, token_count, preview_text)
 - Implemented auto-update trigger for metadata tracking
 - Created performance indexes for listing, pinning, and search
 - Added Pydantic schemas for conversation operations
 - Migration tested and verified (upgrade + rollback)
8. Chat History Backend API Enhancements (chat-history-002) - 2025-01-17
 - Implemented ConversationService with comprehensive business logic
 - Auto-title generation using LLM (smart title inference from conversation)
 - Full-text search across conversations (PostgreSQL GIN indexes)
 - Pagination, sorting, and filtering for conversation lists
 - Export functionality (JSON and Markdown formats)
 - 7 RESTful API endpoints registered at /api/conversations
 - 14 comprehensive tests covering all operations
9. File Upload & Attachment System (chat-files-001) - 2025-11-22
 - File upload API (single and batch upload, up to 5 files)
 - File validation (10MB limit, allowed types: text, PDF, images, code, ZIP)
 - Content extraction (text, PDF via PyPDF2, images via Pillow)
 - React hook (useFileUpload) for state management
 - ChatInput integration with inline indicators and dropdown menu
 - Apple glass aesthetic menu styling (backdrop-filter blur)
10. Image Generation Configuration - 2025-11-23
 - Added Google AI Studio API key configuration
 - Image model setting (gemini-3-pro-image)
 - Default resolution (2K) and search grounding options
11. UI Polish & Bug Fixes - 2025-11-23
 - Fixed z-index issues (chat library menu above date separators)
 - Hidden scrollbar on messages container
 - Fixed sidebar scrolling (Chat Library header stays fixed)
 - Fixed conversation deletion foreign key constraint
 - Increased MCP buffer to 10MB for large GA4 responses
12. Freya Coding Subagent RAG Foundation (coding-subagent-001) - 2025-11-23
 - Created `coding_practices` table with pgvector embeddings
 - HNSW vector index for fast similarity search
 - 18 practice categories (React, FastAPI, Testing, Security, etc.)
 - RAG service with hybrid search (vector + filters)
 - Deduplication logic (>95% similarity updates existing)
 - Usage tracking and success rate metrics
 - REST API with 8 endpoints at `/api/coding-practices`
 - Comprehensive unit tests (20+ test cases)
13. Freya Subagent Core (coding-subagent-002) - 2025-11-23
 - CodingAgent service using MiniMax-M2 via OpenRouter
 - Reasoning block preservation for tool calling continuity
 - ReAct loop with max iterations and early exit
 - Desktop Commander MCP integration for file operations
 - 5 tools: read_file, write_file, list_directory, search_files, execute_command
 - RAG-enhanced system prompt with best practices
 - File operation tracking (created, modified, tests)
 - API endpoint at `/api/coding-agent/execute`
 - Comprehensive unit tests (15+ test cases)
14. Freya Direct UI (coding-subagent-003) - 2025-11-23
 - Database migration for `conversation_type` column
 - CodingChatService with SSE streaming
 - `/api/chat/coding` endpoint for direct Freya chat
 - ChatInput mode toggle (Main/Coding)
 - ReasoningBlock component for collapsible thinking display
 - ChatMessage integration with reasoning blocks
 - CSS styles for reasoning blocks (blue-themed)
 - Message type updated with `reasoningBlocks` and `toolCalls`

**Memory System Status**:
 **COMPLETE** - All 11 memory system tickets (001-011) implemented and validated
- 98 comprehensive tests
- Production-ready
- Fully integrated with chat endpoint

**Planned Features**:
1. Memory consolidation and pruning
2. Confidence decay over time
3. Cross-user procedural memory sharing
4. Memory statistics dashboard
5. Redis caching for embeddings (cross-instance)
6. Memory compression for large histories
7. Tool usage analytics and optimization
8. Freya Coding Subagent (COMPLETED)
 - Ticket 001: RAG Foundation
 - Ticket 002: Subagent Core (MiniMax-M2)
 - Ticket 003: Direct UI
 - Ticket 004: Auto-delegation from Grok coordinator
 - Ticket 005: Best practices corpus (20 curated docs)
 - Ticket 006: End-to-end testing suite
9. Voice input integration
10. Metadata-based filtering (JSONB queries)

---

## References

**Architecture Inspiration**:
- Mem0: Multi-layered memory system
- ReAct: Reasoning + Acting paradigm
- OpenRouter: Model access and routing
- pgvector: Vector similarity search

**Documentation**:
- Memory system tickets: `claude_tickets/01-memory/`
- System prompts: `margot-backend/prompts/`
- Backend README: `margot-backend/README.md`
- UI README: `margot-ui/README.md`

---

## Status Snapshot

**Last Reviewed**: 2026-03-06 (`Ides-of-March`)

**Current Baseline**:
- Coordinator model is `x-ai/grok-4.1-fast` (see `margot-backend/app/config.py`).
- Conversation history foundation (Slices A-M) is complete and validated across backend, desktop, and iOS.
- iOS chat UX/performance stabilization is merged to main (`35d05a1`) and validated with simulator builds.
- Reminder/notification pipeline is validated end-to-end with APNs production delivery acceptance and dedicated worker mode.
- Browser control, research tiers, Google Cloud multi-connection, and specialized generation agents are active architecture components.
- Teach Margot recording/execution now treats file upload as a first-class deterministic action (`file_upload` -> `upload_file`) with Upwork resume-attach compatibility safeguards.
- Call-of-the-Lobster sprint (LOBSTER-01 through LOBSTER-13) is merged to `main` (merge commit `3b143e9`) — adds unrestricted computer use, self-extending skills, and proactive behavior extensions.
- Call-of-the-Lobster-2 sprint (LOBSTER2-001 through LOBSTER2-012) is complete on `call-of-the-lobster` (`0382d9a`) with deterministic browser recovery, eval gates, scorecard reporting, and operations runbook.
- Latest backend unit baseline on Python 3.11: 1248 passed, 1 skipped, 0 failed (excluding e2e/integration).
- Teach recording lifecycle now includes modal-state detection (`modal_state_blocked`), no-empty-capture stop signaling (`no_events_captured`), and same-origin tab re-focus/re-arm behavior.
- Scheduled task PageSpeed->Sheets reliability now includes write/read verification guardrails, expected URL vs rows-written coverage checks, and same-pass deterministic fallback on verification/timeout failures.
- Scheduled executor supports selected skill-context injection for scheduled runs (including `read_skill` handling) when Skills V2 is enabled, aligned with chat Skills V2 behavior.
- Scheduled runtime guidance is now loaded from editable markdown (`margot-backend/prompts/scheduled_task_runtime_skill.md`) instead of hardcoded text.
- Scheduled mutation guardrails now enforce non-destructive defaults unless prompt explicitly requests replacement; destructive-looking truncation now fails verification.
- Scheduled tasks are now the canonical proactive automation path; the legacy heartbeat/watch subsystem was retired from backend runtime, admin APIs, coordinator injection, desktop configuration, and tests on 2026-03-06.
- Deprecated `HEARTBEAT_*` settings remain in `margot-backend/app/config.py` as no-op compatibility fields so older local `.env` files still load cleanly.
- Scheduled Gmail delivery is hardened against escaped-newline payloads and markdown/HTML hybrid bodies; MIME generation now uses UTF-8 and includes plain-text fallback for HTML sends.
- Desktop Configuration removed the retired Heartbeat + Watches section, kept `ADMIN_API_KEY` under Server settings, and simplified config rows into solid lighter-gray blocks.
- Legacy chat compatibility routes are restored for conversation APIs (`/api/chat/conversations`, `/api/chat/conversations/{conversation_id}`) while canonical APIs remain under `/api/conversations`.
- Deep Research V2 session/buffer lifecycle now uses store abstractions end-to-end (no orchestrator access to internal in-memory store dicts).
- Frontend logging now routes through `src/utils/logger.ts` across hooks/components/services, with direct `console.*` usage limited to the logger wrapper itself.
- Desktop Configuration now includes section pinning/selection UX, per-section draft save/clear behavior, and slot-driven Gmail reconnect controls.
- Google Cloud OAuth reconnect flow is slot-aware and hardened (`work` -> marketing, `personal` -> productivity) with stale-flow cancellation and stale-connection purge.
- iOS chat input + attachment surfaces now use solid-color styling (no translucency), and the Add Files sheet layout/typography was redesigned to match desktop aesthetic.
- Latest targeted verification baseline: backend regression set passes (41 tests), frontend lint is clean, and frontend production build succeeds.
- Latest 2026-03-06 validation: `tests/unit/test_task_executor_tags.py`, `tests/test_gmail_tools.py`, `tests/test_email_formatter.py`, and `tests/test_cancellation.py tests/unit/test_task_executor_tags.py tests/test_chat_integration.py -q` all pass; `npm run build` succeeds in `margot-ui`.
- Test output now suppresses the known Starlette multipart deprecation warning (`import python_multipart`) via a scoped `pytest.ini` filter for cleaner CI signal.
- Follow-up queued: upgrade FastAPI/Starlette to a version pair that removes the warning at the dependency source, then re-run the backend unit baseline before removing the filter.
- Runtime code defaults remain conservative: `worker_mode="off"`, `task_executor_enabled=False`, and `enable_skills_v2=False` (enable via environment for active scheduling/skills behavior).

**Doc Scope Note**:
- This document now prioritizes current architecture and recent, relevant changelog entries.
- Highly granular implementation logs from earlier phases were trimmed to reduce drift and redundancy; canonical details remain in git history and ticket docs.

---

## Recent Updates (2026-03-06)

### Scheduled Email Hardening + Heartbeat Retirement

**Status**: ✅ **IMPLEMENTED** (code merged/pushed on `Ides-of-March`, doc refresh in progress)

- Retired the legacy heartbeat/watch subsystem across active product surfaces:
  - removed backend runtime startup/shutdown wiring,
  - removed admin endpoints and coordinator/chat-tools integration,
  - removed desktop Configuration "Heartbeat + Watches" UI,
  - deleted related services, prompts, and test coverage.
- Kept backward-compatible no-op `HEARTBEAT_*` settings in `margot-backend/app/config.py` so older local `.env` files do not fail Pydantic settings validation.
- Hardened scheduled Gmail delivery formatting:
  - normalize escaped control sequences before formatting,
  - route markdown-dominant hybrid bodies through the markdown formatter instead of permissive HTML handling,
  - generate UTF-8 MIME output with plain-text fallback for HTML messages.
- Clarified architecture direction: scheduled tasks are now the canonical proactive automation path; the executor's lease heartbeat remains as an internal worker mechanism for stale recovery/cancellation and is not the retired user-facing heartbeat feature.
- Cleaned up desktop Configuration styling while removing the retired surface:
  - `ADMIN_API_KEY` remains under Server settings,
  - config rows now render as simpler solid lighter-gray blocks.

**Files updated (high signal)**:
- `margot-backend/app/config.py`
- `margot-backend/app/main.py`
- `margot-backend/app/routers/admin.py`
- `margot-backend/app/routers/chat.py`
- `margot-backend/app/routers/chat_tools.py`
- `margot-backend/app/workers/task_executor.py`
- `margot-backend/app/mcp/tools/gmail_tools.py`
- `margot-backend/app/mcp/google_cloud_mcp_server.py`
- `margot-backend/tests/unit/test_task_executor_tags.py`
- `margot-backend/tests/test_gmail_tools.py`
- `margot-ui/src/components/ConfigurationPage.tsx`
- `margot-ui/src/styles/design-revamp.css`

**Validation**:
- `./venv/bin/python -m pytest tests/unit/test_task_executor_tags.py -v`
- `./venv/bin/python -m pytest tests/test_gmail_tools.py -v`
- `./venv/bin/python -m pytest tests/test_email_formatter.py -v`
- `./venv/bin/python -m pytest tests/test_cancellation.py tests/unit/test_task_executor_tags.py tests/test_chat_integration.py -q` → `82 passed`
- `npm run build` (from `margot-ui`) → success

---

## Recent Updates (2026-03-04)

### Configuration + OAuth Reconnect + iOS Input/Attachment Refresh

**Status**: ✅ **IMPLEMENTED** (desktop/backend integrated, simulator build validated)

- Added desktop Configuration workspace upgrades:
  - single-section selection UX with pinned section persistence,
  - per-section editable values with draft detection,
  - Save/Clear controls shown only when edits exist.
- Hardened Google OAuth reconnect flows for Gmail connection buttons:
  - slot-aware reconnect/cancel routes with correct request body embedding,
  - stale-flow cancellation + lock protection + stale-connection purge,
  - explicit slot mapping: `work` -> marketing OAuth/client path, `personal` -> productivity OAuth/client path,
  - replace-existing-email handling for clean re-linking.
- Updated desktop chat attachment UX to render attached-file chips above the input bar (instead of an aggregated "N Files Added" indicator).
- Updated iOS chat input and attachment UI to align with site aesthetic:
  - removed translucency from input/attachment surfaces (solid dark fills),
  - redesigned Add Files sheet layout/typography/actions,
  - tuned Add Files title sizing for visual balance.

**Files updated (high signal)**:
- `margot-ui/src/components/ConfigurationPage.tsx`
- `margot-ui/src/services/googleCloudConnectionsApi.ts`
- `margot-ui/src/components/ChatInput.tsx`
- `margot-ui/src/styles/design-revamp.css`
- `margot-backend/app/routers/google_cloud_connections.py`
- `margot-backend/app/services/google_cloud/oauth_service.py`
- `margot-backend/app/services/google_cloud/connection_manager.py`
- `IOS-APP/Margot/Views/ChatInputBar.swift`
- `IOS-APP/Margot/Views/AttachmentPreviewBar.swift`
- `IOS-APP/Margot/Views/ChatView.swift`

**Validation**:
- Slot reconnect verified end-to-end:
  - marketing path (`work`) validated via GA4 account summaries tool call,
  - productivity path (`personal`) validated via Gmail labels tool call.
- `xcodebuild -scheme Margot -sdk iphonesimulator -destination 'platform=iOS Simulator,name=iPhone 17 Pro' build` → build succeeded.

---

## Recent Updates (2026-03-02)

### IDES Follow-Through + Documentation Alignment

**Status**: ✅ **IMPLEMENTED** (branch-local, tests/lint/build passing)

- Restored backward-compatible conversation routes for legacy clients:
  - `GET /api/chat/conversations`
  - `GET /api/chat/conversations/{conversation_id}`
  - `DELETE /api/chat/conversations/{conversation_id}`
- Preserved legacy response shape parity by including per-item `metadata` in compatibility list responses.
- Hardened Deep Research V2 store abstraction boundaries:
  - orchestrator now uses async store-backed accessors for session state and event buffers,
  - maintenance and router call sites updated to await async accessors,
  - store interfaces include explicit ID iteration (`list_ids`) instead of direct internal dict access.
- Completed frontend log hygiene sweep: migrated remaining direct `console.*` calls to shared logger utility and cleaned related lint warnings.
- Updated Deep Research synthesis integration test to mock streaming (`stream_completion`) to match current synthesis service behavior.

**Files updated (high signal)**:
- `margot-backend/app/routers/chat.py`
- `margot-backend/app/routers/deep_research_v2.py`
- `margot-backend/app/services/deep_research_v2/main_orchestrator.py`
- `margot-backend/app/services/research/state_store.py`
- `margot-backend/app/services/research/memory_store.py`
- `margot-backend/tests/test_chat_integration.py`
- `margot-backend/tests/test_deep_v2_lifecycle.py`
- `margot-backend/tests/unit/deep_research_v2/test_main_orchestrator.py`
- `margot-backend/tests/integration/deep_research_v2/test_orchestrator_flow.py`
- `margot-ui/src/components/ScheduledTasksPage.tsx`
- `margot-ui/src/components/ChatMessage.tsx`
- `margot-ui/src/components/VegaChart.tsx`
- `margot-ui/src/components/ErrorBoundary.tsx`
- `margot-ui/src/services/voiceSettings.ts`
- `margot-ui/src/hooks/useAudioPlayback.ts`
- `margot-ui/src/hooks/useSpeechRecognition.ts`
- `margot-ui/src/hooks/useChat.ts`
- `margot-ui/src/App.tsx`

**Validation**:
- `./venv/bin/pytest tests/test_chat_integration.py tests/test_deep_v2_lifecycle.py tests/unit/deep_research_v2/test_main_orchestrator.py tests/integration/deep_research_v2/test_orchestrator_flow.py -q` → `41 passed`
- `npm run lint` (from `margot-ui`) → clean
- `npm run build` (from `margot-ui`) → success

---

## Recent Updates (2026-03-01)

### Scheduled Task Runtime + Mutation Guardrails

**Status**: ✅ **IMPLEMENTED** (branch-local, tests passing)

- Scheduled runs now prepare/inject skill context and support `read_skill` execution path during task loops when Skills V2 is enabled.
- Runtime skill instructions moved to file-based prompt loading:
  - `margot-backend/prompts/scheduled_task_runtime_skill.md`
  - loaded dynamically by `TaskExecutor` each run with fallback protection.
- Runtime skill expanded for Google Cloud workflows with artifact-first guidance (`/tmp/...json`) and explicit coverage/readback requirements.
- Global verification contract strengthened for scheduled tasks:
  - fail if no successful tool execution occurred,
  - fail when prompt-required file writes are missing,
  - fail when file writes are not read-back verified,
  - fail when model self-reports `VERIFIED: false`.
- Non-destructive update guard added for preserve/append/upsert tasks:
  - detects suspicious file truncation and fails run unless prompt explicitly allows replacement.

**Files updated**:
- `margot-backend/app/workers/task_executor.py`
- `margot-backend/prompts/scheduled_task_runtime_skill.md`
- `margot-backend/skills/google-drive-sheets/SKILL.md`
- `margot-backend/skills/tool-routing/SKILL.md`
- `margot-backend/tests/test_cancellation.py`

**Validation**:
- `./venv/bin/pytest tests/test_cancellation.py tests/test_browser_control_hybrid_writeback.py tests/test_trace_emitter.py`

---

## Recent Updates (2026-02-27)

### Scheduled Task Reliability Hardening (PageSpeed -> Sheets)

**Status**: **IMPLEMENTED** (branch-local, tests passing)

- Removed chat-level deterministic PageSpeed fast-path to preserve standard coordinator behavior in chat.
- Scheduled executor now treats PageSpeed->Sheets as a guarded mutation workflow with enforced write/read verification and coverage checks (`analyzed_url_count` vs `rows_written` / expected URL count).
- For this workflow class, deterministic backend fallback now runs in the same execution pass on verification or timeout failure conditions.
- Backend writeback tab selection is now prompt-aware and timezone-aware for `current month` instructions (defaults to `America/New_York` when timezone is not explicit).
- Template v2 tab handling remains auto-width (`A2:G6` -> `A2:V6`) with strict readback verification.

**Files updated**:
- `margot-backend/app/workers/task_executor.py`
- `margot-backend/app/mcp/tools/browser_control.py`
- `margot-backend/app/services/learning/trace_emitter.py`
- `margot-backend/tests/test_cancellation.py`
- `margot-backend/tests/test_browser_control_hybrid_writeback.py`
- `margot-backend/tests/test_trace_emitter.py`

**Validation**:
- `./venv/bin/pytest tests/test_browser_control_hybrid_writeback.py tests/test_cancellation.py tests/test_trace_emitter.py`

---

## Recent Updates (2026-02-22)

### Teach Recording Lifecycle Hardening (Upwork Flow Reliability)

**Status**: **IMPLEMENTED** (local branch changes validated by tests/build)

Focused on deterministic Teach behavior when users upload files and navigate within Upwork tabs:

- Recorder verification now distinguishes active listeners vs stale localStorage flags and defers checks when Playwright evaluate is blocked by native file chooser modal state.
- Start path now surfaces `modal_state_blocked` with actionable guidance rather than generic start failures.
- Stop flow now re-focuses the session-origin tab before teardown and `stop_recording_any_tab` now skips non-http(s) tabs to avoid selecting `chrome://new-tab-page`.
- Stop service returns explicit `no_events_captured` (with `raw_event_count`) when zero events are captured, avoiding success responses that previously produced empty/ambiguous preview outcomes.
- Status polling now attempts same-origin tab focus, re-arms recorder listeners on same-origin navigations with `preserve_existing=True`, and persists max observed event count from in-page storage.
- Frontend Teach stop is now single-flight (`teachStopInFlight`) with disabled `Stopping...` button state and deactivates Teach UI only on terminal outcomes.

**Files updated**:
- `margot-backend/app/services/browser_control/recording.py`
- `margot-backend/app/services/browser_control/recording_service.py`
- `margot-backend/tests/test_recording_api.py`
- `margot-ui/src/App.tsx`

**Validation**:
- `./venv/bin/pytest tests/test_recording_api.py tests/test_recording_flows.py`
- `npm run build` (from `margot-ui`)

---

## Recent Updates (2026-02-21)

### TEACH Upload Reliability (Upwork + Recorded Flows)

**Status**: **IMPLEMENTED** (local branch changes validated by tests)

Improved recording and deterministic replay for file uploads (resume/attachments), with backward compatibility for legacy flows:

- Recorder now captures `input[type=file]` changes as `file_upload` events (including fallback input-event handling).
- Event-to-script conversion now emits explicit `upload_file` steps and infers stable placeholders (`resume_path`, `cover_letter_path`, `portfolio_path`, or slug fallback).
- Checkpoint inference now emits `file_upload` checkpoints for upload steps.
- Ralph deterministic executor now supports `upload_file` directly via `browser_file_upload`, with clearer error extraction and reporting.
- Legacy recorded steps (`fill`/`type` with upload-like selectors + path placeholders) are auto-normalized to `upload_file` to avoid silent replay failures.
- Upload execution primes likely upload controls before sending files and falls back to `resume_path` if unresolved placeholder keys survive resolution.
- Upwork deterministic flow definitions were aligned to use explicit `upload_file` resume-attach steps.

**Files updated**:
- `margot-backend/app/services/browser_control/recording.py`
- `margot-backend/app/services/browser_control/ralph_loop.py`
- `margot-backend/app/services/browser_control/skills/flows/upwork_apply.json`
- `margot-backend/app/services/browser_control/skills/upwork_proposals.md`

**Validation**:
- `./venv/bin/pytest tests/test_ralph_loop.py`
- `./venv/bin/pytest tests/test_recording_flows.py tests/test_checkpoint_inference.py`

---

## Recent Updates (2026-02-19)

### Call-of-the-Lobster-2 Sprint (LOBSTER2-001 through LOBSTER2-012)

**Status**: **IMPLEMENTED** on `call-of-the-lobster` (latest: `0382d9a`)

Contract-driven browser autonomy hardening with deterministic recovery and release gating:

- **LOBSTER2-001/002/003**: Unified skill inventory + deterministic shared selector + capability policy enforcement.
- **LOBSTER2-004/005**: Canonical browser failure taxonomy and trace artifact capture for Ralph/adapter failures.
- **LOBSTER2-006/007**: Candidate skill generation from trace with validation chain and shadow replay decisions.
- **LOBSTER2-008**: Deterministic Upwork adapter v1 checkpoint workflow.
- **LOBSTER2-009**: Bounded recovery orchestrator loop with persisted run-state (`test-artifacts/lobster2/recovery/`).
- **LOBSTER2-010/011**: Eval harness packs + CI/pre-release quality gates (stage1/stage2/production) and gate artifacts.
- **LOBSTER2-012**: Rollout telemetry dimensions, scorecard CLI, and operator runbook.

**Primary artifacts/docs**:
- Contract: `february-sprint/call-of-the-lobster-2/LOBSTER2-IMPLEMENTATION-CONTRACT.md`
- Evals/gates: `margot-backend/scripts/run_lobster2_evals.py`, `margot-backend/scripts/run_lobster2_gates.py`
- Scorecard: `margot-backend/scripts/lobster2_scorecard.py`
- Runbook: `margot-backend/docs/runbooks/lobster2-operations.md`

---

### 19. Email Formatter Service

**Status**: **IMPLEMENTED** (2025-12-04)

**Overview**: Converts markdown content to professionally styled HTML emails with proper formatting for tables, code blocks, and visual hierarchy.

**Purpose**: When Margot sends emails via Gmail, the content is converted from markdown to beautiful HTML that renders properly in email clients.

**Key Features**:
- **Markdown Extensions**: tables, fenced_code, nl2br, sane_lists
- **Professional Styling**: Apple-style font stack, responsive tables
- **Smart Formatting**:
 - Positive percentages (+6%) highlighted in green
 - Negative percentages (-13%) highlighted in red
 - Tables with alternating row colors and hover states
 - Code blocks with dark theme styling
 - Blockquotes with blue accent border

**Email CSS Highlights**:
```css
- Font: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto
- Tables: Collapse borders, hover highlights, zebra striping
- Code: Dark theme (pre), light inline (code)
- Metrics: Green for positive, red for negative percentages
- Footer: "Report generated by Margot | Mountain Meadow Systems"
```

**API**:
```python
from app.services.email_formatter import format_email_html

html_email = format_email_html(markdown_content)
```

**Methods**:
| Method | Description |
|--------|-------------|
| `markdown_to_html(content)` | Full conversion with template |
| `to_plain_text(content)` | Fallback plain text version |
| `_preprocess_markdown(content)` | Fix table formatting |
| `_postprocess_html(html)` | Add percentage highlighting |

**Files**:
- `margot-backend/app/services/email_formatter.py` - Email formatter service

---

### 20. Scheduled Tasks System

**Purpose**: Automated task scheduling and execution with LLM-powered coordinator workflows

**Status**: **FULLY IMPLEMENTED** (2026-03-06 current baseline) — Executor V2 with continuations, cooperative cancellation, and canonical proactive automation routing

Scheduled tasks are now the only supported proactive automation surface. The retired heartbeat/watch subsystem should not be treated as an active runtime path. The lease heartbeat below refers only to the executor's internal lock-renewal mechanism.

**Architecture**:
```
┌─────────────────────────────────────────────────────────────┐
│ Scheduled Tasks Router (/api/scheduled-tasks)              │
│                                                             │
│ • CRUD endpoints (create, read, update, delete)            │
│ • Control endpoints (pause, resume, run, stop)             │
│ • Max 25 active tasks per user                             │
└──────────────────┬──────────────────────────────────────────┘
                   │
┌──────────────────▼──────────────────────────────────────────┐
│ Task Executor (background worker)                          │
│                                                             │
│ • Poll loop with atomic claim (FOR UPDATE SKIP LOCKED)     │
│ • Execution presets (short/standard/long/extended/custom)   │
│ • Slice-based execution with continuation support          │
│ • Lease heartbeat for stale recovery                       │
│ • Cooperative cancellation                                 │
│ • Write-verification guardrails                            │
└──────────────────┬──────────────────────────────────────────┘
                   │
     ┌─────────────┼─────────────────────┐
     │             │                     │
┌────▼─────┐ ┌────▼──────────┐ ┌────────▼────────────────┐
│ Coord.   │ │ Runtime Skill │ │ Verification Engine     │
│ ReAct    │ │ Prompt        │ │                          │
│ Loop     │ │               │ │ • Sheets write/readback │
│          │ │ • Non-destruct│ │ • File write/readback   │
│ • LLM    │ │   defaults    │ │ • Coverage checks       │
│ • Tools  │ │ • Artifact-   │ │ • Truncation detection  │
│ • Result │ │   first mode  │ │ • Self-report parsing   │
│   trunc. │ │ • RESET       │ │ • Destructive guard     │
│          │ │   protocol    │ │                          │
└──────────┘ └───────────────┘ └──────────────────────────┘
```

**Schedule Modes**:

| Mode | Fields Used | Description |
|------|------------|-------------|
| `once` | `due_at` | Single execution at specified time |
| `daily` | `time_of_day` | Every day at specified time |
| `weekly` | `time_of_day`, `day_of_week` | Weekly on specified day (0=Mon) |
| `monthly` | `time_of_day`, `day_of_month` | Monthly on specified date |
| `interval` | `interval_minutes` | Repeating interval |
| `cron` | `cron_expression` | Full cron syntax (via croniter) |

All times are timezone-aware (default: `America/New_York`).

**Execution Presets** (V2):

| Preset | Timeout/Slice | Iterations | Continuation | Max Total Runtime |
|--------|--------------|------------|--------------|-------------------|
| `short` | 120s | 1× base | No | 120s |
| `standard` | 600s | 2× base | Yes | 1,800s (30min) |
| `long` | 1,800s | 4× base | Yes | 7,200s (2hr) |
| `extended` | 3,600s | 6× base | Yes | 86,400s (hard cap) |
| `custom` | from task | from task | from task | from task |

Base iterations = `coordinator_max_tool_iterations` (default 30). All values clamped to hard caps.

**Task Executor**:

The executor runs as a background worker polling for due tasks:

- **Claim**: Atomically claims a batch of due tasks using `SELECT ... FOR UPDATE SKIP LOCKED`, also recovering stale leases (where `lease_expires_at < NOW()`)
- **Heartbeat**: Every 15 seconds, extends lease and checks for cancellation requests
- **ReAct Loop**: Non-streaming coordinator loop with tool execution, result truncation (10K chars), and iteration tracking
- **Continuations**: When a slice finishes without completing, state (messages, tool call counts, runtime) is persisted to `task_execution_state` and the task is re-queued immediately with `next_run_at = NOW()`
- **State Pruning**: Before saving, messages are pruned to last 100 non-system entries and tool results halved iteratively until total serialized size ≤ 2MB

**Execution Paths**:
1. **Continuation**: `current_execution_id` set AND state row exists → resume from saved messages
2. **Manual (pre-claimed)**: From `/run` endpoint → execution row pre-created atomically
3. **Scheduled (new)**: Create fresh execution row

**API Endpoints** (`/api/scheduled-tasks`):

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/` | List tasks with status filter, pagination, counts by status |
| `POST` | `/` | Create task (max 25 active enforced) |
| `GET` | `/{task_id}` | Get task + last 20 executions; `include_slices=true` for slice details |
| `PATCH` | `/{task_id}` | Update task; recomputes `next_run_at` if schedule fields change |
| `DELETE` | `/{task_id}` | Hard delete (cascades to executions/slices/state) |
| `POST` | `/{task_id}/pause` | Set status=paused; triggers cancellation if currently running |
| `POST` | `/{task_id}/resume` | Set status=active, reset `consecutive_errors=0`, recompute `next_run_at` |
| `POST` | `/{task_id}/run` | Manual trigger with atomic deduplication (`FOR UPDATE`); returns `already_running` if lease active |
| `POST` | `/{task_id}/stop` | Sets `cancellation_requested_at`; executor detects within ~15s |

**Verification System**:

All task completions pass through a verification engine that checks for correctness:

| Check | Trigger | Behavior |
|-------|---------|----------|
| No tool execution | Always | Fail if no successful tool call occurred |
| Unverified Sheets writes | Sheets write tools called | Fail unless every write was followed by a readback |
| Unverified file writes | File write tools called | Fail unless every write was followed by a read |
| Coverage mismatch | PageSpeed workflows | Fail if `analyzed_url_count` ≠ `rows_written` |
| Destructive write | Non-destructive task | Fail if rewrite/overwrite/truncate detected in non-destructive context |
| Suspicious truncation | File writes | Fail if post-write file size < 65% of pre-write size |
| Self-report failure | Model output | Fail if model outputs `VERIFIED: false` |
| Wrong file path | File writes | Fail if writes target unexpected paths |

**Tool Categories**:

| Category | Tools |
|----------|-------|
| Sheets Write | `gcloud_sheets_update_values`, `gcloud_sheets_append_values`, `gcloud_sheets_batch_update`, `gcloud_sheets_clear_range`, `gcloud_sheets_copy_paste_range`, `gcloud_sheets_spreadsheet_batch_update` |
| Sheets Verify | `gcloud_sheets_get_values`, `gcloud_sheets_get_multiple_ranges`, `gcloud_sheets_get_metadata` |
| File Write | `write_file`, `create_file`, `edit_block`, `file_write` |
| File Verify | `read_file`, `view`, `file_read` |
| Parallel Safe | `gcloud_pagespeed_compare_mobile_desktop` |

**Cooperative Cancellation**:

Two-layer architecture for graceful task stopping:
1. `/stop` endpoint (or `/pause` on running task) sets `cancellation_requested_at = NOW()` in the database
2. Heartbeat loop (every 15s) reads the column back and sets an in-memory `cancel_event`
3. Executor checks `cancel_event.is_set()` before each LLM call and before each sequential tool call
4. Raises `TaskCancelled` exception → status recorded as `cancelled`

**Runtime Skill Prompt**:

Loaded from `margot-backend/prompts/scheduled_task_runtime_skill.md` and injected as a second system message for every task execution. Key behaviors:
- Non-destructive by default (append/upsert, not replace)
- Strict 4-phase flow for Google Cloud tasks: Collect → Normalize → Apply → Verify
- Artifact-first mode for high-volume runs (persist to `/tmp/...json`)
- RESET protocol when verification fails: re-read → identify → corrective action → re-verify
- `VERIFIED: true/false` output contract for self-reporting

**Auto-Disable**: After 3 consecutive errors, task status is set to `failed`. Resume via `/resume` resets `consecutive_errors = 0`.

**Configuration** (from `app/config.py`):

| Setting | Default | Description |
|---------|---------|-------------|
| `task_executor_enabled` | `False` | Enable the executor worker |
| `task_executor_batch_size` | `5` | Tasks claimed per poll cycle |
| `task_executor_lease_seconds` | `300` | Lease duration before stale recovery |
| `task_executor_max_daily_executions` | `200` | Daily execution cap |
| `task_executor_max_attempt_timeout_seconds` | `3,600` | Hard cap per slice |
| `task_executor_max_attempt_iterations` | `300` | Hard cap iterations per slice |
| `task_executor_hard_total_runtime_seconds` | `86,400` | Hard cap total (24h) |
| `task_executor_lease_heartbeat_seconds` | `15` | Heartbeat interval |

**Poll Intervals**: 2s when work found, 15s when idle. Maintenance (prune old executions) every 24h.

**Key Files**:

| File | Purpose |
|------|---------|
| `margot-backend/app/routers/scheduled_tasks.py` | REST API (9 endpoints) |
| `margot-backend/app/workers/task_executor.py` | Executor worker (~2,700 lines) |
| `margot-backend/app/workers/execution_presets.py` | Preset resolution |
| `margot-backend/prompts/scheduled_task_runtime_skill.md` | Runtime guidance prompt |
| `margot-backend/alembic/versions/013_add_scheduled_tasks.py` | Initial schema |
| `margot-backend/alembic/versions/014_task_executor_v2_continuations.py` | V2: presets, slices, state |
| `margot-backend/alembic/versions/015_cancellation_support.py` | Cancellation column |
| `margot-backend/tests/test_cancellation.py` | Cancellation + verification tests |
| `margot-backend/tests/test_execution_presets.py` | Preset resolution tests |
| `margot-ui/src/components/ScheduledTasksPage.tsx` | Desktop UI |
| `margot-ui/src/services/scheduledTasksApi.ts` | Desktop API client |
| `IOS-APP/Margot/Views/ScheduledTasksView.swift` | iOS UI |
| `specs/scheduled-tasks-v1.md` | V1 specification |
| `specs/scheduled-tasks-v2-runtime-continuations.md` | V2 spec (continuations) |
| `specs/scheduled-tasks-v2-runtime-ux.md` | V2 spec (UX) |

**Database Tables** (see Database Architecture section):
- `scheduled_tasks` — Task definitions and scheduling configuration
- `task_executions` — Execution history and results
- `task_execution_slices` — V2 slice-based execution records
- `task_execution_state` — V2 continuation state for resumable tasks

---

## Recent Updates (2026-02-17)

### Call-of-the-Lobster Sprint (LOBSTER-01 through LOBSTER-13)

**Status**: **IMPLEMENTED** — merged to `main`

Three capability pillars delivering 11 tickets across backend and iOS:

#### Pillar 1: Unrestricted Computer Use (LOBSTER-01/02/03)

Promotes shell execution and browser navigation from specialized modes to always-available coordinator fallbacks.

- **LOBSTER-01 — Tiered Tool Selection**: Coordinator prompt rewritten with 4-tier strategy: purpose-built tools → shell fallback → browser navigation → direct answer. Desktop Commander file operations remain Tier 1 purpose-built tools.
- **LOBSTER-02 — Browser Lite**: 6 lightweight browser tools (`browser_navigate`, `browser_snapshot`, `browser_click`, `browser_type`, `browser_press_key`, `browser_wait_for`) always available without toggle. Full Ralph Loop orchestration still requires Browser Control mode.
- **LOBSTER-03 — Shell Safety Guardrails**: Pre-execution safety analysis for shell commands and AppleScript. Three levels: `SAFE` (auto-execute), `NEEDS_CONFIRMATION` (coordinator asks user), `BLOCKED` (destructive ops like `rm -rf`, `sudo`, `mkfs`). Pipe chain decomposition, `python -c` scanning, AppleScript `do shell script` extraction.

**Files**: `app/services/shell_safety.py` (new), `prompts/coordinator.txt` (modified), `tests/test_shell_safety.py` (new, 30+ tests)

#### Pillar 2: Self-Extending Skills (LOBSTER-04/05/06)

Autonomous tool generation: natural language → validated Python → hot-registered coordinator tool.

- **LOBSTER-04 — Skill Generator Pipeline**: `SkillGenerator` class calls LLM to produce `skill.py` + `skill_meta.json` + `test_skill.py`. AST-level validation via `SkillValidator` (import whitelist, banned pattern detection, signature verification). Pytest runner with 30s timeout. Output: `generated_skills/{name}/`.
- **LOBSTER-05 — Skill Executor & Hot-Registration**: `SkillExecutor` dynamically imports and runs skills with `asyncio.wait_for` timeout. `SkillRegistry` loads `registry.json`, generates OpenAI function-format tool defs with `skill_` prefix. REST API: `GET/DELETE /api/generated-skills`. Hot-registration in `initialize_tools_cache()`.
- **LOBSTER-06 — Coordinator Skill Integration**: 3 coordinator tools (`create_skill`, `list_generated_skills`, `delete_skill`). Prompt section registration via `coordinator_prompts.py`. 20-skill cap. Hot-registration updates `_TOOLS_CACHE` after successful creation.

**Files**: `app/services/skill_generator.py`, `skill_validator.py`, `skill_executor.py`, `skill_registry.py` (new), `app/routers/generated_skills.py` (new), `generated_skills/registry.json` (new), `tests/test_skill_validator.py` (new)
**Feature Flag**: `enable_generated_skills` (default: `false`)

#### Pillar 3: Proactive Behavior Extensions (LOBSTER-07/08/09/13)

This sprint originally added the heartbeat/watch subsystem. That feature has since been retired in favor of scheduled tasks, and the runtime/admin/config surfaces for heartbeat and watches were removed on 2026-03-06.

#### Test Coverage

All sprint tickets include unit tests. Latest merged regression baseline: **1248 passed, 1 skipped, 0 failed** (backend unit suite, e2e/integration excluded).

---

## Recent Updates (2026-02-12)

### Reminder + Notification Production Hardening

**Status**: **IMPLEMENTED AND VERIFIED**

**Backend** (`margot-backend/`):
- Notification/reminder runtime now validated in production-style mode:
 - `WORKER_MODE=dedicated`
 - `NOTIFICATION_ORCHESTRATOR_ENABLED=true`
 - `APNS_ENABLED=true`
- APNs credential path and environment wiring validated with live delivery attempts.
- Reminder smoke tests repeatedly verified:
 - `scheduled_reminders` insert
 - worker dispatch
 - `notification_events` creation
 - APNs provider acceptance (`200`)
- Added service templates/docs for long-running worker operation:
 - `margot-backend/deploy/notifications/margot-reminder-worker.launchd.plist`
 - `margot-backend/deploy/notifications/margot-reminder-worker.service`
 - `margot-backend/deploy/notifications/README.md`

**iOS + APNs Setup Alignment** (`IOS-APP/Margot/`):
- Added explicit push entitlements per build configuration:
 - `Margot.Debug.entitlements` (`aps-environment=development`)
 - `Margot.Release.entitlements` (`aps-environment=production`)
- Wired `CODE_SIGN_ENTITLEMENTS` for Debug/Release in Xcode project settings.
- Added upload compliance key in `Info.plist`:
 - `ITSAppUsesNonExemptEncryption=false`

### Notification Tap Crash Regression Note (Critical)

**Status**: **FIXED**

**Issue**:
- TestFlight crash on tapping push notifications in `NotificationDelegate.userNotificationCenter(_:didReceive:)`.

**Root Cause Pattern**:
- Async delegate bridge path was unstable for this callback pattern in production builds.

**Fix Implemented**:
- Use completion-handler delegate signatures (non-async) in `NotificationDelegate`:
 - `userNotificationCenter(_:willPresent:withCompletionHandler:)`
 - `userNotificationCenter(_:didReceive:withCompletionHandler:)`
- Always call completion handler (`defer { completionHandler() }`).
- Post app-navigation/reply notifications on main queue (`DispatchQueue.main.async`).

**Regression Guard**:
- Do not reintroduce async-only `UNUserNotificationCenterDelegate` handlers for tap/reply flow without TestFlight validation.

---

## Recent Updates (2026-02-11)

### iOS Chat UX/Performance Stabilization

**Status**: **MERGED TO MAIN**

**Overview**: Stabilized iOS chat behavior under heavy threads and keyboard transitions, with focused fixes for bottom overlap, startup responsiveness, and media-related jank.

**Key Changes** (`IOS-APP/Margot/`):
- `Views/ChatView.swift`
 - Migrated input bar layout to `.safeAreaInset(edge: .bottom)` for native keyboard-safe scrolling behavior.
 - Added controlled auto-scroll scheduling and reduced scroll thrash during streaming/keyboard transitions.
 - Simplified bottom spacing strategy with explicit bottom anchor spacer and reliable empty-state centering.
- `Services/ConnectionMonitor.swift`
 - Added `isCheckingBackend` state + overlap guard and minimum interval throttle for backend checks.
 - Added `force` path for explicit retry actions.
- `Views/ConnectionBadge.swift`
 - Added explicit "Connecting" state while backend checks are in-flight.
- `Views/MessageBubble.swift`
 - Cached parsed content segments to avoid repeated markdown/chart parsing churn.
 - Deferred rich media subtree rendering by one yield to prioritize text paint.
- `Utilities/VegaLiteDetector.swift`
 - Added cheap chart-parsing pre-check to skip expensive parsing for normal markdown.
- `ViewModels/ChatViewModel.swift`
 - Added background media prefetch actor (`MediaPrefetcher`) for message/search/video thumbnails.
- `Utilities/Haptics.swift`
 - Reused prepared feedback generators and disabled simulator haptics execution path to avoid startup noise.
- `Views/ChatInputBar.swift`
 - Disabled autocorrection for chat input to reduce candidate/autocorrect pipeline churn.

**Validation**:
- iOS build verified after incremental slices with `xcodebuild` (simulator target): **BUILD SUCCEEDED**.
- Fixes merged and published on `main` via commit `35d05a1`.

### Backend/Repo Alignment Follow-Ups

**Status**: **MERGED TO MAIN**

**Changes**:
- Added Alembic compatibility placeholder revision to restore historical graph continuity:
 - `margot-backend/alembic/versions/008_create_rag_documents.py`
- Added latest reporting template asset for PageSpeed workflow operations:
 - `Gate Depot Reports - Template v2.csv`
- Updated coordinator prompt content in:
 - `margot-backend/prompts/coordinator.txt`

---

## Recent Updates (2026-02-10)

### Conversation History Foundation Closeout (Slices A-M)

**Status**: **COMPLETED**

**Overview**: Conversation history work is now closed out across backend, desktop, and iOS for planned foundation slices A-M, including automated validation gates and paired manual race-condition QA.

#### Slice L: Jump-to-Date (Desktop)

- Added month jump controls in the desktop chat library sidebar:
 - loaded-month quick jump with per-month counts,
 - explicit `type="month"` target input with "Load & Jump" for not-yet-loaded months.
- Added pagination-aware jump flow that loads older pages until the target month appears (or history ends).
- Added hardening for long-running jump flows:
 - single-flight load guards,
 - cancel pending jump,
 - loop-stall detection for no-growth pagination responses,
 - status feedback for found/not-found/error paths.

#### Slice M: Matrix Closeout

- Automated validation gates passed:
 - Backend: `./venv/bin/pytest tests/test_conversation_metadata.py tests/test_conversation_service.py -q` -> **39 passed**
 - Desktop: `npm run build` -> passed
 - iOS: `xcodebuild ... build` -> **BUILD SUCCEEDED**
- Added backend reconciliation coverage for closeout:
 - cross-page bulk delete selection behavior,
 - stale pinned reorder rejection after cross-client pin-state drift,
 - deterministic append behavior for partial reorder requests.
- Paired manual runbook sweep executed and passed:
 - Scenario A (bulk selection across pagination + virtualization): PASS
 - Scenario B (desktop/iOS reorder race reconciliation): PASS
 - Scenario C (cross-client delete with stale desktop selection): PASS

#### Desktop Stability and UX Follow-Ups

- Fixed chat library flicker/scroll reset regression by isolating clock re-renders and stabilizing conversation list props in `margot-ui/src/App.tsx`.
- Polished select-mode toolbar button alignment and wrapping behavior in `margot-ui/src/index.css`.
- Updated Last 7 Days section accent to match green styling in `margot-ui/src/components/ConversationList.tsx`.
- Enabled collapse/expand behavior for `Pinned` and `Last 7 Days` sections with persisted accordion state in `margot-ui/src/components/ConversationList.tsx`.

#### Source-of-Truth Tracker Docs

- Final matrix and audit closeout captured in:
 - `IOS-BROWSER/misc/README.md`
 - `IOS-BROWSER/misc/CONVERSATION-INTEGRATION-TEST-MATRIX-001.md`
 - `IOS-BROWSER/misc/CONVERSATION-DONE-AUDIT-001.md`
 - `IOS-BROWSER/misc/CONVERSATION-STATE-CONSISTENCY-001.md`
 - `IOS-BROWSER/misc/CONVERSATION-MATRIX-MANUAL-QA-RUNBOOK-001.md`

---

## Recent Updates (2026-02-05)

### LinkedIn Recording Reliability (Browser Control)

**Status**: **IMPLEMENTED**

**Overview**: Fixed recorder start/stop reliability for LinkedIn by hardening Playwright MCP result parsing, verifying recorder activation, and keeping recording attached to the current tab.

**Key Fixes**:
- MCP `browser_evaluate` results can arrive wrapped in markdown (`### Result`) and/or double-encoded JSON. Parsing now unwraps and extracts JSON reliably.
- Recorder verification now parses wrapped payloads, logs raw snippets on failure, and checks localStorage for active state.
- `stop_recording` uses the same hardened parser, preventing false `not_active` when recording exists.
- Recording now stays on the current tab (no `window.open`) to avoid tab-selection ambiguity.

**Files Updated**:
- `margot-backend/app/services/browser_control/recording.py`
- `margot-backend/app/mcp/tools/browser_control.py`

---

## Recent Updates (2026-02-02)

### Skills Metadata + Scaffolding

**Status**: **IMPLEMENTED**

**Highlights**:
- New frontmatter fields: `homepage`, `primary_env`, `requires`, `install` (unknown keys now error).
- Strict nested validation (no implicit string → list coercion for nested fields).
- Connection requirements use `requires.connections`: `marketing`, `productivity`, `custom`.
- Scaffolding scripts: `margot-backend/scripts/init_skill.py` and `margot-backend/scripts/package_skill.py`.
- Template location: `margot-backend/scripts/templates/skill/SKILL.md`.
- Backfilled metadata for high-impact skills (Firecrawl, GA4, email, and all AppleScript skills).

---

## Recent Updates (2026-01-29)

### iOS Vega-Lite Chart Rendering (IOS-FEAT-002)

**Status**: **IMPLEMENTED**

**Location**: `IOS-APP/Margot/`

**Overview**: Detect Vega-Lite JSON specifications in message content and render them as interactive charts using WKWebView + Vega-Embed, instead of displaying raw JSON code blocks.

#### New Files Created

1. **`Utilities/VegaLiteDetector.swift`** - Detection and extraction utilities:
 - `ContentSegment` enum for markdown/chart content
 - `isVegaLiteSpec(_:)` - Detects Vega-Lite JSON by `$schema` or structure (data + mark/encoding)
 - `splitContentByCharts(_:)` - Parses markdown to extract Vega-Lite code blocks
 - `containsVegaLiteSpec(_:)` - Quick check if content has any charts

2. **`Views/VegaLiteChartView.swift`** - Chart rendering component:
 - `VegaLiteChartView` - SwiftUI wrapper with loading/error states
 - `VegaLiteWebView` - UIViewRepresentable wrapping WKWebView
 - HTML template loading Vega/Vega-Lite/Vega-Embed from CDN
 - Dark theme config (white labels, brandGreen marks)
 - JavaScript message handler for load completion and height detection

#### Files Modified

1. **`Views/MessageBubble.swift`**:
 - Added `MessageContentView` component that splits content into segments
 - Updated `MessageBubble` to use `MessageContentView` for assistant messages
 - Updated `StreamingMessageBubble` to use `MessageContentView`
 - User messages continue to render plain markdown (no chart detection)

2. **`Info.plist`**:
 - Added explicit `NSExceptionDomains` for Tailscale IP and localhost
 - Fixes ATS policy blocking HTTP connections to backend

#### How It Works

1. When a message is rendered, `MessageContentView` parses the content
2. `VegaLiteDetector.splitContentByCharts()` identifies JSON code blocks
3. Valid Vega-Lite specs (detected by `$schema` or structure) become `VegaLiteChartView`
4. Other content remains as standard `Markdown` rendering
5. Charts load in WKWebView with dark theme, showing loading spinner then chart

#### Dark Theme Colors

| Element | Value |
|---------|-------|
| Background | transparent |
| Axis labels | rgba(255,255,255,0.7) |
| Grid lines | rgba(255,255,255,0.1) |
| Mark color | #22c55e (brandGreen) |

#### Chart Sizing

- Width: container (responsive)
- Height: from spec or default 300pt
- Max height: 400pt

---

## Recent Updates (2026-01-27)

### iOS App Rebuild & Advanced Settings (iOS-010)

**Status**: **IMPLEMENTED**

**Location**: `IOS-APP/Margot/`

**Overview**: The iOS app was rebuilt with improved architecture in `IOS-BROWSER/` directory. iOS-010 adds advanced settings for power users including specialized agent toggles, model parameters, and debug tools.

#### iOS-010: Advanced Settings & Configuration

**New File Created**:
- `Views/AdvancedSettingsView.swift` - Advanced settings panel with three sections

**Files Modified**:
1. `ViewModels/AppSettings.swift` - Added new `@AppStorage` properties:
 - Specialized agents: `useFreya`, `useNanoBanana`, `useVeo`, `useBrowserControl`
 - Model parameters: `temperature` (Double), `maxTokens` (Int)
 - Debug: `showDebugInfo`

2. `Models/ChatRequest.swift` - Added agent mode fields:
 - `useFreya`, `useNanoBanana`, `useVeo`, `useBrowserControl`
 - Mapped to snake_case for API: `use_freya`, `use_nano_banana`, `use_veo`, `use_browser_control`

3. `Views/SettingsView.swift` - Added NavigationLink to AdvancedSettingsView

4. `ViewModels/ChatViewModel.swift` - Passes all advanced settings to ChatRequest

#### Advanced Settings Features

**Specialized Agents Section**:
- Freya toggle - Code generation and debugging subagent
- Nano Banana toggle - FLUX image generation
- Veo toggle - Google Veo video generation
- Browser Control toggle - Automated web browsing

**Model Parameters Section**:
- Temperature slider (0.0-1.0, step 0.1) - Controls response randomness
- Max Tokens slider (1024-16384, step 1024) - Controls response length
- Human-readable display (e.g., "4K", "8K", "16K")

**Debug Section**:
- Show Debug Info toggle - Display token usage and timing
- Export Logs button - Share sheet with app diagnostics

#### API Request Format

```json
{
 "messages": [...],
 "temperature": 0.3,
 "max_tokens": 4096,
 "use_freya": false,
 "use_nano_banana": false,
 "use_veo": false,
 "use_browser_control": false,
 "enable_memory": true,
 "enable_reasoning": false,
 "use_light_research": false,
 "use_deep_research_v2": false
}
```

---

## Recent Updates (2026-01-13)

### MCP Client Initialization Timeout Protection

**Status**: **IMPLEMENTED**

**Problem**: Backend server would hang indefinitely during startup if MCP subprocess clients (Desktop Commander, GitHub, Google Cloud) were slow to respond. The blocking `subprocess.Popen.stdout.readline()` calls inside async functions caused the entire server to freeze.

**Solution**: Added `asyncio.wait_for()` timeouts (30 seconds) around each MCP client initialization in `main.py`. If an MCP client times out, the server continues starting and the client will initialize lazily on first use.

**Files Modified**:
- `app/main.py` - Added 30s timeouts to MCP initialization with `asyncio.wait_for()`

**Configuration**:
```python
MCP_INIT_TIMEOUT = 30 # seconds

# Desktop Commander with timeout
dc_client = await asyncio.wait_for(get_desktop_commander_client(), timeout=MCP_INIT_TIMEOUT)

# GitHub MCP with timeout
github_client = await asyncio.wait_for(get_github_client(), timeout=MCP_INIT_TIMEOUT)

# Google Cloud MCP with timeout
gcloud_client = await asyncio.wait_for(get_google_cloud_client(), timeout=MCP_INIT_TIMEOUT)
```

**Behavior**:
- If MCP client initializes within 30s: Normal operation, tools available immediately
- If MCP client times out: Warning logged, server continues, client initializes on first tool use
- Prevents server from hanging indefinitely during startup

---

## Recent Updates (2026-01-02)

### Scout PSI Audit Agent Removed

**Status**: **REMOVED**

**Reason**: The Scout Agent's LLM-based ReAct loop was unreliable for the full 6-stage audit workflow. The coordinator would frequently stop after spreadsheet creation without completing the Google Doc generation, PDF attachment, and email delivery stages.

**Files Deleted**:
- `app/services/scout_agent/` - Scout agent directory
- `app/routers/scout_agent.py` - Scout agent router
- `app/routers/scout.py` - Scout API router
- `app/services/scout_*.py` - All Scout services (service, state, validator, retry, history, logging, report_builder)
- `skills/scout-audit/` - Scout audit skill
- `skills/audit-mappings/` - Audit mappings skill
- `skills/psi-report-format/` - PSI report format skill
- `skills/gate-depot-config/` - Gate Depot config skill
- `skills/light-exports-config/` - Light Exports config skill
- `skills/client-config-template/` - Client config template skill

**Files Modified**:
- `app/main.py` - Removed scout router registration
- `app/services/coordinator_prompts.py` - Removed Scout system prompt

**Skills System**: Skills V2 is available via `skills_selector.py` and is feature-flagged globally by `enable_skills_v2` (default `False`), with usage across coordinator chat, browser-control flows, and scheduled-task execution when enabled. Skills under backend `skills/` are discovered automatically and selected by task/url/agent-type relevance. See [Skills Framework V2](#skills-framework-v2-browser-006-skills-001) for details.

---

## Recent Updates (2025-12-07)

### iOS App

**Status**: **IMPLEMENTED**

**Location**: `IOS-APP/Margot/`

**Overview**: Native iOS client for Margot built with SwiftUI for iOS 17+. Rebuilt in January 2026 with improved architecture.

#### Key Features

- **Glass UI Design**
 - `.ultraThinMaterial` frosted glass effect on all input elements
 - Floating circular buttons in header (sidebar, new chat)
 - Black background with white text
 - Margot green accent (#00D26A)

- **Chat Interface**
 - Real-time SSE streaming via `URLSessionDataDelegate`
 - User messages right-aligned, assistant left-aligned
 - Markdown rendering with MarkdownUI
 - Code syntax highlighting
 - Image and video attachment support
 - Vega-Lite chart rendering (IOS-FEAT-002)

- **Conversation Management**
 - Sliding sidebar overlay with search
 - Pinned conversations section
 - Grouped by date (Today, Yesterday, This Week, etc.)
 - Highlighted search results

- **Input Components**
 - Glass-effect text field (24pt rounded corners)
 - Attachment menu (Photo Library, Camera, Files)
 - Send/Stop button with conditional styling
 - Multi-line input (1-6 lines)

- **Status Indicator**
 - Fixed 24pt height container (no layout shift)
 - Opacity-based fade in/out animation
 - Shows tool status during processing

- **File Attachments** (iOS-009)
 - Photo library, camera, and file picker integration
 - Attachment preview bar with thumbnails
 - Multi-file upload with progress tracking
 - Image gallery view for assistant responses

- **Advanced Settings** (iOS-010)
 - Specialized agent toggles (Freya, Nano Banana, Veo, Browser Control)
 - Temperature slider (0-1) for response randomness
 - Max tokens slider (1024-16384) for response length
 - Debug info toggle and export logs functionality

#### Architecture

```
IOS-APP/Margot/
├── ContentView.swift # Root view container
├── MargotApp.swift # App entry point
├── Views/
│ ├── ChatView.swift # Main interface with floating buttons
│ ├── ChatInputBar.swift # Glass-effect input bar
│ ├── MessageBubble.swift # Message display with markdown
│ ├── ConversationSidebar.swift # Conversation list sidebar
│ ├── SidebarContainer.swift # Sidebar wrapper
│ ├── SettingsView.swift # Settings panel
│ ├── AdvancedSettingsView.swift # Advanced settings (iOS-010)
│ ├── AttachmentButton.swift # Attachment menu (iOS-009)
│ ├── AttachmentPreviewBar.swift # Attachment previews (iOS-009)
│ ├── ImageGalleryView.swift # Image gallery (iOS-009)
│ ├── FileAttachmentRow.swift # File display (iOS-009)
│ ├── VideoPlayerView.swift # Full-screen video player
│ ├── SlashCommandSheet.swift # Slash command menu (/)
│ ├── StatusBadge.swift # Status indicator
│ ├── TypingIndicator.swift # Typing animation
│ ├── ConnectionBadge.swift # Connection status
│ └── VegaLiteChartView.swift # Vega-Lite chart rendering (IOS-FEAT-002)
├── ViewModels/
│ ├── ChatViewModel.swift # @Observable chat state
│ ├── ConversationListViewModel.swift
│ ├── AppSettings.swift # Persisted settings (@AppStorage)
│ └── AppState.swift # App-wide state
├── Services/
│ ├── APIClient.swift # SSE streaming client
│ ├── SSEClient.swift # SSE connection handler
│ ├── SSEParser.swift # Event parsing
│ ├── ConnectionMonitor.swift # Network monitoring
│ └── AttachmentProcessor.swift # Shared attachment processing (iOS-019)
├── Models/
│ ├── Message.swift # Chat message model
│ ├── Conversation.swift # Conversation metadata
│ ├── ChatRequest.swift # API request model
│ ├── SSEEvent.swift # SSE event types
│ ├── StreamingState.swift # Streaming state
│ ├── Attachments.swift # Attachment models (iOS-009)
│ ├── FileUpload.swift # Upload response (iOS-009)
│ └── ToolCall.swift # Tool call model
└── Utilities/
 ├── Constants.swift # API URLs, defaults
 ├── Colors.swift # Brand colors
 ├── Haptics.swift # Haptic feedback
 └── VegaLiteDetector.swift # Vega-Lite spec detection (IOS-FEAT-002)
```

#### Swift Patterns

- `@Observable` macro (Swift 6)
- `@MainActor` for UI-bound classes
- Completion-handler `UNUserNotificationCenterDelegate` methods for push tap/reply handling (stability-tested on TestFlight)
- `@Bindable` for observable bindings
- `@AppStorage` for persisted settings

#### Building

```bash
# Build and install
xcodebuild -scheme Margot -sdk iphonesimulator \
 -destination 'platform=iOS Simulator,name=iPhone 17 Pro' clean build
xcrun simctl install "iPhone 17 Pro" \
 ~/Library/Developer/Xcode/DerivedData/Margot-*/Build/Products/Debug-iphonesimulator/Margot.app
xcrun simctl launch "iPhone 17 Pro" com.mountainmeadowsystems.margot
```

#### Files Location

- `IOS-APP/` - Complete iOS app codebase
- `claude_tickets/` - Development tickets and specs

---

## Recent Updates (2025-12-05)

### Markdown Tree Structure Rendering

**Status**: **IMPLEMENTED**

**Overview**: Tree structures in code blocks (├──, └──) are now rendered as styled React components with professional directory listing appearance.

#### Features

- **Tree Structure Detection** (`ChatMessage.tsx`)
 - Detects tree characters (├──, └──) in code blocks
 - Parses directory/file names and descriptions (after #)
 - Renders as React components (not HTML strings)

- **Styled Components**
 - `.tree-list` - Flex container with vertical layout
 - `.tree-item` - Row with name and description
 - `.tree-name` - Green monospace badge (matches inline code style)
 - `.tree-desc` - Muted gray description text

#### Example Rendering

**Input** (in code block):
```
├── data_pipeline/ # Real-time + historical data
├── feature_engineer/ # ML features (TA, sentiment)
└── backtester/ # Simulate years of trades
```

**Output**: Styled directory listing with green name badges and gray descriptions.

#### CSS Styles

```css
.tree-list {
 display: flex;
 flex-direction: column;
 gap: 6px;
 margin: 12px 0;
}

.tree-name {
 font-family: 'SF Mono', Monaco, Menlo, monospace;
 color: #22c55e;
 background: rgba(34, 197, 94, 0.1);
 padding: 2px 8px;
 border-radius: 4px;
 border: 1px solid rgba(34, 197, 94, 0.2);
}

.tree-desc {
 color: rgba(255, 255, 255, 0.6);
 font-size: 0.9em;
}
```

#### Files Modified

- `margot-ui/src/components/ChatMessage.tsx`
 - Added tree structure detection in code block handler
 - Renders tree items as React components directly

- `margot-ui/src/index.css`
 - Added `.tree-list`, `.tree-item`, `.tree-name`, `.tree-desc` styles

---

### Fullscreen Header Positioning

**Status**: **IMPLEMENTED**

**Overview**: Titlebar controls reposition to top-left corner when app is in fullscreen mode.

#### Implementation

- Fullscreen detection using Tauri's `getCurrentWindow().isFullscreen()`
- Body class toggle: `is-fullscreen`
- CSS repositions `.titlebar-controls` to `left: 12px; top: 12px`

#### Files Modified

- `margot-ui/src/App.tsx` - Added fullscreen detection effect
- `margot-ui/src/index.css` - Added `.is-fullscreen .titlebar-controls` rule

---

## Recent Updates (2025-11-23)

### UI Code Block Enhancements

**Status**: **IMPLEMENTED**

**Overview**: Improved code block rendering with syntax highlighting, copy functionality, and smart highlighting for file names and commands.

#### Features

- **Syntax Highlighting** (`ChatMessage.tsx`)
 - Full multi-color syntax highlighting using `react-syntax-highlighter` with `oneDark` theme
 - Automatically detects language from markdown code fence (```python, ```json, etc.)
 - Plain code blocks (no language) render in white

- **Copy Button** (`ChatMessage.tsx`, `index.css`)
 - Positioned in bottom-right corner of code blocks
 - Shows on hover only (clean UI)
 - SVG icon changes to checkmark when copied
 - 2-second feedback before resetting
 - Transparent background, no visual clutter

- **Smart Highlighting** (`ChatMessage.tsx`)
 - File names with extensions highlighted in orange (#f97316)
 - Supports 100+ file extensions (.json, .ts, .py, .yaml, .md, etc.)
 - `pip` commands highlighted in orange
 - Only applies to plain code blocks (syntax-highlighted blocks use theme colors)

#### Implementation Details

**CopyButton Component**:
```tsx
const CopyButton = ({ code }: { code: string }) => {
 const [copied, setCopied] = useState(false);
 // Uses navigator.clipboard.writeText()
 // SVG icons for copy/checkmark states
};
```

**highlightCodeElements Function**:
- Parses plain code text for file patterns and commands
- Returns array of strings and JSX elements with appropriate CSS classes
- Handles overlapping matches by keeping first occurrence

**CSS Classes**:
- `.code-block-wrapper` - Container with relative positioning
- `.code-copy-button` - Absolute positioned, opacity 0 by default
- `.code-block-wrapper:hover .code-copy-button` - Shows on hover
- `.code-filename` - Orange highlight for file names
- `.code-command` - Orange highlight for commands (pip)

#### Files Modified

- `margot-ui/src/components/ChatMessage.tsx`
 - Added `CopyButton` component
 - Added `highlightCodeElements` function
 - Updated code block rendering logic

- `margot-ui/src/index.css`
 - Added `.code-copy-button` styles
 - Added `.code-filename` and `.code-command` styles
 - Added `.code-block-content` and `.code-block-wrapper` styles

---

## Recent Updates (2025-11-22)

### File Upload & Attachment System (chat-files-001)

**Status**: **FULLY IMPLEMENTED**

**Overview**: Users can now upload files to conversations for analysis and context. Files are validated, stored temporarily, and their content is extracted and included in chat messages.

#### Backend Components

- **File Upload Router** (app/routers/uploads.py)
 - `POST /api/files/upload` - Single file upload
 - `POST /api/files/upload/batch` - Multiple file upload (up to 5)
 - `GET /api/files` - List files for user/conversation
 - `GET /api/files/{file_id}` - Get file details
 - `DELETE /api/files/{file_id}` - Delete file
 - `POST /api/files/cleanup` - Trigger cleanup of expired files

- **File Processor Service** (app/services/file_processor.py)
 - FileValidator: Size limits (10MB), allowed MIME types/extensions
 - FileProcessor: Saves files, extracts content from text/PDF/images/ZIP
 - Content extraction with 10K char limit, 500 char preview
 - In-memory metadata storage with 24-hour expiration

- **File Models** (app/models/file_attachment.py)
 - FileAttachment, FileUploadResponse, FileListResponse, FileValidationError
 - Pydantic models for type-safe API responses

- **Database Migration** (alembic/versions/005_add_uploaded_files_table.py)
 - Optional migration for persistent file storage
 - Currently using in-memory storage for simplicity

**Dependencies Added**:
- `aiofiles` - Async file I/O
- `PyPDF2` - PDF content extraction
- `Pillow` - Image processing
- `python-multipart` - Form data handling

#### Frontend Components

- **File Upload API** (src/services/fileUploadApi.ts)
 - File validation (size, type, extension checks)
 - Upload/delete/list functions
 - formatFileSize utility
 - Allowed types: .txt, .md, .json, .csv, .py, .js, .ts, .tsx, .jsx, .pdf, .png, .jpg, .jpeg, .gif, .webp, .zip

- **useFileUpload Hook** (src/hooks/useFileUpload.ts)
 - React hook managing attachment state
 - uploadFiles, removeAttachment, clearAttachments functions
 - getAttachmentsForMessage for including file content in messages

- **ChatInput Integration** (src/components/ChatInput.tsx)
 - Connects to existing "Add Files" menu option
 - Single file: Shows inline indicator with filename, size, remove button
 - Multiple files: Shows "X Files Added" button with dropdown menu
 - Dropdown menu matches Apple glass aesthetic (backdrop-filter blur)
 - Menu positioned at left:110px, bottom:68px

- **FileAttachmentCard** (src/components/FileAttachmentCard.tsx)
 - Inline span with truncated filename (max 16 chars)
 - File size display
 - Upload status indicator (uploading, error states)
 - Remove button

#### UI Behavior

- **Single File Attached**: Shows green inline indicator like "Reasoning" with:
 - Truncated filename (e.g., "document.txt")
 - File size (e.g., "2.5 KB")
 - "x" button to remove

- **Multiple Files Attached**: Shows "2 Files Added" button that opens dropdown menu with:
 - List of all attached files
 - Each with filename, size, remove button
 - Menu matches + button menu styling (Apple glass aesthetic)

**Files Modified**:
- Backend:
 - `margot-backend/app/main.py` - Registered uploads router
 - `margot-backend/app/routers/uploads.py` (NEW)
 - `margot-backend/app/services/file_processor.py` (NEW)
 - `margot-backend/app/models/file_attachment.py` (NEW)
 - `margot-backend/alembic/versions/005_add_uploaded_files_table.py` (NEW)

- Frontend:
 - `margot-ui/src/types.ts` - Added FileAttachment, FileUploadResponse types
 - `margot-ui/src/services/fileUploadApi.ts` (NEW)
 - `margot-ui/src/hooks/useFileUpload.ts` (NEW)
 - `margot-ui/src/components/FileAttachmentCard.tsx` (NEW)
 - `margot-ui/src/components/ChatInput.tsx` - Added file attachment UI
 - `margot-ui/src/App.tsx` - Integrated useFileUpload hook
 - `margot-ui/src/index.css` - Added file indicator and menu styles

### Analytics Report Formatting Fix

**Status**: **IMPLEMENTED**

**Problem**: GA4 analytics reports were being rendered in monospace code blocks instead of properly formatted markdown, making reports harder to read.

**Solution**: Added "Response Formatting Guidelines" section to coordinator prompt with explicit instructions on when to use code blocks vs markdown formatting.

**Changes** (prompts/coordinator.txt):
- Added rules for when to use code blocks (only for actual code, commands, JSON, errors)
- Added rules for when to use markdown (analytics reports, summaries, search results)
- Added analytics report formatting guidelines (headers, bullet points, bold metrics)
- Added good/bad format examples to guide the LLM

**Result**:
- GA4/GSC/GMC reports now render with proper markdown formatting
- Headers, bullet points, and bold metrics for better readability
- Code blocks reserved for actual source code only

---

## Recent Updates (2025-11-20)

### Parallel Tool Calling Implementation

**Status**: **FULLY OPERATIONAL**

**Overview**: Margot now executes multiple independent tools concurrently, reducing response time by 60-70% for multi-tool queries.

**How It Works**:
- Grok 4.1 Fast automatically calls multiple tools in parallel when appropriate
- Backend uses `asyncio.gather()` for concurrent execution
- Safety checks prevent GitHub tool conflicts (stdio connection limitation)
- Enhanced system prompt guides LLM to identify parallel opportunities

**Parallel Execution Triggers**:
- Queries with "AND", "also", "compare", "both" operators
- Multiple independent data sources (Web + Gmail, GA4 + Drive, etc.)
- No file dependencies or conflicting operations

**Performance**:
- Fully parallel queries: 60-70% faster (e.g., Web + Gmail: 1.6s vs 3.2s)
- Hybrid queries (GitHub): 30-50% faster (web runs parallel, GitHub sequential)
- Sequential fallback: Safe and reliable for dependent operations

**Safety Rules**:
- Multiple GitHub tools execute sequentially (stdio connection shared)
- Write-then-read dependencies force sequential execution
- All other tool combinations safe for parallel execution

**Validation**:
- Test query: "What NFL games are on Thanksgiving and check Gmail"
- Result: 2 tools in 1.57s (parallel), would be ~3-4s sequential
- Zero errors, clean execution, production-ready

**Files Modified**:
- `prompts/coordinator.txt`: Enhanced parallel guidance
- `app/routers/chat.py`: Added asyncio import, GitHub concurrency check
- `app/services/llm_service.py`: Removed unsupported `parallel_tool_calls` parameter

**Bug Fix Applied**:
- OpenRouter does NOT support `parallel_tool_calls` parameter
- Removed from `stream_completion_with_tools()` (lines 98, 131)
- Removed from `get_completion()` (lines 165, 193)
- Model still calls tools in parallel automatically - parameter not needed

---

## Recent Updates (2025-11-18)

### Configuration Changes

- **Increased Max Tool Iterations** (chat.py:63)
 - Current code default: 30 iterations
 - Updated 2025-11-19: Changed from 10 to 15 iterations
 - Previous: Changed from 7 to 10 iterations (2025-11-18)
 - Allows very complex multi-step workflows
 - Especially useful for research tasks requiring multiple web searches
 - Supports workflows with up to 29 tool calls before final text response

- **Web Search Limits Updated** (prompts/coordinator.txt:520-527)
 - Simple queries: 1-2 searches maximum
 - Complex research topics: Up to 6 searches allowed
 - Each search returns 10 comprehensive results
 - Enables thorough analysis for complex questions

### Bug Fixes and Improvements

- **New Chat Button Fixed** (App.tsx:149-164)
 - Removed confirmation dialog that was being cancelled/hidden
 - Button now immediately clears conversation and shows empty state
 - Auto-focuses input field for quick typing
 - Scrolls to top smoothly
 - No data loss - all conversations saved in sidebar history
 - Works for both header button and sidebar button

- **SQL Syntax Error Fixed** - Semantic Memory Storage
 - Fixed PostgreSQL parameter binding issue with vector operations
 - Changed `:embedding::vector` to `CAST(:embedding AS vector)` syntax
 - Resolves asyncpg compatibility issues with named parameters
 - Files updated:
 - app/services/memory/semantic.py:140-150
 - app/services/memory/db_helpers.py:86-91
 - Background memory extraction now works without SQL errors

- **GA4 Large Response Buffer Overflow Fixed** (2025-11-20)
 - **Problem**: GA4 queries with large date ranges (380+ daily rows) exceeded 64KB buffer limit
 - **Error**: "Separator is not found, and chunk exceed the limit"
 - **Impact**: Queries like "Oct 25, 2024 to Nov 19, 2025" failed despite returning valid data
 - **Solution**:
 - Increased MCP client buffer from 64KB to 1MB (google_cloud_client.py:110)
 - Increased timeout from 5s to 30s for large data transfers (google_cloud_client.py:206)
 - Improved error logging to show response size instead of full JSON
 - **Result**: Now handles multi-month GA4 queries returning $1M+ revenue data across 380+ daily rows
 - **Files Updated**:
 - app/mcp/google_cloud_client.py (buffer limit, timeout, logging)
 - prompts/coordinator.txt (DATE FORMAT RULES for GA4)

### UI/UX Improvements

#### Sidebar Enhancements
- **Removed "+ New Chat" Button from Sidebar** (Sidebar.tsx)
 - Functionality preserved via header button and Cmd+N keyboard shortcut
 - Cleaner sidebar UI without redundant controls

- **Fixed Toggle Button Overlap** (index.css)
 - Added 72px top padding to sidebar content
 - Search bar now appears properly below toggle button

- **Removed Search Placeholder Text** (SearchBar.tsx)
 - Changed from "Search conversations..." to empty string
 - Cleaner, more minimal UI

- **Hidden Scrollbars in Conversation History** (index.css)
 - Hides scrollbars while maintaining scroll functionality
 - Cleaner visual appearance

- **Fixed Search Bar and Filters** (Sidebar.tsx, App.tsx, index.css)
 - Search bar and "Pinned only" filter now fixed at top
 - Only conversation list scrolls
 - Added `fixedHeader` prop to Sidebar component
 - New `.sidebar-fixed-header` CSS class

- **Added Company Branding** (Sidebar.tsx, index.css)
 - Added "Mountain Meadow Systems" text in top-left
 - Fixed position, professional branding
 - New `.sidebar-company-name` CSS class

#### Header Improvements
- **Removed TTS Controls** (App.tsx)
 - Removed "Voice Off" button from header
 - Cleaner header layout

- **Removed Settings Button** (App.tsx)
 - Removed non-functional settings gear button
 - Simplified header actions

- **Moved Toggle Button to Header** (Sidebar.tsx, App.tsx, index.css)
 - Moved hamburger menu from sidebar to main header
 - Positioned left of "Margot" title
 - New `.chat-header-left` container
 - New `.sidebar-toggle-button-header` CSS class

- **Header Spacing Consistency** (index.css)
 - Standardized left/right padding using `var(--space-lg)`
 - Improved visual balance

#### Input Area Enhancements
- **Conditional Button Borders** (index.css)
 - Send and Microphone buttons show white borders only on hover
 - Transparent borders in default state
 - Better visual feedback

- **Improved Text Centering** (index.css)
 - Better vertical alignment of text in input field
 - Updated wrapper and textarea styling

#### Branding
- **Updated Window Title** (tauri.conf.json)
 - Changed from "Margot" to "Mountain Meadow Systems"
 - Appears in macOS title bar

**Files Modified**:
- `margot-ui/src/components/Sidebar.tsx` - Fixed header prop, removed buttons
- `margot-ui/src/components/SearchBar.tsx` - Removed placeholder
- `margot-ui/src/App.tsx` - Header restructure, removed TTS/settings
- `margot-ui/src/index.css` - Multiple CSS improvements
- `margot-ui/src-tauri/tauri.conf.json` - Window title update

- Cross-user workflows (pending)

---

## Historical Notes (Archived)

Older one-off migration narratives (intermediate model-switch logs, temporary rollback plans, and superseded performance snapshots) were trimmed to keep this document aligned with the current architecture.

For full historical detail, use git history for this file and corresponding ticket/runbook artifacts.
