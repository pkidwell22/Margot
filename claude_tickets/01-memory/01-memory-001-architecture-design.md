# 01-memory-001: Multi-Layered Memory Architecture Design

**Status**: 🟡 READY  
**Phase**: 01 - Memory  
**Priority**: P1 - Core feature  
**Estimated Effort**: 8-12 hours (design + schema)

## Description

Design and implement the foundational multi-layered memory architecture that distinguishes between short-term (working memory in conversation), semantic (factual knowledge), episodic (past interactions across sessions), and procedural (learned skills and workflows) memory. This is inspired by Mem0 architecture and production patterns from 2024-2025.

## Memory Layer Breakdown

### 1. Short-Term Memory (Working Memory)
- **Scope**: Current conversation only
- **Storage**: In-memory + PostgreSQL session table
- **Retention**: Until conversation ends
- **Purpose**: Context for current interaction
- **Size**: Last N messages (configurable, typically 10-20)

### 2. Semantic Memory (Factual Knowledge)
- **Scope**: Facts, definitions, user preferences
- **Storage**: PostgreSQL + pgvector for embeddings
- **Retention**: Permanent (unless user deletes)
- **Purpose**: "Patrick prefers FastAPI", "Margot uses gpt-oss-120b as coordinator"
- **Retrieval**: Vector similarity search on user query

### 3. Episodic Memory (Past Conversations)
- **Scope**: Summaries of past interactions
- **Storage**: PostgreSQL with vector embeddings
- **Retention**: Permanent with periodic summarization
- **Purpose**: "Last week we discussed MCP servers", "Previously built X"
- **Retrieval**: Temporal + semantic search

### 4. Procedural Memory (Skills & Workflows)
- **Scope**: Learned workflows and procedures
- **Storage**: Structured templates in PostgreSQL
- **Retention**: Permanent, version-controlled
- **Purpose**: "How to analyze Google Analytics data", "Playlist creation workflow"
- **Retrieval**: Tag-based + semantic search

## Database Schema Design

```sql
-- Short-term: Conversation messages
CREATE TABLE conversations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id VARCHAR(255) NOT NULL,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW(),
    title VARCHAR(500),
    metadata JSONB DEFAULT '{}'::jsonb
);

CREATE TABLE messages (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id UUID REFERENCES conversations(id) ON DELETE CASCADE,
    role VARCHAR(50) NOT NULL, -- 'user', 'assistant', 'system', 'tool'
    content TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT NOW(),
    metadata JSONB DEFAULT '{}'::jsonb,
    -- For tool calls
    tool_calls JSONB,
    tool_results JSONB
);

CREATE INDEX idx_messages_conversation ON messages(conversation_id, created_at);

-- Semantic: Facts and preferences
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE semantic_memories (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id VARCHAR(255) NOT NULL,
    content TEXT NOT NULL,
    embedding VECTOR(1536), -- OpenAI text-embedding-3-small
    category VARCHAR(100), -- 'preference', 'fact', 'context', 'entity'
    confidence FLOAT DEFAULT 1.0,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW(),
    source_conversation_id UUID REFERENCES conversations(id),
    metadata JSONB DEFAULT '{}'::jsonb
);

CREATE INDEX idx_semantic_user ON semantic_memories(user_id);
CREATE INDEX idx_semantic_embedding ON semantic_memories 
    USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64);

-- Episodic: Past conversation summaries
CREATE TABLE episodic_memories (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id VARCHAR(255) NOT NULL,
    conversation_id UUID REFERENCES conversations(id) ON DELETE CASCADE,
    summary TEXT NOT NULL,
    embedding VECTOR(1536),
    key_topics TEXT[], -- Array of main topics
    importance_score FLOAT DEFAULT 0.5,
    created_at TIMESTAMP DEFAULT NOW(),
    metadata JSONB DEFAULT '{}'::jsonb
);

CREATE INDEX idx_episodic_user ON episodic_memories(user_id, created_at DESC);
CREATE INDEX idx_episodic_embedding ON episodic_memories 
    USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64);

-- Procedural: Skills and workflows
CREATE TABLE procedural_memories (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id VARCHAR(255),
    name VARCHAR(255) NOT NULL,
    description TEXT,
    workflow_template JSONB NOT NULL, -- Structured workflow steps
    embedding VECTOR(1536),
    tags TEXT[],
    usage_count INT DEFAULT 0,
    success_rate FLOAT DEFAULT 1.0,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW(),
    version INT DEFAULT 1,
    metadata JSONB DEFAULT '{}'::jsonb
);

CREATE INDEX idx_procedural_tags ON procedural_memories USING gin(tags);
CREATE INDEX idx_procedural_user ON procedural_memories(user_id);
CREATE INDEX idx_procedural_embedding ON procedural_memories 
    USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64);

-- Memory operations log (for debugging and analytics)
CREATE TABLE memory_operations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    operation_type VARCHAR(50), -- 'add', 'update', 'delete', 'retrieve'
    memory_type VARCHAR(50), -- 'semantic', 'episodic', 'procedural'
    memory_id UUID,
    user_id VARCHAR(255),
    conversation_id UUID,
    created_at TIMESTAMP DEFAULT NOW(),
    metadata JSONB DEFAULT '{}'::jsonb
);

CREATE INDEX idx_memory_ops_user ON memory_operations(user_id, created_at DESC);
```

