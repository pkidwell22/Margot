# 01-memory-002: PostgreSQL Database Setup with pgvector

**Status**: 🟡 READY  
**Phase**: 01 - Memory  
**Priority**: P1 - Foundation  
**Estimated Effort**: 3-4 hours

## Description

Set up PostgreSQL database with pgvector extension and create the complete schema for Margot's multi-layered memory system. This includes tables for conversations, messages, semantic memories, episodic memories, and procedural memories with proper indexes for fast retrieval.

## Objectives

1. Configure PostgreSQL connection in FastAPI
2. Enable pgvector extension
3. Create all memory-related tables
4. Set up HNSW indexes for vector similarity search
5. Create database migration system
6. Add connection pooling

## Implementation

### 1. Install Dependencies

Add to `requirements.txt`:
```txt
asyncpg>=0.29.0        # PostgreSQL async driver
pgvector>=0.2.0        # Vector operations  
alembic>=1.13.0        # Database migrations
```

### 2. Database Configuration

Update `app/config.py`:
```python
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    # Existing settings...
    
    # Database
    database_url: str = "postgresql://user:password@localhost:5432/margot"
    database_pool_min_size: int = 5
    database_pool_max_size: int = 20
    
    class Config:
        env_file = ".env"

settings = Settings()
```

Add to `.env`:
```env
DATABASE_URL=postgresql://margot_user:margot_pass@localhost:5432/margot_db
DATABASE_POOL_MIN_SIZE=5
DATABASE_POOL_MAX_SIZE=20
```

### 3. Database Connection Pool

Create `app/database.py`:
```python
import asyncpg
from contextlib import asynccontextmanager
from app.config import settings

class Database:
    """PostgreSQL connection pool manager"""
    
    def __init__(self):
        self.pool: asyncpg.Pool | None = None
    
    async def connect(self):
        """Initialize connection pool"""
        self.pool = await asyncpg.create_pool(
            dsn=settings.database_url,
            min_size=settings.database_pool_min_size,
            max_size=settings.database_pool_max_size,
            command_timeout=60
        )
        
        # Enable pgvector extension
        async with self.pool.acquire() as conn:
            await conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
            print("✅ pgvector extension enabled")
    
    async def disconnect(self):
        """Close connection pool"""
        if self.pool:
            await self.pool.close()
    
    @asynccontextmanager
    async def acquire(self):
        """Context manager for acquiring connections"""
        async with self.pool.acquire() as connection:
            yield connection

# Global database instance
db = Database()
```

### 4. FastAPI Lifespan Integration

Update `app/main.py`:
```python
from contextlib import asynccontextmanager
from fastapi import FastAPI
from app.database import db

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    print("🚀 Margot starting...")
    await db.connect()
    print("✅ Database connected")
    
    yield
    
    # Shutdown
    print("👋 Margot shutting down...")
    await db.disconnect()
    print("✅ Database disconnected")

app = FastAPI(
    title="Margot AI Assistant",
    lifespan=lifespan
)

# ... existing routes ...
```

### 5. Alembic Migration Setup

Initialize Alembic:
```bash
alembic init alembic
```

Update `alembic.ini`:
```ini
sqlalchemy.url = postgresql://margot_user:margot_pass@localhost:5432/margot_db
```

Update `alembic/env.py`:
```python
from app.config import settings

# Set database URL from config
config.set_main_option("sqlalchemy.url", settings.database_url)
```

### 6. Create Initial Migration

