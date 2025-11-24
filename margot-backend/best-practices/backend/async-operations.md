---
title: Async Operations
category: async_patterns
language: python
framework: fastapi
confidence: 1.0
---

# Async Operations

## Overview

FastAPI is built on async Python (asyncio), enabling efficient handling of I/O-bound operations like database queries, API calls, and file operations without blocking the event loop.

## Benefits

- **Concurrency**: Handle thousands of requests simultaneously
- **Performance**: No thread overhead for I/O operations
- **Scalability**: Efficient resource utilization
- **Responsiveness**: Non-blocking request handling

## Code Examples

### Basic Async Endpoint

```python
from fastapi import FastAPI
import httpx

app = FastAPI()

# Async endpoint with external API call
@app.get("/users/{user_id}")
async def get_user(user_id: str):
    async with httpx.AsyncClient() as client:
        response = await client.get(f"https://api.example.com/users/{user_id}")
        return response.json()

# Async database operation
@app.get("/posts")
async def get_posts(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Post).limit(10))
    return result.scalars().all()
```

### Concurrent Operations with gather

```python
import asyncio

async def fetch_user_data(user_id: str):
    """Fetch user data from multiple sources concurrently."""
    # Run all fetches in parallel
    profile, orders, preferences = await asyncio.gather(
        fetch_profile(user_id),
        fetch_orders(user_id),
        fetch_preferences(user_id),
    )

    return {
        "profile": profile,
        "orders": orders,
        "preferences": preferences,
    }

# With error handling
async def fetch_user_data_safe(user_id: str):
    results = await asyncio.gather(
        fetch_profile(user_id),
        fetch_orders(user_id),
        fetch_preferences(user_id),
        return_exceptions=True,  # Don't fail all if one fails
    )

    return {
        "profile": results[0] if not isinstance(results[0], Exception) else None,
        "orders": results[1] if not isinstance(results[1], Exception) else [],
        "preferences": results[2] if not isinstance(results[2], Exception) else {},
    }
```

### Async Context Managers

```python
from contextlib import asynccontextmanager

@asynccontextmanager
async def database_transaction(db: AsyncSession):
    """Async context manager for database transactions."""
    try:
        yield db
        await db.commit()
    except Exception:
        await db.rollback()
        raise

# Usage
async def create_user_with_profile(data: UserCreate):
    async with database_transaction(db) as session:
        user = User(**data.dict())
        session.add(user)
        await session.flush()  # Get user.id

        profile = Profile(user_id=user.id)
        session.add(profile)
        # Commit happens automatically on context exit
```

### Async Generator for Streaming

```python
from fastapi.responses import StreamingResponse
from typing import AsyncGenerator

async def generate_report(query: str) -> AsyncGenerator[str, None]:
    """Stream report data as it's generated."""
    async with httpx.AsyncClient() as client:
        async with client.stream("GET", f"/report?q={query}") as response:
            async for chunk in response.aiter_text():
                yield chunk

@app.get("/report")
async def stream_report(query: str):
    return StreamingResponse(
        generate_report(query),
        media_type="text/plain"
    )
```

### Semaphore for Rate Limiting

```python
import asyncio

# Limit concurrent operations
semaphore = asyncio.Semaphore(10)

async def fetch_with_limit(url: str):
    async with semaphore:
        async with httpx.AsyncClient() as client:
            return await client.get(url)

async def fetch_all_urls(urls: list[str]):
    """Fetch many URLs with concurrency limit."""
    tasks = [fetch_with_limit(url) for url in urls]
    return await asyncio.gather(*tasks)
```

### Background Tasks

```python
from fastapi import BackgroundTasks

async def send_notification(user_id: str, message: str):
    """Async background task."""
    async with httpx.AsyncClient() as client:
        await client.post("/notifications", json={
            "user_id": user_id,
            "message": message,
        })

@app.post("/orders")
async def create_order(
    order: OrderCreate,
    background_tasks: BackgroundTasks,
):
    # Process order
    new_order = await save_order(order)

    # Schedule notification (non-blocking)
    background_tasks.add_task(
        send_notification,
        order.user_id,
        f"Order {new_order.id} confirmed!",
    )

    return new_order
```

## When to Use

- **Database queries**: Always use async drivers (asyncpg, aiosqlite)
- **HTTP requests**: Use httpx or aiohttp
- **File I/O**: Use aiofiles for large files
- **Caching**: Use aioredis for Redis
- **Multiple operations**: Use asyncio.gather for parallelism

## Common Pitfalls

- **Blocking calls**: Don't use `time.sleep()`, use `asyncio.sleep()`
- **Sync in async**: Don't call sync functions that block
- **Missing await**: Forgetting await creates coroutine objects
- **Global state**: Event loop isn't thread-safe

## Related Patterns

- **Dependency Injection**: Async dependencies in FastAPI
- **Connection Pooling**: Reuse database connections
- **Circuit Breakers**: Handle failing external services
