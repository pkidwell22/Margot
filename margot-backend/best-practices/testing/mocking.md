---
title: Mocking Strategies
category: testing
language: python
framework: pytest
confidence: 1.0
---

# Mocking Strategies

## Overview

Mocking allows you to replace real dependencies with controlled substitutes during testing. This isolates units under test and makes tests faster, more reliable, and independent of external systems.

## Benefits

- **Isolation**: Test units independently
- **Speed**: No slow external calls
- **Reliability**: No flaky network tests
- **Control**: Test edge cases and errors

## Code Examples

### Basic Mocking with patch

```python
from unittest.mock import patch, MagicMock
import pytest

def test_with_patched_function():
    """Patch a function at its usage location."""
    with patch("app.services.user_service.send_email") as mock_send:
        mock_send.return_value = True

        service = UserService()
        result = service.create_user_with_notification("test@example.com")

        assert result is not None
        mock_send.assert_called_once_with(
            to="test@example.com",
            subject="Welcome!",
        )

# As decorator
@patch("app.services.user_service.send_email")
def test_with_decorator(mock_send):
    mock_send.return_value = True
    # ... test code
```

### Async Mocking

```python
from unittest.mock import AsyncMock, patch
import pytest

@pytest.mark.asyncio
async def test_async_external_call():
    """Mock async functions."""
    with patch("app.services.api_client.fetch_data", new_callable=AsyncMock) as mock_fetch:
        mock_fetch.return_value = {"status": "ok", "data": [1, 2, 3]}

        result = await process_external_data()

        assert result["count"] == 3
        mock_fetch.assert_awaited_once()

@pytest.mark.asyncio
async def test_async_service():
    """Mock async method on class."""
    mock_client = AsyncMock()
    mock_client.get_user.return_value = User(id="123", name="Test")

    service = UserService(api_client=mock_client)
    user = await service.fetch_user("123")

    assert user.name == "Test"
    mock_client.get_user.assert_awaited_once_with("123")
```

### pytest-mock Fixtures

```python
# Install: pip install pytest-mock

def test_with_mocker(mocker):
    """Use mocker fixture for cleaner mocking."""
    mock_db = mocker.patch("app.database.get_connection")
    mock_db.return_value.execute.return_value = [{"id": 1, "name": "Test"}]

    result = get_all_users()

    assert len(result) == 1
    mock_db.assert_called_once()

def test_spy(mocker):
    """Spy on real function without replacing it."""
    spy = mocker.spy(user_service, "validate_email")

    user_service.create_user("test@example.com")

    spy.assert_called_once_with("test@example.com")
    # Real function was called, just observed
```

### Mock Return Values and Side Effects

```python
from unittest.mock import MagicMock, call

def test_multiple_return_values():
    """Return different values on subsequent calls."""
    mock_api = MagicMock()
    mock_api.get_token.side_effect = ["token1", "token2", "token3"]

    assert mock_api.get_token() == "token1"
    assert mock_api.get_token() == "token2"
    assert mock_api.get_token() == "token3"

def test_side_effect_exception():
    """Mock raising exceptions."""
    mock_db = MagicMock()
    mock_db.connect.side_effect = ConnectionError("Database unavailable")

    with pytest.raises(ConnectionError):
        service = DatabaseService(mock_db)
        service.get_data()

def test_side_effect_function():
    """Custom logic for mock."""
    def validate_side_effect(email):
        if "@" not in email:
            raise ValueError("Invalid email")
        return True

    mock_validator = MagicMock(side_effect=validate_side_effect)

    assert mock_validator("test@example.com") is True
    with pytest.raises(ValueError):
        mock_validator("invalid")
```

### Verifying Call Arguments

```python
from unittest.mock import MagicMock, call, ANY

def test_call_verification():
    mock_logger = MagicMock()

    process_data([1, 2, 3], logger=mock_logger)

    # Exact call
    mock_logger.info.assert_called_with("Processing 3 items")

    # Any of calls
    mock_logger.info.assert_any_call("Starting processing")

    # Call count
    assert mock_logger.info.call_count == 3

    # All calls
    mock_logger.info.assert_has_calls([
        call("Starting processing"),
        call("Processing 3 items"),
        call("Done"),
    ])

    # Partial matching with ANY
    mock_logger.debug.assert_called_with(
        "Item details",
        data=ANY,
        timestamp=ANY,
    )
```

### Mocking Context Managers

```python
from unittest.mock import MagicMock, patch

def test_mocked_context_manager():
    """Mock a context manager."""
    mock_file = MagicMock()
    mock_file.read.return_value = "file contents"
    mock_file.__enter__.return_value = mock_file
    mock_file.__exit__.return_value = False

    with patch("builtins.open", return_value=mock_file):
        result = read_config_file("config.json")

    assert result == "file contents"

# Simpler with mock_open
from unittest.mock import mock_open

def test_with_mock_open():
    m = mock_open(read_data='{"key": "value"}')
    with patch("builtins.open", m):
        result = load_json_config("config.json")

    assert result["key"] == "value"
```

### Property Mocking

```python
from unittest.mock import PropertyMock, patch

def test_mocked_property():
    """Mock a class property."""
    with patch.object(
        User,
        "is_premium",
        new_callable=PropertyMock,
        return_value=True,
    ):
        user = User(id="123")
        assert user.is_premium is True
```

### Fixtures for Common Mocks

```python
# conftest.py
import pytest
from unittest.mock import AsyncMock, MagicMock

@pytest.fixture
def mock_http_client():
    """Reusable HTTP client mock."""
    client = AsyncMock()
    client.get.return_value = MagicMock(
        status_code=200,
        json=MagicMock(return_value={"data": "test"}),
    )
    return client

@pytest.fixture
def mock_db_session():
    """Reusable database session mock."""
    session = AsyncMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    return session

# Usage
@pytest.mark.asyncio
async def test_service(mock_http_client, mock_db_session):
    service = DataService(mock_http_client, mock_db_session)
    await service.sync_data()

    mock_http_client.get.assert_awaited_once()
    mock_db_session.commit.assert_awaited_once()
```

## When to Use

- **External APIs**: Mock HTTP clients
- **Databases**: Mock for unit tests (use real for integration)
- **Time-based**: Mock datetime.now()
- **Randomness**: Mock random functions

## Common Pitfalls

- **Over-mocking**: Test real code when possible
- **Wrong path**: Patch where it's used, not where it's defined
- **Missing async**: Use AsyncMock for async functions
- **Brittle tests**: Tests break when implementation changes

## Related Patterns

- **Dependency Injection**: Pass mocks as dependencies
- **Test Doubles**: Stubs, spies, fakes
- **Integration Tests**: Use real dependencies
