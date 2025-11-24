---
title: Integration Test Structure
category: testing
language: python
framework: pytest
confidence: 1.0
---

# Integration Test Structure

## Overview

Integration tests verify that multiple components work together correctly. They test real interactions between services, databases, and external systems in a controlled environment.

## Benefits

- **Realistic**: Test actual component interactions
- **Confidence**: Catch integration issues early
- **Coverage**: Test end-to-end flows
- **Documentation**: Show how components work together

## Code Examples

### Test Database Setup

```python
# tests/conftest.py
import pytest
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from app.database import Base
from app.config import TestSettings

@pytest.fixture(scope="session")
def event_loop():
    """Create event loop for async tests."""
    import asyncio
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()

@pytest.fixture(scope="session")
async def test_engine():
    """Create test database engine (session-scoped)."""
    engine = create_async_engine(
        TestSettings().database_url,
        echo=False,
    )

    # Create all tables
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    yield engine

    # Drop all tables
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)

    await engine.dispose()

@pytest.fixture
async def db_session(test_engine):
    """Provide database session with transaction rollback."""
    async with AsyncSession(test_engine) as session:
        async with session.begin():
            yield session
            await session.rollback()
```

### API Integration Tests

```python
# tests/integration/test_api.py
import pytest
from httpx import AsyncClient, ASGITransport
from app.main import app
from app.dependencies import get_db

@pytest.fixture
async def client(db_session):
    """HTTP client with test database."""
    # Override database dependency
    app.dependency_overrides[get_db] = lambda: db_session

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac

    app.dependency_overrides.clear()

@pytest.mark.asyncio
class TestUserAPI:
    """Integration tests for User API."""

    async def test_user_lifecycle(self, client):
        """Test complete user CRUD cycle."""
        # Create
        create_response = await client.post(
            "/api/users",
            json={
                "email": "integration@test.com",
                "username": "integrationuser",
                "password": "securepass123",
            },
        )
        assert create_response.status_code == 201
        user_id = create_response.json()["id"]

        # Read
        get_response = await client.get(f"/api/users/{user_id}")
        assert get_response.status_code == 200
        assert get_response.json()["email"] == "integration@test.com"

        # Update
        update_response = await client.patch(
            f"/api/users/{user_id}",
            json={"username": "updatedname"},
        )
        assert update_response.status_code == 200
        assert update_response.json()["username"] == "updatedname"

        # Delete
        delete_response = await client.delete(f"/api/users/{user_id}")
        assert delete_response.status_code == 204

        # Verify deleted
        verify_response = await client.get(f"/api/users/{user_id}")
        assert verify_response.status_code == 404

    async def test_user_authentication_flow(self, client):
        """Test authentication end-to-end."""
        # Register
        register_response = await client.post(
            "/api/auth/register",
            json={
                "email": "auth@test.com",
                "password": "securepass123",
            },
        )
        assert register_response.status_code == 201

        # Login
        login_response = await client.post(
            "/api/auth/login",
            json={
                "email": "auth@test.com",
                "password": "securepass123",
            },
        )
        assert login_response.status_code == 200
        token = login_response.json()["access_token"]

        # Access protected endpoint
        me_response = await client.get(
            "/api/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert me_response.status_code == 200
        assert me_response.json()["email"] == "auth@test.com"
```

### Database Integration Tests

