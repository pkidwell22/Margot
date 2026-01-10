---
title: Async Test Patterns
category: testing
language: python
framework: pytest
confidence: 1.0
---

# Async Test Patterns

## Overview

Testing async code requires special handling. pytest-asyncio provides the infrastructure to write and run async tests efficiently with FastAPI and SQLAlchemy.

## Benefits

- **Native async**: Test async functions directly
- **Realistic testing**: Match production async behavior
- **Integration ready**: Test async database operations
- **Performance**: Run async tests concurrently

## Code Examples

### Basic Async Tests

```python
# Install: pip install pytest-asyncio
import pytest

# Mark individual tests
@pytest.mark.asyncio
async def test_async_function():
    result = await async_fetch_data()
    assert result is not None

# Or mark entire module
pytestmark = pytest.mark.asyncio

async def test_user_creation():
    user = await create_user("test@example.com")
    assert user.email == "test@example.com"
```

### Async Fixtures

```python
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from app.database import Base

@pytest.fixture
async def async_engine():
    """Create async test database engine."""
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        echo=False,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    yield engine

    await engine.dispose()

@pytest.fixture
async def db_session(async_engine):
    """Provide async database session."""
    async_session_maker = async_sessionmaker(
        async_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )

    async with async_session_maker() as session:
        yield session
        await session.rollback()

@pytest.fixture
async def sample_user(db_session):
    """Create sample user asynchronously."""
    user = User(email="test@example.com", username="testuser")
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user
```

### Testing FastAPI Endpoints

```python
import pytest
from httpx import AsyncClient, ASGITransport
from app.main import app

@pytest.fixture
async def client():
    """Async HTTP client for testing FastAPI."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac

@pytest.mark.asyncio
async def test_get_users(client):
    response = await client.get("/api/users")

    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)

@pytest.mark.asyncio
async def test_create_user(client):
    response = await client.post(
        "/api/users",
        json={
            "email": "new@example.com",
            "username": "newuser",
            "password": "secret123",
        },
    )

    assert response.status_code == 201
    data = response.json()
    assert data["email"] == "new@example.com"

@pytest.mark.asyncio
async def test_authenticated_endpoint(client, auth_token):
    response = await client.get(
        "/api/me",
        headers={"Authorization": f"Bearer {auth_token}"},
    )

    assert response.status_code == 200
```

### Testing Async Services

```python
import pytest
from unittest.mock import AsyncMock, patch

@pytest.mark.asyncio
async def test_user_service_with_db(db_session):
    """Test service with real database."""
    service = UserService(db_session)

    user = await service.create_user(
        email="test@example.com",
        username="testuser",
    )

    assert user.id is not None
    assert user.email == "test@example.com"

    # Verify persisted
    fetched = await service.get_user(user.id)
    assert fetched.email == user.email

@pytest.mark.asyncio
async def test_service_with_mocked_dependency():
    """Test service with mocked external dependency."""
    mock_email_service = AsyncMock()
    mock_email_service.send_welcome.return_value = True

    service = UserService(email_service=mock_email_service)
    await service.create_user_and_notify("test@example.com")

    mock_email_service.send_welcome.assert_called_once_with("test@example.com")
```

### Async Context Managers in Tests

```python
@pytest.mark.asyncio
async def test_transaction_rollback(db_session):
    """Test transaction behavior."""
    async with db_session.begin_nested():
        user = User(email="test@example.com")
        db_session.add(user)
        await db_session.flush()

        assert user.id is not None
        raise Exception("Rollback!")  # Simulated error

    # User should not exist after rollback
    result = await db_session.execute(
        select(User).where(User.email == "test@example.com")
    )
    assert result.scalar_one_or_none() is None
```

### Timeout Testing

```python
import asyncio
import pytest

@pytest.mark.asyncio
async def test_operation_timeout():
    """Test that slow operations timeout properly."""
    with pytest.raises(asyncio.TimeoutError):
        async with asyncio.timeout(0.1):
            await slow_operation()  # Takes > 0.1s

@pytest.mark.asyncio
async def test_fast_operation_completes():
    """Test that fast operations complete within timeout."""
    async with asyncio.timeout(1.0):
        result = await fast_operation()
        assert result == "success"
```

### Concurrent Test Execution

```python
import pytest
import asyncio

@pytest.mark.asyncio
async def test_concurrent_requests(client):
    """Test handling multiple concurrent requests."""
    tasks = [
        client.get("/api/users")
        for _ in range(10)
    ]

    responses = await asyncio.gather(*tasks)

    for response in responses:
        assert response.status_code == 200
```

### Configuration

```python
# pyproject.toml
[tool.pytest.ini_options]
asyncio_mode = "auto"  # Auto-detect async tests
asyncio_default_fixture_loop_scope = "function"

# Or per-test control with markers
# pytest.mark.asyncio(loop_scope="session")
```

## When to Use

- **FastAPI endpoints**: Test HTTP handlers
- **Database operations**: Test async SQLAlchemy
- **External APIs**: Test async HTTP clients
- **Background tasks**: Test async workers

## Common Pitfalls

- **Missing markers**: Forget `@pytest.mark.asyncio`
- **Fixture scope**: Session-scoped async fixtures need care
- **Event loop**: Don't mix sync and async in same test
- **Resource cleanup**: Always close async resources

## Related Patterns

- **pytest-asyncio**: Core async testing
- **httpx**: Async HTTP client for testing
- **aiosqlite**: Async SQLite for fast tests
