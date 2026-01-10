# Ticket 001: RAG System Foundation for Coding Subagent

**Status**: 🟡 Not Started  
**Priority**: P0 - Critical (Foundational)  
**Effort**: 2-3 days  
**Dependencies**: None  
**Updated**: 2025-11-23

---

## Objective

Build a vector-based RAG (Retrieval-Augmented Generation) system for storing and retrieving coding best practices, patterns, and domain knowledge that the Coding Subagent will use to inform its code generation.

---

## Business Value

- **Quality Assurance**: Subagent follows established patterns and best practices automatically
- **Consistency**: All generated code adheres to Margot's architectural standards
- **Learning System**: Continuously improves by storing successful patterns
- **Customization**: User-specific practices + global knowledge base
- **Context-Aware**: Retrieves relevant patterns based on task semantics

---

## Technical Specifications

### Database Schema

```sql
-- New table for coding best practices
CREATE TABLE coding_practices (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id VARCHAR(255),  -- NULL for global practices
    category VARCHAR(50) NOT NULL,
    title VARCHAR(200) NOT NULL,
    content TEXT NOT NULL,
    embedding vector(1536) NOT NULL,
    language VARCHAR(50),  -- python, typescript, sql, etc.
    framework VARCHAR(50),  -- fastapi, react, etc.
    confidence FLOAT DEFAULT 1.0,  -- 0.0-1.0 quality score
    usage_count INTEGER DEFAULT 0,
    success_rate FLOAT DEFAULT 1.0,
    metadata JSONB,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

-- HNSW index for fast vector similarity search
CREATE INDEX idx_coding_practices_embedding 
ON coding_practices USING hnsw (embedding vector_cosine_ops)
WITH (m = 16, ef_construction = 64);

-- Composite indexes for filtering
CREATE INDEX idx_coding_practices_category 
ON coding_practices(category, user_id);

CREATE INDEX idx_coding_practices_language 
ON coding_practices(language, framework);

CREATE INDEX idx_coding_practices_user 
ON coding_practices(user_id, confidence DESC);

-- Full-text search on title + content
CREATE INDEX idx_coding_practices_search 
ON coding_practices USING GIN (to_tsvector('english', title || ' ' || content));
```

### Practice Categories

```python
class PracticeCategory(str, Enum):
    # Architecture & Design
    SOFTWARE_ENGINEERING = "software_engineering"
    ARCHITECTURE = "architecture"
    DESIGN_PATTERNS = "design_patterns"
    
    # Frontend
    FRONTEND_DESIGN = "frontend_design"
    REACT_PATTERNS = "react_patterns"
    TAILWIND_DESIGN = "tailwind_design"
    ACCESSIBILITY = "accessibility"
    
    # Backend
    BACKEND_PATTERNS = "backend_patterns"
    FASTAPI_PATTERNS = "fastapi_patterns"
    ASYNC_PATTERNS = "async_patterns"
    DATABASE_PATTERNS = "database_patterns"
    
    # Quality
    TESTING = "testing"
    SECURITY = "security"
    PERFORMANCE = "performance"
    ERROR_HANDLING = "error_handling"
    
    # Tools
    GIT_WORKFLOW = "git_workflow"
    CI_CD = "ci_cd"
```

---

## Implementation Steps

### Phase 1: Database Setup

**1.1 Create Alembic Migration**

```bash
cd margot-backend
alembic revision -m "add_coding_practices_table"
```

**File**: `alembic/versions/006_add_coding_practices_table.py`