Create `alembic/versions/001_create_memory_tables.py`:
```python
"""create memory tables

Revision ID: 001
Revises: 
Create Date: 2024-01-XX
"""
from alembic import op
import sqlalchemy as sa
from pgvector.sqlalchemy import Vector

# revision identifiers
revision = '001'
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    # Enable pgvector extension
    op.execute('CREATE EXTENSION IF NOT EXISTS vector')
    
    # Conversations table
    op.create_table(
        'conversations',
        sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('user_id', sa.String(255), nullable=False),
        sa.Column('created_at', sa.DateTime(), server_default=sa.text('NOW()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.text('NOW()'), nullable=False),
        sa.Column('title', sa.String(500), nullable=True),
        sa.Column('metadata', sa.JSON(), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('idx_conversations_user', 'conversations', ['user_id', 'created_at'])
    
    # Messages table  
    op.create_table(
        'messages',
        sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('conversation_id', sa.UUID(), nullable=False),
        sa.Column('role', sa.String(50), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(), server_default=sa.text('NOW()'), nullable=False),
        sa.Column('metadata', sa.JSON(), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column('tool_calls', sa.JSON(), nullable=True),
        sa.Column('tool_results', sa.JSON(), nullable=True),
        sa.ForeignKeyConstraint(['conversation_id'], ['conversations.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('idx_messages_conversation', 'messages', ['conversation_id', 'created_at'])
    
    # Semantic memories table
    op.create_table(
        'semantic_memories',
        sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('user_id', sa.String(255), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('embedding', Vector(1536), nullable=True),
        sa.Column('category', sa.String(100), nullable=True),
        sa.Column('confidence', sa.Float(), server_default=sa.text('1.0'), nullable=False),
        sa.Column('created_at', sa.DateTime(), server_default=sa.text('NOW()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.text('NOW()'), nullable=False),
        sa.Column('source_conversation_id', sa.UUID(), nullable=True),
        sa.Column('metadata', sa.JSON(), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.ForeignKeyConstraint(['source_conversation_id'], ['conversations.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('idx_semantic_user', 'semantic_memories', ['user_id'])
    
    # Create HNSW index for vector similarity search
    op.execute("""
        CREATE INDEX idx_semantic_embedding 
        ON semantic_memories 
        USING hnsw (embedding vector_cosine_ops)
        WITH (m = 16, ef_construction = 64)
    """)
    
    # Episodic memories table
    op.create_table(
        'episodic_memories',
        sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('user_id', sa.String(255), nullable=False),
        sa.Column('conversation_id', sa.UUID(), nullable=False),
        sa.Column('summary', sa.Text(), nullable=False),
        sa.Column('embedding', Vector(1536), nullable=True),
        sa.Column('key_topics', sa.ARRAY(sa.String()), nullable=True),
        sa.Column('importance_score', sa.Float(), server_default=sa.text('0.5'), nullable=False),
        sa.Column('created_at', sa.DateTime(), server_default=sa.text('NOW()'), nullable=False),
        sa.Column('metadata', sa.JSON(), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.ForeignKeyConstraint(['conversation_id'], ['conversations.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('idx_episodic_user', 'episodic_memories', ['user_id', 'created_at'])
    
    # Create HNSW index
    op.execute("""
        CREATE INDEX idx_episodic_embedding
        ON episodic_memories
        USING hnsw (embedding vector_cosine_ops)
        WITH (m = 16, ef_construction = 64)
    """)
    
    # Procedural memories table
    op.create_table(
        'procedural_memories',
        sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('user_id', sa.String(255), nullable=True),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('workflow_template', sa.JSON(), nullable=False),
        sa.Column('embedding', Vector(1536), nullable=True),
        sa.Column('tags', sa.ARRAY(sa.String()), nullable=True),
        sa.Column('usage_count', sa.Integer(), server_default=sa.text('0'), nullable=False),
        sa.Column('success_rate', sa.Float(), server_default=sa.text('1.0'), nullable=False),
        sa.Column('created_at', sa.DateTime(), server_default=sa.text('NOW()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.text('NOW()'), nullable=False),
        sa.Column('version', sa.Integer(), server_default=sa.text('1'), nullable=False),
        sa.Column('metadata', sa.JSON(), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('idx_procedural_user', 'procedural_memories', ['user_id'])
    op.execute("CREATE INDEX idx_procedural_tags ON procedural_memories USING gin(tags)")
    
    # Create HNSW index
    op.execute("""
        CREATE INDEX idx_procedural_embedding
        ON procedural_memories
        USING hnsw (embedding vector_cosine_ops)
        WITH (m = 16, ef_construction = 64)
    """)
    
    # Memory operations log table
    op.create_table(
        'memory_operations',
        sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('operation_type', sa.String(50), nullable=True),
        sa.Column('memory_type', sa.String(50), nullable=True),
        sa.Column('memory_id', sa.UUID(), nullable=True),
        sa.Column('user_id', sa.String(255), nullable=True),
        sa.Column('conversation_id', sa.UUID(), nullable=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.text('NOW()'), nullable=False),
        sa.Column('metadata', sa.JSON(), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('idx_memory_ops_user', 'memory_operations', ['user_id', 'created_at'])

def downgrade():
    op.drop_table('memory_operations')
    op.drop_table('procedural_memories')
    op.drop_table('episodic_memories')
    op.drop_table('semantic_memories')
    op.drop_table('messages')
    op.drop_table('conversations')
    op.execute('DROP EXTENSION IF EXISTS vector')
```