## Implementation Structure

```python
# app/services/memory/
├── __init__.py
├── base.py              # Base memory interface
├── short_term.py        # Working memory in conversation
├── semantic.py          # Facts and preferences
├── episodic.py          # Past conversation summaries
├── procedural.py        # Skills and workflows
├── memory_manager.py    # Orchestrates all memory types
└── embeddings.py        # Embedding generation utilities
```

## Memory Manager Interface

```python
# app/services/memory/memory_manager.py
from typing import List, Dict, Any, Optional
from .short_term import ShortTermMemory
from .semantic import SemanticMemory
from .episodic import EpisodicMemory
from .procedural import ProceduralMemory

class MemoryManager:
    """
    Orchestrates all memory layers for Margot
    
    Inspired by Mem0 architecture with 26% accuracy improvement
    over baseline OpenAI memory.
    """
    
    def __init__(self, user_id: str, db_pool):
        self.user_id = user_id
        self.db_pool = db_pool
        
        # Initialize memory layers
        self.short_term = ShortTermMemory(db_pool)
        self.semantic = SemanticMemory(user_id, db_pool)
        self.episodic = EpisodicMemory(user_id, db_pool)
        self.procedural = ProceduralMemory(user_id, db_pool)
    
    async def add_message(
        self,
        conversation_id: str,
        role: str,
        content: str,
        metadata: Dict = None
    ) -> str:
        """Add message to short-term memory"""
        return await self.short_term.add_message(
            conversation_id, role, content, metadata
        )
    
    async def get_context(
        self,
        conversation_id: str,
        query: str,
        max_messages: int = 20
    ) -> Dict[str, Any]:
        """
        Get comprehensive context for LLM
        
        Returns:
            Dict with:
            - short_term: Recent messages
            - semantic: Relevant facts/preferences
            - episodic: Related past conversations
            - procedural: Applicable workflows
        """
        # Get short-term context
        recent_messages = await self.short_term.get_recent_messages(
            conversation_id, max_messages
        )
        
        # Get relevant semantic memories
        semantic_results = await self.semantic.retrieve(
            query=query,
            top_k=5
        )
        
        # Get relevant episodic memories
        episodic_results = await self.episodic.retrieve(
            query=query,
            top_k=3
        )
        
        # Get applicable workflows
        procedural_results = await self.procedural.retrieve(
            query=query,
            top_k=2
        )
        
        return {
            "short_term": recent_messages,
            "semantic": semantic_results,
            "episodic": episodic_results,
            "procedural": procedural_results,
        }
    
    async def extract_and_store_memories(
        self,
        conversation_id: str,
        messages: List[Dict[str, Any]]
    ):
        """
        Extract memories from conversation and store in appropriate layers
        
        This is the Mem0-style extraction pipeline:
        1. Analyze conversation for facts, preferences, entities
        2. Update semantic memory (add/update/delete/noop)
        3. Create episodic summary
        4. Identify workflow patterns for procedural memory
        """
        # Use LLM to extract facts and preferences
        extraction_result = await self._extract_memories(messages)
        
        # Update semantic memory
        for memory in extraction_result.get("semantic", []):
            await self.semantic.upsert(
                content=memory["content"],
                category=memory["category"],
                metadata=memory.get("metadata", {})
            )
        
        # Create episodic summary
        if len(messages) >= 5:  # Only summarize substantial conversations
            summary = await self._generate_summary(messages)
            await self.episodic.create_summary(
                conversation_id=conversation_id,
                summary=summary["text"],
                key_topics=summary["topics"],
                importance_score=summary["importance"]
            )
    
    async def _extract_memories(
        self,
        messages: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Use LLM to extract structured memories from conversation"""
        # Implementation in next ticket
        pass
    
    async def _generate_summary(
        self,
        messages: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Generate episodic summary of conversation"""
        # Implementation in next ticket
        pass
```

