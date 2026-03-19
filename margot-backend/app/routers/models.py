"""Coordinator model catalog API endpoints (Phase 3).

Exposes the curated model catalog to frontends so users can
browse available coordinator models and select one.
"""

from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.services.models import get_model_catalog
from app.services.models.presentation import (
    profile_to_catalog_entry,
    profile_to_detail_entry,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/models", tags=["models"])


@router.get("/coordinator")
async def list_coordinator_models(
    include_experimental: bool = False,
    platform: Optional[str] = None,
):
    """List available coordinator models.

    Query params:
        include_experimental: Include experimental (uncertified) models.
        platform: Optional client platform hint (unused for now).
    """
    catalog = get_model_catalog()
    default_profile = catalog.get_default_profile()
    models = catalog.list_coordinator_models(include_experimental=include_experimental)

    return {
        "default_model": default_profile.model_id,
        "recommended_model": default_profile.model_id,
        "catalog_version": "3.0.0",
        "models": [
            profile_to_catalog_entry(p, default_profile.model_id) for p in models
        ],
    }


@router.get("/coordinator/{model_id:path}")
async def get_coordinator_model(model_id: str):
    """Get detailed info for a specific coordinator model."""
    catalog = get_model_catalog()
    default_profile = catalog.get_default_profile()

    try:
        profile = catalog.resolve(model_id)
    except KeyError:
        return JSONResponse(
            status_code=404,
            content={
                "error": {
                    "code": "model_not_found",
                    "message": f"Model '{model_id}' is not in the coordinator catalog.",
                    "model": model_id,
                }
            },
        )

    return profile_to_detail_entry(profile, default_profile.model_id)