```python
"""add coding_practices table

Revision ID: 006
Revises: 005
Create Date: 2025-11-23
"""
from alembic import op
import sqlalchemy as sa
from pgvector.sqlalchemy import Vector

def upgrade():
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    
    op.create_table(
        'coding_practices',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('user_id', sa.String(255), nullable=True),
        sa.Column('category', sa.String(50), nullable=False),
        sa.Column('title', sa.String(200), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('embedding', Vector(1536), nullable=False),
        sa.Column('language', sa.String(50), nullable=True),
        sa.Column('framework', sa.String(50), nullable=True),
        sa.Column('confidence', sa.Float(), server_default='1.0'),
        sa.Column('usage_count', sa.Integer(), server_default='0'),
        sa.Column('success_rate', sa.Float(), server_default='1.0'),
        sa.Column('metadata', sa.JSON(), nullable=True),
        sa.Column('created_at', sa.TIMESTAMP(), server_default=sa.text('NOW()')),
        sa.Column('updated_at', sa.TIMESTAMP(), server_default=sa.text('NOW()')),
        sa.PrimaryKeyConstraint('id')
    )
    
    # Vector similarity index
    op.execute("""
        CREATE INDEX idx_coding_practices_embedding 
        ON coding_practices USING hnsw (embedding vector_cosine_ops)
        WITH (m = 16, ef_construction = 64)
    """)
    
    # Composite indexes
    op.create_index(
        'idx_coding_practices_category',
        'coding_practices',
        ['category', 'user_id']
    )
    
    op.create_index(
        'idx_coding_practices_language',
        'coding_practices',
        ['language', 'framework']
    )
    
    op.create_index(
        'idx_coding_practices_user',
        'coding_practices',
        ['user_id', sa.text('confidence DESC')]
    )
    
    # Full-text search
    op.execute("""
        CREATE INDEX idx_coding_practices_search 
        ON coding_practices USING GIN (
            to_tsvector('english', title || ' ' || content)
        )
    """)

def downgrade():
    op.drop_table('coding_practices')
```

**1.2 Run Migration**

```bash
alembic upgrade head
```

### Phase 2: Pydantic Models

**File**: `app/models/coding_practice.py`

```python
from pydantic import BaseModel, Field, validator
from typing import Optional, Dict, Any
from uuid import UUID
from datetime import datetime
from enum import Enum

class PracticeCategory(str, Enum):
    SOFTWARE_ENGINEERING = "software_engineering"
    ARCHITECTURE = "architecture"
    DESIGN_PATTERNS = "design_patterns"
    FRONTEND_DESIGN = "frontend_design"
    REACT_PATTERNS = "react_patterns"
    TAILWIND_DESIGN = "tailwind_design"
    ACCESSIBILITY = "accessibility"
    BACKEND_PATTERNS = "backend_patterns"
    FASTAPI_PATTERNS = "fastapi_patterns"
    ASYNC_PATTERNS = "async_patterns"
    DATABASE_PATTERNS = "database_patterns"
    TESTING = "testing"
    SECURITY = "security"
    PERFORMANCE = "performance"
    ERROR_HANDLING = "error_handling"
    GIT_WORKFLOW = "git_workflow"
    CI_CD = "ci_cd"

class CodingPracticeCreate(BaseModel):
    """Request model for creating a coding practice"""
    user_id: Optional[str] = None  # None = global practice
    category: PracticeCategory
    title: str = Field(..., min_length=1, max_length=200)
    content: str = Field(..., min_length=10)
    language: Optional[str] = Field(None, max_length=50)
    framework: Optional[str] = Field(None, max_length=50)
    confidence: float = Field(1.0, ge=0.0, le=1.0)
    metadata: Optional[Dict[str, Any]] = None
    
    @validator('language', 'framework')
    def lowercase_tech(cls, v):
        return v.lower() if v else v

class CodingPracticeResponse(BaseModel):
    """Response model for a coding practice"""
    id: UUID
    user_id: Optional[str]
    category: PracticeCategory
    title: str
    content: str
    language: Optional[str]
    framework: Optional[str]
    confidence: float
    usage_count: int
    success_rate: float
    metadata: Optional[Dict[str, Any]]
    similarity: Optional[float] = None  # For search results
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True

class CodingPracticeUpdate(BaseModel):
    """Request model for updating a coding practice"""
    title: Optional[str] = Field(None, min_length=1, max_length=200)
    content: Optional[str] = Field(None, min_length=10)
    confidence: Optional[float] = Field(None, ge=0.0, le=1.0)
    metadata: Optional[Dict[str, Any]] = None

class PracticeSearchRequest(BaseModel):
    """Request model for searching practices"""
    query: str = Field(..., min_length=1)
    category: Optional[PracticeCategory] = None
    language: Optional[str] = None
    framework: Optional[str] = None
    user_id: Optional[str] = None
    include_global: bool = True
    min_confidence: float = Field(0.5, ge=0.0, le=1.0)
    top_k: int = Field(5, ge=1, le=20)

class PracticeSearchResponse(BaseModel):
    """Response model for practice search"""
    practices: list[CodingPracticeResponse]
    total_count: int
    query: str
```

### Phase 3: RAG Service Implementation

**File**: `app/services/coding_rag.py`

