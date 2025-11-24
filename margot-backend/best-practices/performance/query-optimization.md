---
title: Query Optimization
category: database_patterns
language: sql
framework: postgresql
confidence: 1.0
---

# Query Optimization

## Overview

Query optimization ensures database operations run efficiently. This involves proper indexing, query structure, and understanding PostgreSQL's query planner.

## Benefits

- **Performance**: Faster response times
- **Scalability**: Handle more load
- **Cost Efficiency**: Less database resources
- **User Experience**: Responsive applications

## Code Examples

### Index Strategy

```sql
-- Primary key index (automatic)
CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email VARCHAR(255) NOT NULL,
    username VARCHAR(50) NOT NULL,
    created_at TIMESTAMP DEFAULT NOW()
);

-- Unique index for lookups
CREATE UNIQUE INDEX idx_users_email ON users(email);

-- Composite index for common queries
CREATE INDEX idx_users_status_created ON users(status, created_at DESC);

-- Partial index for filtered queries
CREATE INDEX idx_active_users ON users(email)
WHERE is_active = true;

-- GIN index for full-text search
CREATE INDEX idx_posts_content_search ON posts
USING GIN (to_tsvector('english', content));

-- BRIN index for time-series data
CREATE INDEX idx_events_timestamp ON events
USING BRIN (created_at);
```

### SQLAlchemy Index Definitions

```python
from sqlalchemy import Index, Column, String
from sqlalchemy.orm import declarative_base

Base = declarative_base()

class User(Base):
    __tablename__ = "users"

    id = Column(UUID, primary_key=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    username = Column(String(50), nullable=False)
    status = Column(String(20), default="active")
    created_at = Column(DateTime, default=func.now())

    # Composite index
    __table_args__ = (
        Index('idx_status_created', 'status', 'created_at'),
    )

class Post(Base):
    __tablename__ = "posts"

    id = Column(UUID, primary_key=True)
    title = Column(String(200), nullable=False)
    content = Column(Text)
    author_id = Column(UUID, ForeignKey("users.id"), index=True)

    # Full-text search index
    __table_args__ = (
        Index(
            'idx_posts_search',
            func.to_tsvector('english', title + ' ' + content),
            postgresql_using='gin'
        ),
    )
```

### Query Analysis

```python
from sqlalchemy import text

async def analyze_query(db: AsyncSession, query: str):
    """Get query execution plan."""
    result = await db.execute(
        text(f"EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) {query}")
    )
    return result.scalar()

async def find_slow_queries(db: AsyncSession):
    """Find slow queries using pg_stat_statements."""
    result = await db.execute(text("""
        SELECT
            query,
            calls,
            total_exec_time / calls as avg_time,
            rows / calls as avg_rows
        FROM pg_stat_statements
        ORDER BY total_exec_time DESC
        LIMIT 20
    """))
    return result.fetchall()
```

### Optimized Query Patterns

```python
from sqlalchemy import select, func, and_, or_

# BAD: Multiple separate queries
async def get_user_stats_bad(db: AsyncSession, user_id: str):
    user = await db.get(User, user_id)
    posts = await db.execute(select(func.count(Post.id)).where(Post.author_id == user_id))
    comments = await db.execute(select(func.count(Comment.id)).where(Comment.author_id == user_id))
    return {
        "user": user,
        "post_count": posts.scalar(),
        "comment_count": comments.scalar(),
    }

# GOOD: Single query with aggregations
async def get_user_stats_good(db: AsyncSession, user_id: str):
    result = await db.execute(text("""
        SELECT
            u.*,
            (SELECT COUNT(*) FROM posts WHERE author_id = u.id) as post_count,
            (SELECT COUNT(*) FROM comments WHERE author_id = u.id) as comment_count
        FROM users u
        WHERE u.id = :user_id
    """), {"user_id": user_id})
    return result.mappings().one()

# Pagination with keyset (cursor) - more efficient than OFFSET
async def get_posts_cursor(
    db: AsyncSession,
    cursor: str | None,
    limit: int = 20,
):
    """Cursor-based pagination (better for large datasets)."""
    query = select(Post).order_by(Post.created_at.desc(), Post.id.desc())

    if cursor:
        # Decode cursor to get (timestamp, id)
        cursor_data = decode_cursor(cursor)
        query = query.where(
            or_(
                Post.created_at < cursor_data['created_at'],
                and_(
                    Post.created_at == cursor_data['created_at'],
                    Post.id < cursor_data['id']
                )
            )
        )

    query = query.limit(limit + 1)  # Fetch one extra to check has_more
    result = await db.execute(query)
    posts = result.scalars().all()

    has_more = len(posts) > limit
    if has_more:
        posts = posts[:limit]

    next_cursor = encode_cursor(posts[-1]) if posts and has_more else None

    return {"posts": posts, "next_cursor": next_cursor, "has_more": has_more}
```

