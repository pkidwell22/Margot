from datetime import datetime, timedelta, timezone

import pytest

from app.config import settings
from app.routers import light_research, specialized_research, uploads
from app.services.light_research.models_v2 import ResearchPhase
from app.models.research import SpecializedResearchState


class _DummyFileProcessor:
    def __init__(self):
        self.deleted_paths = []

    async def delete_file(self, file_path):
        self.deleted_paths.append(str(file_path))


@pytest.fixture(autouse=True)
def clear_registries():
    light_research.active_research.clear()
    specialized_research.active_research.clear()
    uploads._file_storage.clear()
    yield
    light_research.active_research.clear()
    specialized_research.active_research.clear()
    uploads._file_storage.clear()


def test_light_research_prune_expired_keeps_active(monkeypatch):
    monkeypatch.setattr(settings, "runtime_registry_ttl_hours", 1)
    now = datetime.utcnow()

    light_research.active_research.update(
        {
            "old_complete": {
                "state": ResearchPhase.COMPLETE.value,
                "started_at": now - timedelta(hours=3),
                "completed_at": now - timedelta(hours=2),
            },
            "old_failed": {
                "state": ResearchPhase.FAILED.value,
                "started_at": now - timedelta(hours=4),
                "completed_at": now - timedelta(hours=2),
            },
            "recent_complete": {
                "state": ResearchPhase.COMPLETE.value,
                "started_at": now - timedelta(minutes=20),
                "completed_at": now - timedelta(minutes=10),
            },
            "running": {
                "state": ResearchPhase.PLANNING.value,
                "started_at": now - timedelta(hours=5),
                "completed_at": None,
            },
        }
    )

    removed = light_research.prune_expired_entries(now=now)

    assert removed == 2
    assert "recent_complete" in light_research.active_research
    assert "running" in light_research.active_research


def test_light_research_enforce_max_eviction_order(monkeypatch):
    monkeypatch.setattr(settings, "runtime_registry_max_entries", 2)
    now = datetime.utcnow()

    light_research.active_research.update(
        {
            "running": {
                "state": ResearchPhase.RESEARCHING.value,
                "started_at": now - timedelta(hours=3),
            },
            "old_terminal": {
                "state": ResearchPhase.COMPLETE.value,
                "started_at": now - timedelta(hours=4),
                "completed_at": now - timedelta(hours=2),
            },
            "newer_terminal": {
                "state": ResearchPhase.FAILED.value,
                "started_at": now - timedelta(hours=2),
                "completed_at": now - timedelta(hours=1),
            },
        }
    )

    removed = light_research.enforce_max_entries()

    assert removed == 1
    assert "running" in light_research.active_research
    assert "old_terminal" not in light_research.active_research


def test_specialized_research_enforce_max_preserves_running(monkeypatch):
    monkeypatch.setattr(settings, "runtime_registry_max_entries", 2)
    now = datetime.utcnow()

    specialized_research.active_research.update(
        {
            "running": {
                "state": SpecializedResearchState.EXPLORING.value,
                "started_at": now - timedelta(hours=1),
            },
            "completed_old": {
                "state": SpecializedResearchState.COMPLETE.value,
                "started_at": now - timedelta(hours=4),
                "completed_at": now - timedelta(hours=3),
            },
            "error_new": {
                "state": SpecializedResearchState.ERROR.value,
                "started_at": now - timedelta(hours=2),
                "completed_at": now - timedelta(hours=1),
            },
        }
    )

    removed = specialized_research.enforce_max_entries()

    assert removed == 1
    assert "running" in specialized_research.active_research
    assert "completed_old" not in specialized_research.active_research


@pytest.mark.asyncio
async def test_uploads_prune_expired_entries(tmp_path):
    now = datetime.now(timezone.utc)
    processor = _DummyFileProcessor()

    expired_file = tmp_path / "expired.txt"
    active_file = tmp_path / "active.txt"
    expired_file.write_text("expired")
    active_file.write_text("active")

    uploads._file_storage.update(
        {
            "expired": {
                "response": {"created_at": now - timedelta(hours=2)},
                "file_path": str(expired_file),
                "expires_at": now - timedelta(minutes=1),
            },
            "active": {
                "response": {"created_at": now - timedelta(minutes=30)},
                "file_path": str(active_file),
                "expires_at": now + timedelta(hours=1),
            },
        }
    )

    removed = await uploads.prune_expired_entries(processor=processor, now=now)

    assert removed == 1
    assert "expired" not in uploads._file_storage
    assert "active" in uploads._file_storage


@pytest.mark.asyncio
async def test_uploads_enforce_max_entries_removes_oldest(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "upload_registry_max_entries", 2)
    now = datetime.now(timezone.utc)
    processor = _DummyFileProcessor()

    oldest_file = tmp_path / "oldest.txt"
    middle_file = tmp_path / "middle.txt"
    newest_file = tmp_path / "newest.txt"
    oldest_file.write_text("oldest")
    middle_file.write_text("middle")
    newest_file.write_text("newest")

    uploads._file_storage.update(
        {
            "oldest": {
                "response": {"created_at": now - timedelta(hours=3)},
                "file_path": str(oldest_file),
                "expires_at": now + timedelta(hours=3),
            },
            "middle": {
                "response": {"created_at": now - timedelta(hours=2)},
                "file_path": str(middle_file),
                "expires_at": now + timedelta(hours=3),
            },
            "newest": {
                "response": {"created_at": now - timedelta(hours=1)},
                "file_path": str(newest_file),
                "expires_at": now + timedelta(hours=3),
            },
        }
    )

    removed = await uploads.enforce_max_entries(processor=processor)

    assert removed == 1
    assert "oldest" not in uploads._file_storage
    assert len(uploads._file_storage) == 2
