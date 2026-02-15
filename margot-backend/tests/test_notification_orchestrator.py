"""Unit tests for NotificationOrchestrator dispatch branching."""

import json
import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.notification_orchestrator import (
    NotificationOrchestrator,
    _dispatch_counters,
)


@pytest.fixture(autouse=True)
def reset_counters():
    """Reset dispatch counters before each test."""
    for key in _dispatch_counters:
        _dispatch_counters[key] = 0
    yield


@pytest.fixture
def orchestrator():
    """Fresh orchestrator instance (bypass singleton)."""
    return NotificationOrchestrator()


@pytest.fixture
def mock_db_session():
    """Mock get_db_session for all DB operations.

    Routes different queries to appropriate return values so that
    _upsert_event, _insert_legacy_queue, _next_attempt_no, etc.
    all get the types they expect.
    """
    default_event_id = uuid.uuid4()
    default_legacy_id = uuid.uuid4()

    async def smart_execute(query, params=None):
        sql = str(query)
        result = MagicMock()
        if "COALESCE(MAX(attempt_no)" in sql:
            result.fetchone.return_value = (1,)
        elif "INSERT INTO notification_events" in sql:
            result.fetchone.return_value = (default_event_id, datetime.now(timezone.utc))
        elif "INSERT INTO notification_queue" in sql:
            result.fetchone.return_value = (default_legacy_id,)
        elif "INSERT INTO notification_delivery_attempts" in sql:
            result.rowcount = 1
            result.fetchone.return_value = None
        elif "UPDATE" in sql:
            result.rowcount = 1
            result.fetchone.return_value = None
        else:
            result.fetchone.return_value = (default_event_id, datetime.now(timezone.utc))
        return result

    mock_db = AsyncMock()
    mock_db.execute = smart_execute

    mock_ctx = AsyncMock()
    mock_ctx.__aenter__ = AsyncMock(return_value=mock_db)
    mock_ctx.__aexit__ = AsyncMock(return_value=False)

    return mock_ctx, mock_db


def _patch_db(mock_ctx):
    return patch(
        "app.services.notification_orchestrator.get_db_session",
        return_value=mock_ctx,
    )


@pytest.mark.asyncio
async def test_ws_only_dispatch(orchestrator, mock_db_session):
    """When WS is connected and priority is normal, only WS should be used."""
    mock_ctx, mock_db = mock_db_session

    mock_service = MagicMock()
    mock_service.has_active_connection.return_value = True
    mock_service.broadcast_to_user = AsyncMock(return_value=1)

    with (
        _patch_db(mock_ctx),
        patch("app.services.notification_orchestrator.settings") as mock_settings,
        patch(
            "app.services.notification_service.NotificationService.get_instance",
            return_value=mock_service,
        ),
    ):
        mock_settings.dual_send_critical_enabled = False

        result = await orchestrator.dispatch(
            user_id="test-user",
            title="Test",
            body="Hello",
            event_type="immediate",
            priority="normal",
        )

    assert result.ws_sent is True
    assert result.apns_sent is False
    assert _dispatch_counters["total"] == 1
    assert _dispatch_counters["ws_accepted"] == 1


@pytest.mark.asyncio
async def test_apns_only_dispatch(orchestrator, mock_db_session):
    """When WS is not connected, APNs should be used."""
    mock_ctx, mock_db = mock_db_session

    mock_service = MagicMock()
    mock_service.has_active_connection.return_value = False

    mock_apns_result = MagicMock()
    mock_apns_result.result = MagicMock()
    mock_apns_result.result.value = "accepted"
    mock_apns_result.apns_id = "abc-123"
    mock_apns_result.status_code = 200
    mock_apns_result.reason = None
    mock_apns_result.device_token_id = str(uuid.uuid4())

    with (
        _patch_db(mock_ctx),
        patch("app.services.notification_orchestrator.settings") as mock_settings,
        patch(
            "app.services.notification_service.NotificationService.get_instance",
            return_value=mock_service,
        ),
        patch(
            "app.services.apns_service.ApnsService.get_instance",
        ) as mock_apns_class,
    ):
        mock_settings.dual_send_critical_enabled = False
        mock_apns_instance = MagicMock()
        mock_apns_class.return_value = mock_apns_instance

        # Import the enum for comparison
        from app.services.apns_service import ApnsResult

        mock_apns_result.result = ApnsResult.ACCEPTED
        mock_apns_instance.send_to_user = AsyncMock(return_value=[mock_apns_result])

        result = await orchestrator.dispatch(
            user_id="test-user",
            title="Test",
            body="Hello",
            event_type="immediate",
            priority="normal",
        )

    assert result.ws_sent is False
    assert result.apns_sent is True
    assert _dispatch_counters["apns_accepted"] == 1


