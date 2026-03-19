"""Model-agnostic coordinator types and registry (Phase 1)."""

from .types import (
    ModelProfile,
    CoordinatorRuntimeConfig,
    NormalizedLLMChunk,
    NormalizedLLMResult,
)
from .catalog import ModelCatalog, get_model_catalog
from .profiles import PROFILES

__all__ = [
    "ModelProfile",
    "CoordinatorRuntimeConfig",
    "NormalizedLLMChunk",
    "NormalizedLLMResult",
    "ModelCatalog",
    "get_model_catalog",
    "PROFILES",
]
