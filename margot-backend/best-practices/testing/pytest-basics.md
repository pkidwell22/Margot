---
title: pytest Basics
category: testing
language: python
framework: pytest
confidence: 1.0
---

# pytest Basics

## Overview

pytest is Python's most popular testing framework. It provides simple syntax, powerful fixtures, and excellent plugin ecosystem for writing maintainable tests.

## Benefits

- **Simple Syntax**: Plain assert statements
- **Fixtures**: Reusable test setup/teardown
- **Parametrization**: Run same test with different data
- **Plugins**: Extensive ecosystem (pytest-asyncio, pytest-cov, etc.)

## Code Examples

### Basic Test Structure

```python
# tests/test_user_service.py
import pytest
from app.services.user_service import UserService
from app.models import User

class TestUserService:
    """Test class for UserService."""

    def test_create_user_success(self):
        """Test successful user creation."""
        service = UserService()
        user = service.create_user(
            email="test@example.com",
            username="testuser",
        )

        assert user.email == "test@example.com"
        assert user.username == "testuser"
        assert user.id is not None

    def test_create_user_invalid_email(self):
        """Test user creation with invalid email."""
        service = UserService()

        with pytest.raises(ValueError, match="Invalid email"):
            service.create_user(
                email="not-an-email",
                username="testuser",
            )

    def test_get_user_not_found(self):
        """Test getting non-existent user returns None."""
        service = UserService()
        user = service.get_user("non-existent-id")

        assert user is None
```

### Fixtures

```python
# tests/conftest.py
import pytest
from app.database import get_test_db
from app.models import User

@pytest.fixture
def db_session():
    """Provide clean database session for each test."""
    session = get_test_db()
    yield session
    session.rollback()
    session.close()

@pytest.fixture
def sample_user(db_session):
    """Create a sample user for testing."""
    user = User(
        email="test@example.com",
        username="testuser",
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    return user

@pytest.fixture
def user_service(db_session):
    """Provide UserService with test database."""
    return UserService(db_session)

# Usage in tests
def test_get_user(user_service, sample_user):
    user = user_service.get_user(sample_user.id)
    assert user.email == "test@example.com"
```

### Parametrized Tests

```python
import pytest

@pytest.mark.parametrize("email,is_valid", [
    ("test@example.com", True),
    ("user@domain.org", True),
    ("invalid", False),
    ("@nodomain.com", False),
    ("no@tld", False),
    ("", False),
])
def test_email_validation(email, is_valid):
    """Test email validation with multiple cases."""
    result = validate_email(email)
    assert result == is_valid

@pytest.mark.parametrize("input,expected", [
    (0, 1),
    (1, 1),
    (5, 120),
    (10, 3628800),
])
def test_factorial(input, expected):
    assert factorial(input) == expected
```

### Exception Testing

```python
import pytest

def test_divide_by_zero():
    """Test that division by zero raises error."""
    with pytest.raises(ZeroDivisionError):
        divide(10, 0)

def test_invalid_input_message():
    """Test exception message content."""
    with pytest.raises(ValueError) as exc_info:
        process_data(None)

    assert "cannot be None" in str(exc_info.value)

def test_multiple_exceptions():
    """Test that function raises one of expected exceptions."""
    with pytest.raises((TypeError, ValueError)):
        process_input("invalid")
```

### Markers

```python
import pytest

@pytest.mark.slow
def test_large_data_processing():
    """Slow test - skip with pytest -m 'not slow'."""
    result = process_large_dataset()
    assert len(result) > 1000

@pytest.mark.skip(reason="Feature not implemented yet")
def test_future_feature():
    pass

@pytest.mark.skipif(
    sys.platform == "win32",
    reason="Unix-only feature"
)
def test_unix_permissions():
    pass

@pytest.mark.xfail(reason="Known bug #123")
def test_known_issue():
    # Expected to fail until bug is fixed
    assert buggy_function() == "correct"
```

### Test Organization

```
tests/
├── conftest.py           # Shared fixtures
├── unit/                 # Unit tests
│   ├── test_models.py
│   ├── test_services.py
│   └── test_utils.py
├── integration/          # Integration tests
│   ├── test_api.py
│   └── test_database.py
└── e2e/                  # End-to-end tests
    └── test_workflows.py
```

```python
# pytest.ini or pyproject.toml
[tool.pytest.ini_options]
testpaths = ["tests"]
python_files = ["test_*.py"]
python_functions = ["test_*"]
markers = [
    "slow: marks tests as slow",
    "integration: marks integration tests",
]
addopts = "-v --tb=short"
```

## When to Use

- **Unit tests**: Isolated function/method testing
- **Integration tests**: Multiple components together
- **Regression tests**: Prevent bug recurrence
- **TDD**: Write tests before implementation

## Common Pitfalls

- **Shared state**: Tests should be independent
- **Missing assertions**: Always assert something
- **Flaky tests**: Avoid timing-dependent tests
- **Over-mocking**: Test real behavior when possible

## Related Patterns

- **Fixtures**: Reusable test setup
- **Mocking**: Isolate units under test
- **Coverage**: pytest-cov for coverage reports
