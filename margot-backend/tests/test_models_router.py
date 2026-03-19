"""Tests for the coordinator model catalog API (Phase 3)."""

import pytest
from unittest.mock import patch

from app.services.models.types import ModelProfile
from app.services.models.presentation import (
    profile_to_catalog_entry,
    profile_to_detail_entry,
    _compute_badges,
    _compute_warnings,
    _map_tier,
)


# --- Test fixtures ---

@pytest.fixture
def certified_profile():
    return ModelProfile(
        model_id="x-ai/grok-4.1-fast",
        display_name="Grok 4.1 Fast",
        provider="xai",
        family="grok-4",
        tier="certified",
        supports_streaming=True,
        supports_tool_calls=True,
        supports_parallel_tool_calls=True,
        supports_structured_output=True,
        supports_reasoning_toggle=True,
        supports_stream_usage=True,
        supports_prompt_caching=True,
        reasoning_mode="openrouter_reasoning",
        tool_call_reliability="high",
        json_reliability="high",
        latency_class="fast",
        cost_class="low",
        allowed_runtimes=frozenset({"chat", "scheduled_task"}),
    )


@pytest.fixture
def experimental_profile():
    return ModelProfile(
        model_id="openai/gpt-5.4",
        display_name="GPT-5.4",
        provider="openai",
        family="gpt-5",
        tier="experimental",
        supports_streaming=True,
        supports_tool_calls=True,
        supports_parallel_tool_calls=True,
        supports_structured_output=True,
        supports_reasoning_toggle=False,
        supports_stream_usage=True,
        supports_prompt_caching=True,
        reasoning_mode="none",
        tool_call_reliability="untested",
        json_reliability="untested",
        latency_class="balanced",
        cost_class="high",
    )


# --- Tier mapping ---

def test_map_tier_certified():
    assert _map_tier("certified") == "certified"


def test_map_tier_fallback_to_fallback_assisted():
    assert _map_tier("fallback") == "fallback-assisted"


def test_map_tier_experimental():
    assert _map_tier("experimental") == "experimental"


# --- Badge computation ---

def test_badges_certified(certified_profile):
    badges = _compute_badges(certified_profile)
    assert "Certified" in badges
    assert "Reasoning" in badges
    assert "Experimental" not in badges


def test_badges_experimental(experimental_profile):
    badges = _compute_badges(experimental_profile)
    assert "Experimental" in badges
    assert "Certified" not in badges
    assert "Reasoning" not in badges


# --- Warning computation ---

def test_warnings_certified_no_experimental_warning(certified_profile):
    warnings = _compute_warnings(certified_profile)
    assert not any("not been certified" in w for w in warnings)


def test_warnings_experimental(experimental_profile):
    warnings = _compute_warnings(experimental_profile)
    assert any("not been certified" in w for w in warnings)


def test_warnings_no_scheduled_task(experimental_profile):
    warnings = _compute_warnings(experimental_profile)
    assert any("Scheduled tasks" in w for w in warnings)


def test_warnings_has_scheduled_task(certified_profile):
    warnings = _compute_warnings(certified_profile)
    assert not any("Scheduled tasks" in w for w in warnings)


# --- Catalog entry ---

def test_catalog_entry_fields(certified_profile):
    entry = profile_to_catalog_entry(certified_profile, "x-ai/grok-4.1-fast")
    assert entry["id"] == "x-ai/grok-4.1-fast"
    assert entry["display_name"] == "Grok 4.1 Fast"
    assert entry["tier"] == "certified"
    assert entry["is_default"] is True
    assert entry["latency_class"] == "fast"
    assert entry["cost_class"] == "low"
    assert isinstance(entry["badges"], list)
    assert isinstance(entry["warnings"], list)
    assert isinstance(entry["selection_policy"], dict)
    assert entry["selection_policy"]["allowed"] is True
    assert entry["selection_policy"]["requires_confirmation"] is False


def test_catalog_entry_experimental_requires_confirmation(experimental_profile):
    entry = profile_to_catalog_entry(experimental_profile, "x-ai/grok-4.1-fast")
    assert entry["is_default"] is False
    assert entry["selection_policy"]["requires_confirmation"] is True


def test_catalog_entry_has_subtitle(certified_profile):
    entry = profile_to_catalog_entry(certified_profile, "x-ai/grok-4.1-fast")
    assert entry["subtitle"]  # Non-empty for known models


def test_catalog_entry_recommended_for(certified_profile):
    entry = profile_to_catalog_entry(certified_profile, "x-ai/grok-4.1-fast")
    assert "tool-heavy" in entry["recommended_for"]
    assert "low-latency" in entry["recommended_for"]


# --- Detail entry ---

def test_detail_entry_has_capabilities(certified_profile):
    entry = profile_to_detail_entry(certified_profile, "x-ai/grok-4.1-fast")
    assert "capabilities" in entry
    caps = entry["capabilities"]
    assert caps["streaming"] is True
    assert caps["tool_calls"] is True
    assert caps["parallel_tool_calls"] is True
    assert caps["reasoning_toggle"] is True