## Retrieval Strategy

### Hybrid Search Pattern
```python
# Combine vector similarity with metadata filtering

async def hybrid_retrieve(
    query: str,
    user_id: str,
    top_k: int = 5,
    filters: Dict = None
) -> List[Dict]:
    """
    Hybrid retrieval combining:
    1. Vector similarity (semantic search)
    2. Metadata filtering (category, date range, etc.)
    3. Ranking fusion
    """
    # Generate query embedding
    query_embedding = await generate_embedding(query)
    
    # Vector search with filters
    results = await db.execute("""
        SELECT 
            id,
            content,
            category,
            1 - (embedding <=> $1::vector) AS similarity,
            created_at,
            metadata
        FROM semantic_memories
        WHERE user_id = $2
            AND ($3::jsonb IS NULL OR metadata @> $3)
        ORDER BY embedding <=> $1::vector
        LIMIT $4
    """, [query_embedding, user_id, filters, top_k])
    
    return results
```

## Performance Targets

- Memory retrieval: \u003c100ms (p95)
- Embedding generation: \u003c200ms
- Context assembly: \u003c150ms
- Memory extraction: Background job, \u003c5s

## Success Criteria

- [ ] Database schema created with indexes
- [ ] All four memory layers implemented
- [ ] MemoryManager orchestrates retrieval
- [ ] Embedding generation working
- [ ] Vector similarity search functional
- [ ] Hybrid retrieval tested
- [ ] Memory extraction pipeline designed (implementation in next ticket)
- [ ] Unit tests for each memory type
- [ ] Integration tests for MemoryManager

## Dependencies

- 00-backend-001: FastAPI Backend ✅
- PostgreSQL with pgvector extension
- OpenAI API for embeddings

## Blocks

- 01-memory-002: Semantic Memory Extraction (LLM-based)
- 01-memory-003: Episodic Summarization
- 01-memory-004: Procedural Workflow Learning

## References

- Architectural guide: "Memory and RAG architectures"
- Mem0 paper: https://arxiv.org/abs/2410.17764
- pgvector docs: https://github.com/pgvector/pgvector

## Notes

**Critical Design Decision**: Use Mem0's two-phase pipeline (extract → update) rather than simple append-only logs. This maintains clean, non-redundant memory that improves over time.

**Embedding Model**: Start with OpenAI text-embedding-3-small (1536 dimensions) for cost-effectiveness. Can upgrade to text-embedding-3-large for improved accuracy later.

**HNSW Index Tuning**: Start with m=16, ef_construction=64. Monitor query performance and adjust if needed.
