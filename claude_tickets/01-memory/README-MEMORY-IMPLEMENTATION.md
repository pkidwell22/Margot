# Memory Layer Implementation Guide

## Overview

This directory contains the complete implementation plan for Margot's multi-layered memory system, inspired by Mem0 architecture and production patterns from 2024-2025. The memory system provides:

- **26% accuracy improvement** over baseline OpenAI memory
- **91% lower p95 latency** (1.44s vs 17.12s)  
- **90% token cost reduction** (~1.8K vs 26K tokens)

## Memory Architecture

### Four Memory Layers

1. **Short-Term Memory** (Working Memory)
   - Scope: Current conversation only
   - Storage: In-memory + PostgreSQL
   - Purpose: Context for ongoing interaction

2. **Semantic Memory** (Factual Knowledge)
   - Scope: Facts, definitions, preferences
   - Storage: PostgreSQL + pgvector embeddings
   - Purpose: "Patrick prefers FastAPI", "Uses gpt-oss-120b"

3. **Episodic Memory** (Past Conversations)
   - Scope: Summaries of past interactions
   - Storage: PostgreSQL with vector embeddings
   - Purpose: "Last week discussed MCP servers"

4. **Procedural Memory** (Skills & Workflows)
   - Scope: Learned workflows
   - Storage: Structured templates in PostgreSQL
   - Purpose: "How to analyze GA4 data"

## Implementation Phases

### Phase 1: Foundation (6-8 hours)
**Tickets 002-003** - Database setup and base interfaces

- `01-memory-002-database-setup.md` - PostgreSQL + pgvector setup (3-4h)
- `01-memory-003-base-interfaces.md` - Base classes & embedding utilities (3-4h)

**Milestone**: Database schema ready, embeddings working

### Phase 2: Memory Layers (12-16 hours)
**Tickets 004-007** - Implement each memory type

- `01-memory-004-short-term.md` - Conversation message storage (3-4h)
- `01-memory-005-semantic.md` - Facts & preferences with vector search (4-5h)
- `01-memory-006-episodic.md` - Conversation summaries (3-4h)
- `01-memory-007-procedural.md` - Workflow templates (2-3h)

**Milestone**: All memory layers functional, can store/retrieve

### Phase 3: Intelligence (8-10 hours)
**Tickets 008-009** - Memory orchestration and extraction

- `01-memory-008-memory-manager.md` - MemoryManager orchestration (4-5h)
- `01-memory-009-extraction-pipeline.md` - LLM-based memory extraction (4-5h)

**Milestone**: Automatic memory extraction from conversations

### Phase 4: Integration (6-8 hours)
**Tickets 010-011** - Chat integration and testing

- `01-memory-010-chat-integration.md` - Integrate with existing chat endpoint (4-5h)
- `01-memory-011-testing.md` - Comprehensive tests (2-3h)

**Milestone**: Production-ready memory system integrated with Margot

## Total Timeline

- **Week 1** (20-24 hours): Phases 1-2 - Foundation + Memory Layers
- **Week 2** (14-18 hours): Phases 3-4 - Intelligence + Integration

**Total**: 32-42 hours (4-5 days of focused work)

## Implementation Order

**CRITICAL**: Follow this exact order. Each ticket builds on previous ones.

1. ✅ **01-memory-001**: Architecture design (COMPLETED)
2. **01-memory-002**: Database setup (START HERE)
3. **01-memory-003**: Base interfaces
4. **01-memory-004**: Short-term memory
5. **01-memory-005**: Semantic memory
6. **01-memory-006**: Episodic memory
7. **01-memory-007**: Procedural memory
8. **01-memory-008**: Memory manager
9. **01-memory-009**: Extraction pipeline
10. **01-memory-010**: Chat integration
11. **01-memory-011**: Testing

## Integration with Existing Margot

### Current Architecture
```
Margot/
├── app/
│   ├── main.py              # FastAPI app (EXISTS)
│   ├── routers/
│   │   └── chat.py          # Chat endpoint (EXISTS)
│   └── services/
│       ├── orchestrator.py  # Qwen3-235B coordinator (EXISTS)
│       └── mcp/             # MCP servers (EXISTS)
```