### 7. Run Migration

```bash
# Create migration
alembic revision --autogenerate -m "create memory tables"

# Apply migration
alembic upgrade head

# Verify
psql -d margot_db -c "\dt"  # List tables
psql -d margot_db -c "\di"  # List indexes
```

## Testing

Create `tests/test_database.py`:
```python
import pytest
import asyncpg
from app.database import db
from app.config import settings

@pytest.mark.asyncio
async def test_database_connection():
    """Test database connection pool"""
    await db.connect()
    assert db.pool is not None
    
    async with db.acquire() as conn:
        result = await conn.fetchval("SELECT 1")
        assert result == 1
    
    await db.disconnect()

@pytest.mark.asyncio  
async def test_pgvector_extension():
    """Test pgvector extension is enabled"""
    await db.connect()
    
    async with db.acquire() as conn:
        result = await conn.fetchval("""
            SELECT EXISTS(
                SELECT 1 FROM pg_extension WHERE extname = 'vector'
            )
        """)
        assert result is True
    
    await db.disconnect()

@pytest.mark.asyncio
async def test_tables_exist():
    """Test all memory tables were created"""
    await db.connect()
    
    expected_tables = [
        'conversations',
        'messages',
        'semantic_memories',
        'episodic_memories',
        'procedural_memories',
        'memory_operations'
    ]
    
    async with db.acquire() as conn:
        for table in expected_tables:
            exists = await conn.fetchval(f"""
                SELECT EXISTS (
                    SELECT FROM information_schema.tables 
                    WHERE table_name = '{table}'
                )
            """)
            assert exists, f"Table {table} does not exist"
    
    await db.disconnect()

@pytest.mark.asyncio
async def test_vector_indexes_exist():
    """Test HNSW indexes for vector similarity search"""
    await db.connect()
    
    expected_indexes = [
        'idx_semantic_embedding',
        'idx_episodic_embedding',
        'idx_procedural_embedding'
    ]
    
    async with db.acquire() as conn:
        for index in expected_indexes:
            exists = await conn.fetchval(f"""
                SELECT EXISTS (
                    SELECT FROM pg_indexes 
                    WHERE indexname = '{index}'
                )
            """)
            assert exists, f"Index {index} does not exist"
    
    await db.disconnect()
```

Run tests:
```bash
pytest tests/test_database.py -v
```

## Success Criteria

- [ ] PostgreSQL connection pool working
- [ ] pgvector extension enabled
- [ ] All 6 tables created with proper schemas
- [ ] HNSW indexes created for vector columns
- [ ] Alembic migrations working
- [ ] Database connection integrated with FastAPI lifespan
- [ ] All tests passing

## Integration Points

- **Next**: `01-memory-003` - Base interfaces will use this database connection
- **Blocks**: All memory layer implementations depend on this

## Performance Notes

**HNSW Index Tuning:**
- `m=16`: Good balance of accuracy vs build time
- `ef_construction=64`: Reasonable build speed
- Can adjust later based on query performance

**Connection Pool:**
- Min 5 connections: Handle baseline load
- Max 20 connections: Prevent resource exhaustion
- Adjust based on actual usage patterns

## Cost Impact

- **Storage**: ~1GB for 100K memories (very cheap)
- **Compute**: Standard PostgreSQL instance
- **HNSW indexes**: Slightly larger but much faster queries (10-100x)

## References

- pgvector docs: https://github.com/pgvector/pgvector
- asyncpg docs: https://magicstack.github.io/asyncpg/
- Alembic docs: https://alembic.sqlalchemy.org/

## Notes

**Why asyncpg over SQLAlchemy?**
- 3-5x faster for vector operations
- Lower memory overhead
- Better async support
- SQLAlchemy can be added later if needed for migrations
