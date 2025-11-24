---
title: Dependency Injection
category: fastapi_patterns
language: python
framework: fastapi
confidence: 1.0
---

# Dependency Injection

## Overview

FastAPI's dependency injection system allows you to declare requirements that endpoints need, which FastAPI resolves and provides automatically. This promotes clean, testable, and reusable code.

## Benefits

- **Testability**: Easy to mock dependencies
- **Reusability**: Share logic across endpoints
- **Separation of Concerns**: Endpoints focus on business logic
- **Type Safety**: Full type checking support

## Code Examples

### Database Session Dependency

```python
from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession
from typing import AsyncGenerator

async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Dependency that provides database session."""
    async with async_session_maker() as session:
        try:
            yield session
        finally:
            await session.close()

# Usage in endpoint
@app.get("/users")
async def get_users(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User))
    return result.scalars().all()
```

### Authentication Dependency

```python
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

security = HTTPBearer()

async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Dependency that validates token and returns current user."""
    token = credentials.credentials

    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
        user_id = payload.get("sub")
    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token",
        )

    user = await db.get(User, user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )

    return user

# Usage - automatically authenticated
@app.get("/me")
async def get_me(user: User = Depends(get_current_user)):
    return user
```

### Role-Based Access Control

```python
from enum import Enum
from typing import List

class Role(str, Enum):
    USER = "user"
    ADMIN = "admin"
    MODERATOR = "moderator"

def require_roles(allowed_roles: List[Role]):
    """Factory function that creates a role-checking dependency."""
    async def role_checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions",
            )
        return user
    return role_checker

# Usage
@app.delete("/users/{user_id}")
async def delete_user(
    user_id: str,
    admin: User = Depends(require_roles([Role.ADMIN])),
    db: AsyncSession = Depends(get_db),
):
    # Only admins can access this endpoint
    await db.execute(delete(User).where(User.id == user_id))
    await db.commit()
    return {"deleted": user_id}
```

### Service Dependency

```python
class UserService:
    """Service class for user operations."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_user(self, user_id: str) -> User | None:
        return await self.db.get(User, user_id)

    async def create_user(self, data: UserCreate) -> User:
        user = User(**data.model_dump())
        self.db.add(user)
        await self.db.commit()
        await self.db.refresh(user)
        return user

async def get_user_service(
    db: AsyncSession = Depends(get_db),
) -> UserService:
    """Dependency that provides UserService instance."""
    return UserService(db)

# Usage
@app.post("/users")
async def create_user(
    data: UserCreate,
    service: UserService = Depends(get_user_service),
):
    return await service.create_user(data)
```

### Cached Dependency

```python
from functools import lru_cache

class Settings:
    """Application settings loaded once."""
    database_url: str
    api_key: str

    def __init__(self):
        self.database_url = os.getenv("DATABASE_URL")
        self.api_key = os.getenv("API_KEY")

@lru_cache
def get_settings() -> Settings:
    """Cached settings dependency."""
    return Settings()

# Usage
@app.get("/config")
async def get_config(settings: Settings = Depends(get_settings)):
    return {"database": settings.database_url[:20] + "..."}
```

### Query Parameter Dependencies

```python
from fastapi import Query

class PaginationParams:
    """Reusable pagination parameters."""

    def __init__(
        self,
        page: int = Query(1, ge=1, description="Page number"),
        limit: int = Query(20, ge=1, le=100, description="Items per page"),
    ):
        self.page = page
        self.limit = limit
        self.offset = (page - 1) * limit

# Usage
@app.get("/posts")
async def list_posts(
    pagination: PaginationParams = Depends(),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Post)
        .offset(pagination.offset)
        .limit(pagination.limit)
    )
    return result.scalars().all()
```

## When to Use

- **Database access**: Always inject sessions
- **Authentication**: Protect routes with user dependencies
- **Shared logic**: Pagination, filtering, sorting
- **Configuration**: Settings and environment variables
- **External services**: API clients, cache connections

## Common Pitfalls

- **Heavy initialization**: Use `@lru_cache` for expensive dependencies
- **Session scope**: Don't share sessions across requests
- **Missing yields**: Remember `yield` for cleanup
- **Circular imports**: Organize dependencies carefully

## Related Patterns

- **Async Context Managers**: For resource cleanup
- **Service Layer**: Business logic in service classes
- **Repository Pattern**: Data access abstraction