@pytest.mark.asyncio
async def test_dual_send_critical(orchestrator, mock_db_session):
    """When dual_send_critical_enabled and priority is critical, both channels used."""
    mock_ctx, mock_db = mock_db_session

    mock_service = MagicMock()
    mock_service.has_active_connection.return_value = True
    mock_service.broadcast_to_user = AsyncMock(return_value=1)

    from app.services.apns_service import ApnsResult

    mock_apns_result = MagicMock()
    mock_apns_result.result = ApnsResult.ACCEPTED
    mock_apns_result.apns_id = "def-456"
    mock_apns_result.status_code = 200
    mock_apns_result.reason = None
    mock_apns_result.device_token_id = str(uuid.uuid4())

    with (
        _patch_db(mock_ctx),
        patch("app.services.notification_orchestrator.settings") as mock_settings,
        patch(
            "app.services.notification_service.NotificationService.get_instance",
            return_value=mock_service,
        ),
        patch(
            "app.services.apns_service.ApnsService.get_instance",
        ) as mock_apns_class,
    ):
        mock_settings.dual_send_critical_enabled = True
        mock_apns_instance = MagicMock()
        mock_apns_class.return_value = mock_apns_instance
        mock_apns_instance.send_to_user = AsyncMock(return_value=[mock_apns_result])

        result = await orchestrator.dispatch(
            user_id="test-user",
            title="Critical Alert",
            body="Important!",
            event_type="immediate",
            priority="critical",
        )

    assert result.ws_sent is True
    assert result.apns_sent is True
    assert _dispatch_counters["ws_accepted"] == 1
    assert _dispatch_counters["apns_accepted"] == 1


@pytest.mark.asyncio
async def test_deduped_event(orchestrator, mock_db_session):
    """When event is deduped (is_new=False), counter should increment."""
    mock_ctx, mock_db = mock_db_session

    # Make _upsert_event return is_new=False on second call
    event_id = str(uuid.uuid4())
    created_at = datetime.now(timezone.utc)

    # First call: returns row (is_new=True)
    # Second call: conflict, returns None then fetches existing
    call_count = [0]

    async def mock_execute(query, params=None):
        call_count[0] += 1
        result = MagicMock()
        # The upsert INSERT RETURNING call
        if "INSERT INTO notification_events" in str(query):
            if call_count[0] <= 2:
                # First dispatch: new event
                result.fetchone.return_value = (uuid.UUID(event_id), created_at)
            else:
                # Second dispatch: conflict (dedupe hit)
                result.fetchone.return_value = None
        elif "SELECT id, created_at" in str(query):
            result.fetchone.return_value = (uuid.UUID(event_id), created_at)
        elif "INSERT INTO notification_queue" in str(query):
            result.fetchone.return_value = (uuid.uuid4(),)
        elif "SELECT id FROM notification_queue" in str(query):
            result.fetchone.return_value = (uuid.uuid4(),)
        elif "UPDATE notification_queue" in str(query):
            result.rowcount = 1
        elif "UPDATE notification_delivery_attempts" in str(query):
            result.rowcount = 1
        elif "INSERT INTO notification_delivery_attempts" in str(query):
            result.rowcount = 1
        else:
            result.fetchone.return_value = None
        return result

    mock_db.execute = mock_execute

    mock_service = MagicMock()
    mock_service.has_active_connection.return_value = True
    mock_service.broadcast_to_user = AsyncMock(return_value=1)

    with (
        _patch_db(mock_ctx),
        patch("app.services.notification_orchestrator.settings") as mock_settings,
        patch(
            "app.services.notification_service.NotificationService.get_instance",
            return_value=mock_service,
        ),
    ):
        mock_settings.dual_send_critical_enabled = False

        # First dispatch
        await orchestrator.dispatch(
            user_id="test-user",
            title="Test",
            body="Hello",
            event_type="reminder",
            priority="normal",
            dedupe_key="reminder:abc",
        )

        # Second dispatch with same dedupe_key
        await orchestrator.dispatch(
            user_id="test-user",
            title="Test",
            body="Hello",
            event_type="reminder",
            priority="normal",
            dedupe_key="reminder:abc",
        )

    assert _dispatch_counters["total"] == 2
    assert _dispatch_counters["deduped"] == 1  # Second dispatch was deduped