```python
import asyncpg
from typing import Optional, List, Dict, Any
from uuid import UUID
import logging
from app.models.coding_practice import (
    PracticeCategory,
    CodingPracticeCreate,
    CodingPracticeResponse,
    CodingPracticeUpdate,
    PracticeSearchRequest,
    PracticeSearchResponse
)
from app.services.embeddings import EmbeddingService

logger = logging.getLogger(__name__)

class CodingRAGSystem:
    """RAG system for coding best practices and patterns"""
    
    def __init__(self):
        self.embedding_service = EmbeddingService()
    
    async def upsert_practice(
        self,
        db: asyncpg.Connection,
        practice: CodingPracticeCreate
    ) -> UUID:
        """
        Store coding best practice with vector embedding.
        
        Args:
            db: Database connection
            practice: Practice to store
        
        Returns:
            UUID of created/updated practice
        """
        # Generate embedding
        embedding = await self.embedding_service.generate_embedding(
            practice.content
        )
        
        # Check for duplicates (high similarity)
        existing = await self._find_similar_practice(
            db=db,
            content=practice.content,
            user_id=practice.user_id,
            category=practice.category,
            threshold=0.95
        )
        
        if existing:
            # Update existing practice
            practice_id = existing['id']
            logger.info(f"Updating existing practice {practice_id}")
            
            await db.execute("""
                UPDATE coding_practices
                SET content = $1,
                    embedding = CAST($2 AS vector),
                    confidence = GREATEST(confidence, $3),
                    updated_at = NOW()
                WHERE id = $4
            """, practice.content, embedding, practice.confidence, practice_id)
        else:
            # Insert new practice
            practice_id = await db.fetchval("""
                INSERT INTO coding_practices (
                    user_id, category, title, content, embedding,
                    language, framework, confidence, metadata
                )
                VALUES ($1, $2, $3, $4, CAST($5 AS vector), $6, $7, $8, $9)
                RETURNING id
            """, 
                practice.user_id,
                practice.category.value,
                practice.title,
                practice.content,
                embedding,
                practice.language,
                practice.framework,
                practice.confidence,
                practice.metadata
            )
            logger.info(f"Created new practice {practice_id}")
        
        return practice_id
    
    async def retrieve(
        self,
        db: asyncpg.Connection,
        request: PracticeSearchRequest
    ) -> PracticeSearchResponse:
        """
        Retrieve relevant best practices using hybrid search.
        
        Hybrid approach:
        1. Vector similarity (semantic)
        2. Category/language/framework filters
        3. User-specific + global practices
        4. Confidence threshold
        
        Args:
            db: Database connection
            request: Search request parameters
        
        Returns:
            PracticeSearchResponse with ranked results
        """
        # Generate query embedding
        query_embedding = await self.embedding_service.generate_embedding(
            request.query
        )
        
        # Build filter conditions
        filters = ["confidence >= $3"]
        params = [query_embedding, request.top_k, request.min_confidence]
        param_idx = 4
        
        # User scope filter
        if request.user_id and request.include_global:
            filters.append(f"(user_id = ${param_idx} OR user_id IS NULL)")
            params.append(request.user_id)
            param_idx += 1
        elif request.user_id:
            filters.append(f"user_id = ${param_idx}")
            params.append(request.user_id)
            param_idx += 1
        elif not request.include_global:
            filters.append("user_id IS NOT NULL")
        
        # Category filter
        if request.category:
            filters.append(f"category = ${param_idx}")
            params.append(request.category.value)
            param_idx += 1
        
        # Language filter
        if request.language:
            filters.append(f"language = ${param_idx}")
            params.append(request.language.lower())
            param_idx += 1
        
        # Framework filter
        if request.framework:
            filters.append(f"framework = ${param_idx}")
            params.append(request.framework.lower())
            param_idx += 1
        
        filter_clause = " AND ".join(filters)
        
        # Execute hybrid search
        rows = await db.fetch(f"""
            SELECT 
                id, user_id, category, title, content,
                language, framework, confidence, usage_count,
                success_rate, metadata, created_at, updated_at,
                1 - (embedding <=> CAST($1 AS vector)) as similarity
            FROM coding_practices
            WHERE {filter_clause}
            ORDER BY 
                (1 - (embedding <=> CAST($1 AS vector))) * confidence DESC,
                success_rate DESC
            LIMIT $2
        """, *params)
        
        # Convert to response models
        practices = [
            CodingPracticeResponse(
                **dict(row),
                similarity=row['similarity']
            )
            for row in rows
        ]
        
        # Get total count for metadata
        total_count = await db.fetchval(f"""
            SELECT COUNT(*)
            FROM coding_practices
            WHERE {filter_clause}
        """, *params[2:])  # Skip embedding and limit
        
        logger.info(
            f"Retrieved {len(practices)}/{total_count} practices for query: "
            f"{request.query[:50]}..."
        )
        
        return PracticeSearchResponse(
            practices=practices,
            total_count=total_count,
            query=request.query
        )
    
    async def update_practice_metrics(
        self,
        db: asyncpg.Connection,
        practice_id: UUID,
        success: bool
    ) -> None:
        """
        Update usage count and success rate for a practice.
        
        Running average calculation:
        new_rate = (old_rate * count + (1 if success else 0)) / (count + 1)
        
        Args:
            db: Database connection
            practice_id: Practice to update
            success: Whether the practice led to successful code
        """
        await db.execute("""
            UPDATE coding_practices
            SET 
                usage_count = usage_count + 1,
                success_rate = (
                    (success_rate * usage_count + $2) / (usage_count + 1)
                ),
                updated_at = NOW()
            WHERE id = $1
        """, practice_id, 1.0 if success else 0.0)
        
        logger.info(
            f"Updated metrics for practice {practice_id}: "
            f"success={success}"
        )
    
    async def get_practice(
        self,
        db: asyncpg.Connection,
        practice_id: UUID
    ) -> Optional[CodingPracticeResponse]:
        """Get single practice by ID"""
        row = await db.fetchrow("""
            SELECT 
                id, user_id, category, title, content,
                language, framework, confidence, usage_count,
                success_rate, metadata, created_at, updated_at
            FROM coding_practices
            WHERE id = $1
        """, practice_id)
        
        if not row:
            return None
        
        return CodingPracticeResponse(**dict(row))
    
    async def update_practice(
        self,
        db: asyncpg.Connection,
        practice_id: UUID,
        updates: CodingPracticeUpdate,
        user_id: Optional[str] = None
    ) -> bool:
        """
        Update practice fields.
        
        Args:
            db: Database connection
            practice_id: Practice to update
            updates: Fields to update
            user_id: User making update (authorization)
        
        Returns:
            True if updated, False if not found or unauthorized
        """
        # Authorization check
        if user_id:
            authorized = await db.fetchval("""
                SELECT EXISTS(
                    SELECT 1 FROM coding_practices
                    WHERE id = $1 AND (user_id = $2 OR user_id IS NULL)
                )
            """, practice_id, user_id)
            
            if not authorized:
                logger.warning(f"Unauthorized update attempt: {practice_id}")
                return False
        
        # Build update query
        update_fields = []
        params = []
        param_idx = 1
        
        if updates.title is not None:
            update_fields.append(f"title = ${param_idx}")
            params.append(updates.title)
            param_idx += 1
        
        if updates.content is not None:
            update_fields.append(f"content = ${param_idx}")
            params.append(updates.content)
            param_idx += 1
            
            # Regenerate embedding if content changed
            embedding = await self.embedding_service.generate_embedding(
                updates.content
            )
            update_fields.append(f"embedding = CAST(${param_idx} AS vector)")
            params.append(embedding)
            param_idx += 1
        
        if updates.confidence is not None:
            update_fields.append(f"confidence = ${param_idx}")
            params.append(updates.confidence)
            param_idx += 1
        
        if updates.metadata is not None:
            update_fields.append(f"metadata = ${param_idx}")
            params.append(updates.metadata)
            param_idx += 1
        
        if not update_fields:
            return True  # No updates needed
        
        update_fields.append("updated_at = NOW()")
        params.append(practice_id)
        
        result = await db.execute(f"""
            UPDATE coding_practices
            SET {", ".join(update_fields)}
            WHERE id = ${param_idx}
        """, *params)
        
        return result != "UPDATE 0"
    
    async def delete_practice(
        self,
        db: asyncpg.Connection,
        practice_id: UUID,
        user_id: Optional[str] = None
    ) -> bool:
        """
        Delete practice (with authorization).
        
        Args:
            db: Database connection
            practice_id: Practice to delete
            user_id: User making deletion (authorization)
        
        Returns:
            True if deleted, False if not found or unauthorized
        """
        if user_id:
            result = await db.execute("""
                DELETE FROM coding_practices
                WHERE id = $1 AND (user_id = $2 OR user_id IS NULL)
            """, practice_id, user_id)
        else:
            result = await db.execute("""
                DELETE FROM coding_practices
                WHERE id = $1
            """, practice_id)
        
        return result != "DELETE 0"
    
    async def _find_similar_practice(
        self,
        db: asyncpg.Connection,
        content: str,
        user_id: Optional[str],
        category: PracticeCategory,
        threshold: float = 0.95
    ) -> Optional[Dict[str, Any]]:
        """Find very similar existing practice for deduplication"""
        embedding = await self.embedding_service.generate_embedding(content)
        
        row = await db.fetchrow("""
            SELECT id, confidence
            FROM coding_practices
            WHERE user_id = $1
                AND category = $2
                AND (1 - (embedding <=> CAST($3 AS vector))) >= $4
            ORDER BY (1 - (embedding <=> CAST($3 AS vector))) DESC
            LIMIT 1
        """, user_id, category.value, embedding, threshold)
        
        return dict(row) if row else None
```