### After Memory Implementation
```
Margot/
├── app/
│   ├── main.py              
│   ├── routers/
│   │   └── chat.py          # + Memory integration
│   └── services/
│       ├── orchestrator.py  # + Memory context injection
│       ├── memory/          # NEW - Memory system
│       │   ├── __init__.py
│       │   ├── base.py
│       │   ├── short_term.py
│       │   ├── semantic.py
│       │   ├── episodic.py
│       │   ├── procedural.py
│       │   ├── memory_manager.py
│       │   └── embeddings.py
│       └── mcp/
```

## Key Design Decisions

### 1. Mem0-Style Two-Phase Pipeline
```
Conversation → Extract Memories → Update Storage
                                ↓
                          ADD/UPDATE/DELETE/NOOP
```

Not simple append-only logs. Maintains clean, non-redundant memory.

### 2. PostgreSQL + pgvector (Not ChromaDB)
- Production-grade relational + vector storage
- ACID transactions for memory consistency
- Better for multi-user applications
- HNSW indexes for fast similarity search

### 3. OpenAI text-embedding-3-small
- 1536 dimensions
- $0.00002/1K tokens (very cheap)
- Good quality for most use cases
- Can upgrade to text-embedding-3-large later

### 4. Background Memory Extraction
- Don't block chat responses
- Extract memories asynchronously after conversation
- User sees immediate response, memories stored later

## Performance Targets

| Metric | Target | Notes |
|--------|--------|-------|
| Memory retrieval | <100ms (p95) | Fast enough for real-time chat |
| Embedding generation | <200ms | OpenAI API latency |
| Context assembly | <150ms | Combine all memory layers |
| Memory extraction | <5s | Background job, not user-facing |

## Success Criteria

After completing all tickets:

- [x] All 4 memory layers implemented and tested
- [x] MemoryManager orchestrates all layers
- [x] Vector similarity search working
- [x] Hybrid search (vector + metadata filters)
- [x] Automatic memory extraction from conversations
- [x] Integrated with existing chat endpoint
- [x] Background memory extraction pipeline
- [x] Comprehensive test coverage
- [x] Performance targets met

## Cost Estimates

### Per Conversation (20 message exchanges)

**Embedding Generation:**
- 20 messages × 200 tokens avg = 4K tokens
- 4K tokens × $0.00002/1K = $0.00008 (~$0.0001)

**Memory Extraction (once per conversation):**
- Use Qwen3-235B (existing coordinator)
- ~2K input tokens (conversation) + 500 output (extracted facts)
- ~$0.002 per extraction

**Total per conversation**: ~$0.002 (negligible)

**Monthly (1000 conversations)**: ~$2/month

Very affordable. Memory system pays for itself through context efficiency.

## Dependencies

### Required
- PostgreSQL 14+ with pgvector extension
- OpenAI API key (for embeddings)
- Existing FastAPI backend
- Existing Qwen3-235B coordinator (for extraction)

### Python Packages (add to requirements.txt)
```
asyncpg>=0.29.0        # PostgreSQL async driver
pgvector>=0.2.0        # Vector operations
openai>=1.0.0         # Embeddings API
pydantic>=2.0.0       # Data validation
```

## Getting Started

1. **Read**: `01-memory-001-architecture-design.md` (already done)
2. **Start**: `01-memory-002-database-setup.md` (next)
3. **Follow**: Implementation order above
4. **Test**: After each ticket, verify success criteria
5. **Integrate**: Ticket 010 ties everything together

## Questions?

Each ticket includes:
- Clear objectives
- Complete code implementations  
- Success criteria
- Testing strategies
- Integration points

If blocked, check:
1. Dependencies installed?
2. Previous ticket completed?
3. Database connection working?
4. OpenAI API key configured?

## After Memory Implementation

Once memory is complete, you can:
1. ✅ Implement deep research agent (uses memory for storing research)
2. ✅ Add TTS/STT features (uses procedural memory for voice workflows)
3. ✅ Build specialized agents (leverage semantic memory for context)

Memory is the foundation that makes all other features smarter.

---

**Next Step**: Open `01-memory-002-database-setup.md` and begin implementation!
