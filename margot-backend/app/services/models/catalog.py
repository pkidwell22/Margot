"""Model profile registry and resolver (AGNOSTIC-102).

Provides in-memory O(1) model lookup, default resolution,
and runtime config construction for the coordinator.
"""

from __future__ import annotations

import logging
from typing import Optional

from app.config import settings
from .profiles import PROFILES
from .types import CoordinatorRuntimeConfig, ModelProfile

logger = logging.getLogger(__name__)


class ModelCatalog:
    """In-memory model profile registry with O(1) lookup."""

    def __init__(self, profiles: dict[str, ModelProfile] | None = None):
        self._profiles: dict[str, ModelProfile] = dict(profiles or PROFILES)

    def resolve(self, model_id: str) -> ModelProfile:
        """Resolve a model ID to its profile.

        Raises:
            KeyError: If model_id is not in the registry.
        """
        return self._profiles[model_id]

    def resolve_or_default(self, model_id: str | None) -> ModelProfile:
        """Resolve model_id to profile with fallback chain.

        Fallback chain when model_id is None or unknown:
          1. Try settings.coordinator_default_model (if non-empty)
          2. Fall back to settings.coordinator_model (legacy field, always populated)
          3. If neither resolves to a known profile, raise RuntimeError

        This makes the empty-string default of coordinator_default_model safe:
        it simply defers to the legacy field.
        """
        if model_id and model_id in self._profiles:
            return self._profiles[model_id]

        # Fallback chain
        default_id = self._resolve_default_model_id()
        if model_id is not None:
            logger.warning(
                f"[MODEL_CATALOG] Unknown model '{model_id}', "
                f"falling back to default '{default_id}'"
            )
        return self._profiles[default_id]

    def get_default_profile(self) -> ModelProfile:
        """Return the profile for the configured default coordinator model."""
        default_id = self._resolve_default_model_id()
        return self._profiles[default_id]

    def list_coordinator_models(
        self, include_experimental: bool | None = None
    ) -> list[ModelProfile]:
        """Return models eligible for coordinator use, filtered by tier.

        Excludes 'unsupported' always. Excludes 'experimental' unless
        include_experimental is True. When include_experimental is None
        (default), defers to settings.coordinator_allow_experimental.
        """
        if include_experimental is None:
            include_experimental = settings.coordinator_allow_experimental

        result = []
        for profile in self._profiles.values():
            if profile.tier == "unsupported":
                continue
            if profile.tier == "experimental" and not include_experimental:
                continue
            result.append(profile)
        return result

    def build_runtime_config(
        self,
        requested_model: str | None,
        reasoning_enabled: bool = False,
        reasoning_level: str | None = None,
    ) -> CoordinatorRuntimeConfig:
        """Build a CoordinatorRuntimeConfig from a model request.

        Phase 1 invariants:
        - allow_fallbacks = False
        - fallback_mode = "off"
        - scheduled_task_policy = "default_certified"
        """
        profile = self.resolve_or_default(requested_model)

        # Gate reasoning on profile capability
        effective_reasoning = (
            reasoning_enabled and profile.supports_reasoning_toggle
        )

        # Gate reasoning level on profile capability
        effective_level = "default"
        if (
            reasoning_level
            and reasoning_level != "default"
            and profile.supports_reasoning_levels
        ):
            effective_level = reasoning_level

        # Memory extraction model: dedicated if configured, else resolved default
        extraction_model = (
            settings.memory_extraction_model
            if settings.memory_extraction_model
            else self._resolve_default_model_id()
        )

        return CoordinatorRuntimeConfig(
            requested_model=requested_model or profile.model_id,
            selected_profile=profile,
            effective_chat_model=profile.model_id,
            effective_memory_extraction_model=extraction_model,
            reasoning_enabled=effective_reasoning,
            reasoning_level=effective_level,
            allow_fallbacks=False,
            fallback_mode="off",
            scheduled_task_policy="default_certified",
        )

    def _resolve_default_model_id(self) -> str:
        """Resolve the default coordinator model ID from settings.

        Fallback chain:
          1. settings.coordinator_default_model (if non-empty and known)
          2. settings.coordinator_model (legacy, always populated)
          3. RuntimeError if neither is in registry
        """
        # Try new setting first
        if settings.coordinator_default_model:
            candidate = settings.coordinator_default_model
            if candidate in self._profiles:
                return candidate
            logger.warning(
                f"[MODEL_CATALOG] coordinator_default_model='{candidate}' "
                f"not in registry, falling back to coordinator_model"
            )

        # Legacy setting
        legacy = settings.coordinator_model
        if legacy in self._profiles:
            return legacy

        raise RuntimeError(
            f"Neither coordinator_default_model ('{settings.coordinator_default_model}') "
            f"nor coordinator_model ('{legacy}') found in model registry. "
            f"Available: {list(self._profiles.keys())}"
        )


# --- Singleton ---

_catalog_instance: Optional[ModelCatalog] = None


def get_model_catalog() -> ModelCatalog:
    """Get the shared ModelCatalog instance."""
    global _catalog_instance
    if _catalog_instance is None:
        _catalog_instance = ModelCatalog()
        logger.info(
            f"[MODEL_CATALOG] Initialized with {len(PROFILES)} profiles"
        )
    return _catalog_instance