### Phase 4: API Endpoints

**File**: `app/routers/coding_practices.py`

```python
from fastapi import APIRouter, Depends, HTTPException, status
from typing import List
from uuid import UUID
import asyncpg

from app.models.coding_practice import (
    CodingPracticeCreate,
    CodingPracticeResponse,
    CodingPracticeUpdate,
    PracticeSearchRequest,
    PracticeSearchResponse
)
from app.services.coding_rag import CodingRAGSystem
from app.database import get_db

router = APIRouter(prefix="/api/coding-practices", tags=["coding-practices"])
rag_system = CodingRAGSystem()

@router.post("/", response_model=CodingPracticeResponse, status_code=201)
async def create_practice(
    practice: CodingPracticeCreate,
    db: asyncpg.Connection = Depends(get_db)
):
    """Create a new coding practice"""
    practice_id = await rag_system.upsert_practice(db, practice)
    result = await rag_system.get_practice(db, practice_id)
    
    if not result:
        raise HTTPException(500, "Failed to create practice")
    
    return result

@router.post("/search", response_model=PracticeSearchResponse)
async def search_practices(
    request: PracticeSearchRequest,
    db: asyncpg.Connection = Depends(get_db)
):
    """Search for relevant coding practices"""
    return await rag_system.retrieve(db, request)

@router.get("/{practice_id}", response_model=CodingPracticeResponse)
async def get_practice(
    practice_id: UUID,
    db: asyncpg.Connection = Depends(get_db)
):
    """Get a specific coding practice"""
    result = await rag_system.get_practice(db, practice_id)
    
    if not result:
        raise HTTPException(404, "Practice not found")
    
    return result

@router.patch("/{practice_id}", response_model=CodingPracticeResponse)
async def update_practice(
    practice_id: UUID,
    updates: CodingPracticeUpdate,
    user_id: str,  # TODO: Get from auth
    db: asyncpg.Connection = Depends(get_db)
):
    """Update a coding practice"""
    success = await rag_system.update_practice(db, practice_id, updates, user_id)
    
    if not success:
        raise HTTPException(404, "Practice not found or unauthorized")
    
    result = await rag_system.get_practice(db, practice_id)
    return result

@router.delete("/{practice_id}", status_code=204)
async def delete_practice(
    practice_id: UUID,
    user_id: str,  # TODO: Get from auth
    db: asyncpg.Connection = Depends(get_db)
):
    """Delete a coding practice"""
    success = await rag_system.delete_practice(db, practice_id, user_id)
    
    if not success:
        raise HTTPException(404, "Practice not found or unauthorized")

@router.post("/{practice_id}/feedback", status_code=204)
async def record_practice_feedback(
    practice_id: UUID,
    success: bool,
    db: asyncpg.Connection = Depends(get_db)
):
    """Record whether a practice led to successful code generation"""
    await rag_system.update_practice_metrics(db, practice_id, success)
```