### Avoiding N+1 Queries

```python
from sqlalchemy.orm import selectinload, joinedload, subqueryload

# BAD: N+1 queries
async def get_posts_with_authors_bad(db: AsyncSession):
    result = await db.execute(select(Post))
    posts = result.scalars().all()

    for post in posts:
        # Each access triggers separate query
        print(post.author.name)  # N additional queries!

# GOOD: Eager loading with selectinload (separate IN query)
async def get_posts_with_authors_good(db: AsyncSession):
    result = await db.execute(
        select(Post)
        .options(selectinload(Post.author))  # One additional query
    )
    posts = result.scalars().all()

    for post in posts:
        print(post.author.name)  # No additional queries

# GOOD: Eager loading with joinedload (single JOIN)
async def get_posts_with_authors_join(db: AsyncSession):
    result = await db.execute(
        select(Post)
        .options(joinedload(Post.author))  # JOIN in same query
    )
    return result.unique().scalars().all()

# Nested eager loading
async def get_users_with_posts_and_comments(db: AsyncSession):
    result = await db.execute(
        select(User)
        .options(
            selectinload(User.posts).selectinload(Post.comments)
        )
    )
    return result.scalars().all()
```

### Caching Query Results

```python
import hashlib
import json
from redis import Redis

redis_client = Redis.from_url(os.getenv("REDIS_URL"))

def cache_key(query: str, params: dict) -> str:
    """Generate cache key from query and parameters."""
    data = json.dumps({"query": query, "params": params}, sort_keys=True)
    return f"query:{hashlib.md5(data.encode()).hexdigest()}"

async def cached_query(
    db: AsyncSession,
    query,
    params: dict,
    ttl: int = 300,  # 5 minutes
):
    """Execute query with caching."""
    key = cache_key(str(query), params)

    # Try cache first
    cached = redis_client.get(key)
    if cached:
        return json.loads(cached)

    # Execute query
    result = await db.execute(query, params)
    data = [dict(row) for row in result.mappings()]

    # Cache result
    redis_client.setex(key, ttl, json.dumps(data))

    return data
```

### Database Statistics

```sql
-- Table statistics
SELECT
    relname as table_name,
    n_live_tup as live_rows,
    n_dead_tup as dead_rows,
    last_vacuum,
    last_autovacuum
FROM pg_stat_user_tables
ORDER BY n_live_tup DESC;

-- Index usage
SELECT
    indexrelname as index_name,
    idx_scan as times_used,
    idx_tup_read as tuples_read,
    idx_tup_fetch as tuples_fetched
FROM pg_stat_user_indexes
ORDER BY idx_scan DESC;

-- Unused indexes (candidates for removal)
SELECT
    indexrelname as index_name,
    relname as table_name,
    idx_scan as times_used
FROM pg_stat_user_indexes
WHERE idx_scan = 0
AND indexrelname NOT LIKE '%_pkey';
```

## When to Use

- **Slow queries**: Profile and optimize hotspots
- **High load**: Prepare for scaling
- **Large tables**: Proper indexing strategy
- **Reporting**: Optimize complex aggregations

## Common Pitfalls

- **Over-indexing**: Too many indexes slow writes
- **Wrong index**: Use EXPLAIN to verify usage
- **Missing VACUUM**: Dead tuples hurt performance
- **SELECT ***: Only select needed columns

## Related Patterns

- **Connection Pooling**: PgBouncer
- **Read Replicas**: Scale reads
- **Partitioning**: Large table management
