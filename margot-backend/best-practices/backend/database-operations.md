---
title: Database Connection Patterns
category: database_patterns
language: python
framework: fastapi
confidence: 1.0
---

# Database Connection Patterns

## Overview

Proper database connection management in FastAPI ensures efficient resource usage, prevents connection leaks, and enables async operations with SQLAlchemy 2.0 and asyncpg.

## Benefits

- **Connection Pooling**: Efficient resource reuse
- **Async Support**: Non-blocking database operations
- **Transaction Management**: Proper commit/rollback handling
- **Type Safety**: SQLAlchemy 2.0 with type hints

## Code Examples

### Database Setup

```python
# app/database.py
from sqlalchemy.ext.asyncio import (
    create_async_engine,
    AsyncSession,
    async_sessionmaker,
)
from sqlalchemy.orm import declarative_base
from contextlib import asynccontextmanager

DATABASE_URL = "postgresql+asyncpg://user:pass@localhost/dbname"

# Create async engine with connection pool
engine = create_async_engine(
    DATABASE_URL,
    pool_size=20,
    max_overflow=10,
    pool_timeout=30,
    pool_recycle=1800,  # Recycle connections after 30 min
    echo=False,  # Set True for SQL logging
)

# Session factory
async_session_maker = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)

Base = declarative_base()

@asynccontextmanager
async def get_db_session():
    """Context manager for database sessions."""
    session = async_session_maker()
    try:
        yield session
    finally:
        await session.close()
```

### Dependency Injection

```python
from fastapi import Depends
from typing import AsyncGenerator

async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency for database session."""
    async with async_session_maker() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()

# Usage in endpoints
@app.get("/users")
async def get_users(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User))
    return result.scalars().all()
```

### CRUD Operations

```python
from sqlalchemy import select, update, delete
from sqlalchemy.orm import selectinload

class UserRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_by_id(self, user_id: UUID) -> User | None:
        """Get single user by ID."""
        return await self.db.get(User, user_id)

    async def get_by_email(self, email: str) -> User | None:
        """Get user by email."""
        result = await self.db.execute(
            select(User).where(User.email == email)
        )
        return result.scalar_one_or_none()

    async def list_with_posts(
        self,
        limit: int = 20,
        offset: int = 0,
    ) -> list[User]:
        """List users with eager-loaded posts."""
        result = await self.db.execute(
            select(User)
            .options(selectinload(User.posts))
            .limit(limit)
            .offset(offset)
        )
        return result.scalars().all()

    async def create(self, data: UserCreate) -> User:
        """Create new user."""
        user = User(**data.model_dump())
        self.db.add(user)
        await self.db.commit()
        await self.db.refresh(user)
        return user

    async def update(self, user_id: UUID, data: UserUpdate) -> User | None:
        """Update existing user."""
        # Option 1: Get and modify
        user = await self.get_by_id(user_id)
        if not user:
            return None

        for field, value in data.model_dump(exclude_unset=True).items():
            setattr(user, field, value)

        await self.db.commit()
        await self.db.refresh(user)
        return user

    async def bulk_update(self, user_ids: list[UUID], data: dict) -> int:
        """Bulk update multiple users."""
        result = await self.db.execute(
            update(User)
            .where(User.id.in_(user_ids))
            .values(**data)
        )
        await self.db.commit()
        return result.rowcount

    async def delete(self, user_id: UUID) -> bool:
        """Delete user by ID."""
        result = await self.db.execute(
            delete(User).where(User.id == user_id)
        )
        await self.db.commit()
        return result.rowcount > 0
```

### Transaction Management

```python
from contextlib import asynccontextmanager

@asynccontextmanager
async def transaction(db: AsyncSession):
    """Explicit transaction context manager."""
    try:
        yield db
        await db.commit()
    except Exception:
        await db.rollback()
        raise

# Usage
async def transfer_funds(
    db: AsyncSession,
    from_id: UUID,
    to_id: UUID,
    amount: float,
):
    async with transaction(db):
        # Both operations in same transaction
        await db.execute(
            update(Account)
            .where(Account.id == from_id)
            .values(balance=Account.balance - amount)
        )
        await db.execute(
            update(Account)
            .where(Account.id == to_id)
            .values(balance=Account.balance + amount)
        )
        # Commit happens automatically on context exit
```

### Complex Queries

```python
from sqlalchemy import func, and_, or_, case

async def get_user_statistics(db: AsyncSession) -> dict:
    """Complex query with aggregations."""
    result = await db.execute(
        select(
            func.count(User.id).label("total"),
            func.count(User.id).filter(User.is_active == True).label("active"),
            func.avg(
                func.extract("day", func.now() - User.created_at)
            ).label("avg_age_days"),
        )
    )
    row = result.one()
    return {
        "total": row.total,
        "active": row.active,
        "avg_age_days": float(row.avg_age_days or 0),
    }

async def search_users(
    db: AsyncSession,
    query: str,
    filters: UserFilter,
) -> list[User]:
    """Dynamic query building."""
    stmt = select(User)

    # Dynamic conditions
    conditions = []

    if query:
        conditions.append(
            or_(
                User.name.ilike(f"%{query}%"),
                User.email.ilike(f"%{query}%"),
            )
        )

    if filters.status:
        conditions.append(User.status == filters.status)

    if filters.created_after:
        conditions.append(User.created_at >= filters.created_after)

    if conditions:
        stmt = stmt.where(and_(*conditions))

    result = await db.execute(stmt)
    return result.scalars().all()
```

### Raw SQL (When Needed)

```python
from sqlalchemy import text

async def execute_raw_query(db: AsyncSession, user_id: UUID):
    """Execute raw SQL when ORM is insufficient."""
    result = await db.execute(
        text("""
            SELECT u.*, COUNT(p.id) as post_count
            FROM users u
            LEFT JOIN posts p ON p.author_id = u.id
            WHERE u.id = :user_id
            GROUP BY u.id
        """),
        {"user_id": user_id}
    )
    return result.mappings().one_or_none()
```

## When to Use

- **CRUD operations**: Repository pattern with SQLAlchemy
- **Complex queries**: Query builder with proper typing
- **Bulk operations**: Use update/delete statements
- **Raw SQL**: Complex joins, CTEs, database-specific features

## Common Pitfalls

- **N+1 queries**: Use `selectinload` for relationships
- **Missing await**: All async operations need await
- **Session leaks**: Always close sessions
- **Long transactions**: Keep transactions short

## Related Patterns

- **Repository Pattern**: Abstract data access
- **Unit of Work**: Transaction boundaries
- **Migrations**: Alembic for schema changes