### Phase 5: Register Router

**File**: `app/main.py` (update)

```python
# Add import
from app.routers import coding_practices

# Register router
app.include_router(coding_practices.router)
```

---

## Testing Requirements

### Unit Tests

**File**: `tests/test_coding_rag.py`

```python
import pytest
from app.services.coding_rag import CodingRAGSystem
from app.models.coding_practice import (
    CodingPracticeCreate,
    PracticeCategory,
    PracticeSearchRequest
)

@pytest.mark.asyncio
async def test_upsert_practice(db):
    """Test creating and updating practices"""
    rag = CodingRAGSystem()
    
    # Create practice
    practice = CodingPracticeCreate(
        category=PracticeCategory.REACT_PATTERNS,
        title="Use Custom Hooks for Logic Separation",
        content="Extract complex logic into custom hooks...",
        language="typescript",
        framework="react"
    )
    
    practice_id = await rag.upsert_practice(db, practice)
    assert practice_id is not None
    
    # Verify retrieval
    result = await rag.get_practice(db, practice_id)
    assert result.title == practice.title
    assert result.category == practice.category

@pytest.mark.asyncio
async def test_semantic_search(db):
    """Test vector similarity search"""
    rag = CodingRAGSystem()
    
    # Insert test practices
    practices = [
        CodingPracticeCreate(
            category=PracticeCategory.REACT_PATTERNS,
            title="State Management with Zustand",
            content="Use Zustand for lightweight state management...",
            language="typescript",
            framework="react"
        ),
        CodingPracticeCreate(
            category=PracticeCategory.FASTAPI_PATTERNS,
            title="Async Database Operations",
            content="Always use async database operations with asyncpg...",
            language="python",
            framework="fastapi"
        )
    ]
    
    for p in practices:
        await rag.upsert_practice(db, p)
    
    # Search for React patterns
    request = PracticeSearchRequest(
        query="state management in React",
        language="typescript",
        top_k=5
    )
    
    response = await rag.retrieve(db, request)
    
    assert len(response.practices) > 0
    assert response.practices[0].language == "typescript"
    assert "zustand" in response.practices[0].content.lower()

@pytest.mark.asyncio
async def test_deduplication(db):
    """Test that similar practices get deduplicated"""
    rag = CodingRAGSystem()
    
    practice1 = CodingPracticeCreate(
        category=PracticeCategory.TESTING,
        title="Unit Testing Best Practices",
        content="Always write unit tests for business logic...",
        language="python"
    )
    
    # Insert first time
    id1 = await rag.upsert_practice(db, practice1)
    
    # Try to insert very similar practice
    practice2 = CodingPracticeCreate(
        category=PracticeCategory.TESTING,
        title="Unit Testing Best Practices",
        content="Always write unit tests for business logic and edge cases...",
        language="python"
    )
    
    id2 = await rag.upsert_practice(db, practice2)
    
    # Should update existing, not create new
    assert id1 == id2

@pytest.mark.asyncio
async def test_practice_metrics(db):
    """Test usage tracking and success rate"""
    rag = CodingRAGSystem()
    
    practice = CodingPracticeCreate(
        category=PracticeCategory.ERROR_HANDLING,
        title="Graceful Error Handling",
        content="Always use try-except with specific exceptions...",
        language="python"
    )
    
    practice_id = await rag.upsert_practice(db, practice)
    
    # Record successful uses
    await rag.update_practice_metrics(db, practice_id, success=True)
    await rag.update_practice_metrics(db, practice_id, success=True)
    await rag.update_practice_metrics(db, practice_id, success=False)
    
    # Check metrics
    result = await rag.get_practice(db, practice_id)
    assert result.usage_count == 3
    assert abs(result.success_rate - 0.667) < 0.01  # 2/3
```

