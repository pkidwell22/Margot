---
title: asyncpg Patterns
category: database_patterns
language: python
framework: fastapi
confidence: 1.0
---

# asyncpg Patterns

## Overview

asyncpg is the fastest PostgreSQL client for Python, providing native async support. When used with SQLAlchemy 2.0, it enables high-performance database operations in FastAPI applications.

## Benefits

- **Performance**: Fastest Python PostgreSQL driver
- **Async Native**: Non-blocking database operations
- **Connection Pooling**: Efficient connection management
- **Prepared Statements**: Automatic query optimization

## Code Examples

### Connection Pool Setup

```python
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool, AsyncAdaptedQueuePool

# Production configuration with connection pooling
engine = create_async_engine(
    "postgresql+asyncpg://user:pass@localhost/dbname",
    # Pool configuration
    pool_size=20,           # Baseline connections
    max_overflow=10,        # Extra connections when needed
    pool_timeout=30,        # Wait for connection timeout
    pool_recycle=1800,      # Recycle connections every 30 min
    pool_pre_ping=True,     # Verify connection health
    # Performance settings
    echo=False,             # Disable SQL logging in production
    echo_pool="debug",      # Log pool events (remove in production)
)

# For serverless/Lambda (no pooling)
serverless_engine = create_async_engine(
    "postgresql+asyncpg://user:pass@localhost/dbname",
    poolclass=NullPool,  # No connection pooling
)
```

### Batch Operations

```python
from sqlalchemy import insert, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

async def bulk_insert_users(db: AsyncSession, users: list[UserCreate]):
    """Efficiently insert many users at once."""
    # Batch insert with executemany
    await db.execute(
        insert(User),
        [user.model_dump() for user in users],
    )
    await db.commit()

async def upsert_users(db: AsyncSession, users: list[UserCreate]):
    """Insert or update (upsert) many users."""
    stmt = pg_insert(User).values(
        [user.model_dump() for user in users]
    )
    # On conflict, update existing
    stmt = stmt.on_conflict_do_update(
        index_elements=['email'],
        set_={
            'username': stmt.excluded.username,
            'updated_at': func.now(),
        }
    )
    await db.execute(stmt)
    await db.commit()

async def bulk_update(db: AsyncSession, updates: list[dict]):
    """Batch update with single query."""
    # Using CASE statement for batch updates
    from sqlalchemy import case, update

    # Build CASE expression for each field
    when_clauses = [(User.id == u['id'], u['status']) for u in updates]

    stmt = (
        update(User)
        .where(User.id.in_([u['id'] for u in updates]))
        .values(status=case(*when_clauses))
    )
    await db.execute(stmt)
    await db.commit()
```

### Streaming Large Results

```python
async def stream_users(db: AsyncSession) -> AsyncGenerator[User, None]:
    """Stream large result sets without loading all into memory."""
    # Use stream_results for large queries
    result = await db.stream(
        select(User).order_by(User.created_at)
    )

    async for row in result:
        yield row[0]

# Usage
async def export_users():
    async with get_db_session() as db:
        async for user in stream_users(db):
            yield f"{user.id},{user.email}\n"

# Chunked processing
async def process_all_users_chunked(db: AsyncSession, chunk_size: int = 1000):
    """Process users in chunks to manage memory."""
    result = await db.stream(
        select(User).order_by(User.id)
    )

    chunk = []
    async for row in result:
        chunk.append(row[0])
        if len(chunk) >= chunk_size:
            await process_chunk(chunk)
            chunk = []

    if chunk:  # Process remaining
        await process_chunk(chunk)
```

### Raw asyncpg for Performance-Critical Operations

```python
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

async def execute_raw_copy(db: AsyncSession, csv_data: str):
    """Use PostgreSQL COPY for fastest bulk inserts."""
    # Get raw asyncpg connection
    raw_conn = await db.connection()
    asyncpg_conn = await raw_conn.get_raw_connection()

    # Use asyncpg's copy_records_to_table
    await asyncpg_conn.copy_records_to_table(
        'users',
        records=[(row['email'], row['username']) for row in data],
        columns=['email', 'username'],
    )

async def execute_with_timeout(db: AsyncSession, stmt, timeout: float = 30.0):
    """Execute with statement timeout."""
    await db.execute(text(f"SET statement_timeout = '{int(timeout * 1000)}'"))
    result = await db.execute(stmt)
    await db.execute(text("SET statement_timeout = 0"))
    return result
```

### Connection Health Checks

```python
from fastapi import FastAPI
from sqlalchemy import text

app = FastAPI()

@app.get("/health")
async def health_check(db: AsyncSession = Depends(get_db)):
    """Database health check endpoint."""
    try:
        # Simple query to verify connection
        result = await db.execute(text("SELECT 1"))
        result.scalar()
        return {"status": "healthy", "database": "connected"}
    except Exception as e:
        return {"status": "unhealthy", "database": str(e)}

@app.get("/health/detailed")
async def detailed_health(db: AsyncSession = Depends(get_db)):
    """Detailed health with pool stats."""
    pool = db.get_bind().pool

    return {
        "status": "healthy",
        "pool": {
            "size": pool.size(),
            "checked_in": pool.checkedin(),
            "checked_out": pool.checkedout(),
            "overflow": pool.overflow(),
        }
    }
```

### Query Performance

```python
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload, joinedload

# Avoid N+1 queries with eager loading
async def get_users_with_posts(db: AsyncSession) -> list[User]:
    """Load users with their posts in single query."""
    result = await db.execute(
        select(User)
        .options(selectinload(User.posts))  # Separate query for posts
        .limit(100)
    )
    return result.scalars().all()

# Use indexes effectively
async def search_by_email(db: AsyncSession, email: str):
    """Search using indexed column."""
    result = await db.execute(
        select(User)
        .where(User.email == email)  # Uses unique index
    )
    return result.scalar_one_or_none()

# Avoid SELECT *
async def get_user_summary(db: AsyncSession, user_id: str):
    """Select only needed columns."""
    result = await db.execute(
        select(User.id, User.email, User.username)  # Not SELECT *
        .where(User.id == user_id)
    )
    return result.one_or_none()
```

## When to Use

- **High throughput**: Many concurrent database operations
- **Large datasets**: Streaming and pagination
- **Bulk operations**: Batch inserts/updates
- **FastAPI apps**: Async-first applications

## Common Pitfalls

- **Connection exhaustion**: Monitor pool usage
- **Missing indexes**: Profile slow queries
- **Blocking operations**: Don't use sync drivers
- **Memory issues**: Stream large results

## Related Patterns

- **Connection Pooling**: PgBouncer for external pooling
- **Read Replicas**: Separate read/write connections
- **Query Caching**: Redis for frequent queries
