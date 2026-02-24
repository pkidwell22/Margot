"""Recording REST endpoints for Teach Margot."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from app.services.browser_control.recording_service import (
    service_cancel_recording,
    service_get_status,
    service_save_recording,
    service_start_recording,
    service_stop_recording,
)
from app.services.browser_control import teach_telemetry

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/recording", tags=["recording"])


# ── Request / response models ──────────────────────────────────────────


class StartRecordingRequest(BaseModel):
    user_id: str
    flow_name: str = "easy_apply"
    skill_name: str = ""
    target_url: Optional[str] = None


class SaveRecordingRequest(BaseModel):
    user_id: str
    session_id: Optional[str] = None
    steps: List[Dict[str, Any]]
    anchors: List[str] = Field(default_factory=list)
    checkpoints: Optional[List[Dict[str, Any]]] = None
    flow_name: Optional[str] = None
    skill_name: Optional[str] = None
    scope: str = "page"
    dry_run_before_submit: bool = False
    priority: int = 999
    order: int = 999


# ── Endpoints ──────────────────────────────────────────────────────────


@router.post("/start")
async def start_recording(body: StartRecordingRequest) -> Dict[str, Any]:
    """Start a recording session.

    Returns session_id on success, or error details on failure.
    """
    result = await service_start_recording(
        flow_name=body.flow_name,
        skill_name=body.skill_name,
        target_url=body.target_url,
        user_id=body.user_id,
    )
    if result.get("success"):
        teach_telemetry.recording_started(
            session_id=result.get("session_id", ""),
            flow_name=body.flow_name,
            skill_name=body.skill_name or None,
            start_url=body.target_url,
        )
    return result


@router.post("/stop")
async def stop_recording(
    user_id: Optional[str] = Query(default=None),
) -> Dict[str, Any]:
    """Stop recording and return events + built steps.

    Does NOT save to skill file — caller should use /save for that.
    """
    result = await service_stop_recording(user_id=user_id)
    if result.get("success"):
        teach_telemetry.recording_stopped(
            session_id=result.get("session_id", ""),
            event_count=result.get("raw_event_count", 0),
            steps_built=len(result.get("steps", [])),
            duration_s=result.get("metadata", {}).get("duration_seconds", 0),
        )
    return result


@router.post("/save")
async def save_recording(body: SaveRecordingRequest) -> Dict[str, Any]:
    """Save recorded steps to the skill file."""
    result = await service_save_recording(
        session_id=body.session_id,
        steps=body.steps,
        anchors=body.anchors,
        flow_name=body.flow_name,
        skill_name=body.skill_name,
        checkpoints=body.checkpoints,
        scope=body.scope,
        dry_run_before_submit=body.dry_run_before_submit,
        priority=body.priority,
        order=body.order,
        user_id=body.user_id,
    )
    if result.get("success"):
        teach_telemetry.recording_saved(
            session_id=body.session_id or "",
            flow_name=result.get("flow_name", body.flow_name or ""),
            version=result.get("version", 1),
            checkpoint_count=len(body.checkpoints or []),
        )
    return result


@router.post("/cancel")
async def cancel_recording(
    user_id: Optional[str] = Query(default=None),
) -> Dict[str, Any]:
    """Cancel active recording and discard events."""
    result = await service_cancel_recording(user_id=user_id)
    if result.get("success"):
        teach_telemetry.recording_cancelled(
            session_id=result.get("session_id", ""),
            events_discarded=result.get("events_discarded", 0),
        )
    return result


@router.get("/status")
async def recording_status() -> Dict[str, Any]:
    """Get current recording status."""
    return await service_get_status()