```python
# tests/integration/test_database.py
import pytest
from sqlalchemy import select
from app.models import User, Post
from app.services import UserService, PostService

@pytest.mark.asyncio
class TestDatabaseOperations:
    """Test database operations with real database."""

    async def test_user_with_posts(self, db_session):
        """Test creating user with related posts."""
        # Create user
        user = User(email="author@test.com", username="author")
        db_session.add(user)
        await db_session.flush()

        # Create posts
        posts = [
            Post(title=f"Post {i}", content=f"Content {i}", author_id=user.id)
            for i in range(3)
        ]
        db_session.add_all(posts)
        await db_session.flush()

        # Query with relationship
        result = await db_session.execute(
            select(User)
            .where(User.id == user.id)
            .options(selectinload(User.posts))
        )
        loaded_user = result.scalar_one()

        assert len(loaded_user.posts) == 3

    async def test_cascade_delete(self, db_session):
        """Test cascade delete removes related records."""
        user = User(email="delete@test.com", username="deleteme")
        db_session.add(user)
        await db_session.flush()

        post = Post(title="Will be deleted", author_id=user.id)
        db_session.add(post)
        await db_session.flush()
        post_id = post.id

        # Delete user
        await db_session.delete(user)
        await db_session.flush()

        # Verify post is gone
        result = await db_session.execute(
            select(Post).where(Post.id == post_id)
        )
        assert result.scalar_one_or_none() is None
```

### Service Integration Tests

```python
# tests/integration/test_services.py
import pytest
from app.services import OrderService, PaymentService, InventoryService

@pytest.mark.asyncio
class TestOrderWorkflow:
    """Test order processing workflow."""

    async def test_complete_order_flow(
        self,
        db_session,
        mock_payment_gateway,  # External service mocked
    ):
        """Test order from creation to fulfillment."""
        # Setup services
        order_service = OrderService(db_session)
        payment_service = PaymentService(mock_payment_gateway)
        inventory_service = InventoryService(db_session)

        # Create product with inventory
        product = await inventory_service.create_product(
            name="Test Product",
            price=29.99,
            stock=10,
        )

        # Create order
        order = await order_service.create_order(
            user_id="test-user",
            items=[{"product_id": product.id, "quantity": 2}],
        )
        assert order.status == "pending"

        # Process payment
        await payment_service.charge(
            order_id=order.id,
            amount=order.total,
        )

        # Verify order updated
        updated_order = await order_service.get_order(order.id)
        assert updated_order.status == "paid"

        # Verify inventory reduced
        updated_product = await inventory_service.get_product(product.id)
        assert updated_product.stock == 8
```

### Test Data Factories

```python
# tests/factories.py
from factory import Factory, Faker, SubFactory
from factory.alchemy import SQLAlchemyModelFactory
from app.models import User, Post

class UserFactory(SQLAlchemyModelFactory):
    class Meta:
        model = User
        sqlalchemy_session = None  # Set in fixture

    email = Faker("email")
    username = Faker("user_name")
    is_active = True

class PostFactory(SQLAlchemyModelFactory):
    class Meta:
        model = Post
        sqlalchemy_session = None

    title = Faker("sentence")
    content = Faker("paragraph")
    author = SubFactory(UserFactory)

# Usage in tests
@pytest.fixture
def user_factory(db_session):
    UserFactory._meta.sqlalchemy_session = db_session
    return UserFactory

async def test_with_factory(user_factory):
    users = user_factory.create_batch(5)
    assert len(users) == 5
```

### Configuration

```python
# tests/conftest.py
import pytest

def pytest_configure(config):
    """Register custom markers."""
    config.addinivalue_line(
        "markers", "integration: mark test as integration test"
    )

# pytest.ini
[tool.pytest.ini_options]
markers = [
    "integration: integration tests (require database)",
    "slow: slow-running tests",
]

# Run only integration tests
# pytest -m integration

# Skip integration tests
# pytest -m "not integration"
```

## When to Use

- **Database operations**: Test ORM with real database
- **API endpoints**: Test full request/response cycle
- **Service interactions**: Multiple services together
- **Authentication flows**: Complete auth cycle

## Common Pitfalls

- **Shared state**: Tests affect each other
- **Slow tests**: Database operations are slow
- **Flaky tests**: External dependencies fail
- **Missing cleanup**: Data persists between tests

## Related Patterns

- **Test Containers**: Docker for dependencies
- **Factory Boy**: Test data generation
- **Transaction rollback**: Isolate test data