### Integration Tests

```bash
# Run tests
pytest tests/test_coding_rag.py -v

# Expected: All tests pass
```

---

## Success Criteria

✅ **Database Schema**:
- Migration creates `coding_practices` table
- HNSW vector index working
- Composite indexes functional

✅ **RAG Service**:
- Practices can be created and retrieved
- Vector similarity search returns relevant results
- Deduplication works (>0.95 similarity)
- Metrics tracking functional

✅ **API Endpoints**:
- All CRUD operations working
- Search returns ranked results
- Authorization enforced

✅ **Tests**:
- Unit tests pass (>95% coverage)
- Integration tests verify end-to-end flow

✅ **Performance**:
- Practice retrieval: <100ms (p95)
- Vector search: <150ms (p95)
- Embedding generation: <300ms

---

## Rollback Plan

If issues arise:

```bash
# Revert migration
alembic downgrade -1

# Remove new files
rm app/services/coding_rag.py
rm app/routers/coding_practices.py
rm app/models/coding_practice.py
rm tests/test_coding_rag.py

# Restart server
supervisorctl restart margot-backend
```

---

## Notes

- Uses same embedding model as memory system (OpenAI text-embedding-3-small)
- Global practices (user_id=NULL) available to all users
- User-specific practices override global when both match
- Confidence and success_rate used for ranking
- Metadata field stores arbitrary JSON (source files, authors, etc.)
- Future: Extract practices from successful coding sessions automatically

---

## Next Steps

After completing this ticket:
- **Ticket 002**: Coding Subagent Core (uses this RAG system)
- **Ticket 005**: Ingest initial best practices corpus