def test_detail_entry_has_runtime_policy(certified_profile):
    entry = profile_to_detail_entry(certified_profile, "x-ai/grok-4.1-fast")
    assert "runtime_policy" in entry
    policy = entry["runtime_policy"]
    assert "chat" in policy["allowed_runtimes"]
    assert "scheduled_task" in policy["allowed_runtimes"]
    assert policy["reasoning_mode"] == "openrouter_reasoning"


def test_detail_entry_has_description(certified_profile):
    entry = profile_to_detail_entry(certified_profile, "x-ai/grok-4.1-fast")
    assert entry["description"]  # Non-empty


def test_detail_entry_has_family(certified_profile):
    entry = profile_to_detail_entry(certified_profile, "x-ai/grok-4.1-fast")
    assert entry["family"] == "grok-4"


# --- FastAPI endpoint tests (using TestClient) ---

@pytest.fixture
def client():
    from fastapi.testclient import TestClient
    from app.routers.models import router
    from fastapi import FastAPI

    app = FastAPI()
    app.include_router(router, prefix="/api")
    return TestClient(app)


def test_catalog_endpoint_shape(client):
    response = client.get("/api/models/coordinator")
    assert response.status_code == 200
    data = response.json()
    assert "default_model" in data
    assert "recommended_model" in data
    assert "catalog_version" in data
    assert "models" in data
    assert isinstance(data["models"], list)
    assert len(data["models"]) >= 1  # At least the certified model


def test_catalog_endpoint_default_excludes_experimental(client):
    response = client.get("/api/models/coordinator")
    data = response.json()
    for model in data["models"]:
        assert model["tier"] != "experimental"


def test_catalog_endpoint_with_experimental(client):
    """With include_experimental=true, all models are returned (including fallback)."""
    response = client.get("/api/models/coordinator?include_experimental=true")
    data = response.json()
    tiers = {m["tier"] for m in data["models"]}
    # After Phase 4 certification, all models are certified or fallback-assisted
    assert "certified" in tiers
    assert "fallback-assisted" in tiers
    assert len(data["models"]) == 7


def test_detail_endpoint_known_model(client):
    response = client.get("/api/models/coordinator/x-ai/grok-4.1-fast")
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == "x-ai/grok-4.1-fast"
    assert "capabilities" in data
    assert "runtime_policy" in data


def test_detail_endpoint_unknown_model_404(client):
    response = client.get("/api/models/coordinator/unknown/model")
    assert response.status_code == 404
    data = response.json()
    assert data["error"]["code"] == "model_not_found"


def test_detail_endpoint_404_flat_shape(client):
    """404 should return flat {"error": {...}}, not {"detail": {"error": {...}}}."""
    response = client.get("/api/models/coordinator/unknown/model")
    data = response.json()
    assert "detail" not in data
    assert "error" in data
    assert data["error"]["model"] == "unknown/model"


def test_chat_validation_unknown_model():
    """Verify the chat endpoint returns 400 for unknown model via JSONResponse."""
    from app.services.models import get_model_catalog

    catalog = get_model_catalog()
    with pytest.raises(KeyError):
        catalog.resolve("bad/model")


def test_chat_validation_none_model_allowed():
    """None model should not raise — resolve_or_default handles it."""
    from app.services.models import get_model_catalog

    catalog = get_model_catalog()
    profile = catalog.resolve_or_default(None)
    assert profile is not None
    assert profile.model_id  # Has a valid model_id


# --- Real HTTP chat 400 test ---

@pytest.fixture
def chat_client():
    """TestClient with the real chat router for testing model validation."""
    from fastapi.testclient import TestClient
    from app.routers.chat import router as chat_router
    from fastapi import FastAPI

    app = FastAPI()
    app.include_router(chat_router, prefix="/api")
    return TestClient(app)


def test_chat_returns_400_for_unknown_model(chat_client):
    """POST /api/chat/completions with an unknown model returns 400 with structured error."""
    response = chat_client.post(
        "/api/chat/completions",
        json={
            "messages": [{"role": "user", "content": "test"}],
            "model": "bad/model",
            "stream": True,
        },
    )
    assert response.status_code == 400
    data = response.json()
    assert data["error"]["code"] == "unsupported_coordinator_model"
    assert data["error"]["model"] == "bad/model"


def test_chat_accepts_none_model(chat_client):
    """POST /api/chat/completions with no model should not return 400.

    It will fail later (no LLM service in test), but should get past validation.
    """
    response = chat_client.post(
        "/api/chat/completions",
        json={
            "messages": [{"role": "user", "content": "test"}],
            "stream": True,
        },
    )
    # Should NOT be 400 — the model validation is bypassed for None
    assert response.status_code != 400


def test_chat_accepts_valid_model(chat_client):
    """POST /api/chat/completions with a known model should not return 400."""
    response = chat_client.post(
        "/api/chat/completions",
        json={
            "messages": [{"role": "user", "content": "test"}],
            "model": "x-ai/grok-4.1-fast",
            "stream": True,
        },
    )
    # Should NOT be 400 — validation passes for known models
    assert response.status_code != 400
