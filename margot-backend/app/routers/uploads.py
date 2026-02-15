"""API routes for file upload management."""

import logging
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Optional, List
import uuid

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    UploadFile,
    File,
    BackgroundTasks,
)
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete

from app.database import get_db
from app.services.file_processor import FileProcessor, FileValidator, file_processor
from app.models.file_attachment import FileUploadResponse, FileListResponse
from app.config import settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/files", tags=["files"])


# In-memory storage for file metadata (simple approach - files expire in 24 hours)
# In production, this would be stored in the database
_file_storage: dict[str, dict] = {}


def _safe_datetime(value: Optional[datetime]) -> datetime:
    if isinstance(value, datetime):
        return value
    return datetime.now(timezone.utc)


def _entry_created_at(entry: dict) -> datetime:
    response = entry.get("response") or {}
    created_at = response.get("created_at") if isinstance(response, dict) else None
    return _safe_datetime(created_at)


def _entry_expires_at(entry: dict) -> datetime:
    expires_at = entry.get("expires_at")
    return _safe_datetime(expires_at)


async def prune_expired_entries(
    processor: FileProcessor,
    now: Optional[datetime] = None,
) -> int:
    now = now or datetime.now(timezone.utc)
    expired_ids = [
        file_id
        for file_id, entry in _file_storage.items()
        if _entry_expires_at(entry) < now
    ]

    for file_id in expired_ids:
        entry = _file_storage.pop(file_id, None)
        if not entry:
            continue
        file_path = Path(entry.get("file_path", ""))
        if file_path.exists():
            await processor.delete_file(file_path)

    return len(expired_ids)


async def enforce_max_entries(
    processor: FileProcessor,
    reserve_slots: int = 0,
) -> int:
    max_entries = max(1, settings.upload_registry_max_entries)
    target_size = max(max_entries - max(0, reserve_slots), 0)
    removed = 0

    while len(_file_storage) > target_size:
        oldest_file_id, oldest_entry = min(
            _file_storage.items(),
            key=lambda item: _entry_created_at(item[1]),
        )
        _file_storage.pop(oldest_file_id, None)
        removed += 1

        file_path = Path(oldest_entry.get("file_path", ""))
        if file_path.exists():
            await processor.delete_file(file_path)

    return removed


async def _run_upload_registry_maintenance(
    context: str,
    processor: FileProcessor,
    reserve_slots: int = 0,
) -> None:
    expired_removed = await prune_expired_entries(processor=processor)
    max_removed = await enforce_max_entries(
        processor=processor,
        reserve_slots=reserve_slots,
    )

    if expired_removed or max_removed:
        logger.info(
            "[UPLOAD_REGISTRY_PRUNE] context=%s expired_removed=%s max_removed=%s size=%s",
            context,
            expired_removed,
            max_removed,
            len(_file_storage),
        )


def get_file_processor() -> FileProcessor:
    """Dependency for FileProcessor."""
    return file_processor


@router.post("/upload", response_model=FileUploadResponse)
async def upload_file(
    file: UploadFile = File(...),
    user_id: str = Query(..., description="User ID"),
    conversation_id: Optional[str] = Query(None, description="Conversation ID"),
    processor: FileProcessor = Depends(get_file_processor),
):
    """
    Upload a file for use in conversation.

    Features:
    - Validates file type and size
    - Extracts text content from various formats
    - Returns file metadata and preview

    Supported file types:
    - Text: .txt, .md, .json, .csv
    - Code: .py, .js, .ts, .tsx, .jsx
    - Documents: .pdf
    - Images: .png, .jpg, .jpeg, .gif, .webp
    - Archives: .zip
    """
    await _run_upload_registry_maintenance(
        context="upload",
        processor=processor,
        reserve_slots=1,
    )
    if len(_file_storage) >= max(1, settings.upload_registry_max_entries):
        raise HTTPException(
            status_code=503,
            detail="Upload capacity reached. Please retry shortly.",
        )

    # Get file info
    filename = file.filename or "unnamed"

    # Read file content to get size
    content = await file.read()
    file_size = len(content)
    await file.seek(0)  # Reset for saving

    # Validate file
    FileValidator.validate_file(filename, file.content_type, file_size)

    # Get proper MIME type
    mime_type = FileValidator.get_mime_type(filename, file.content_type)

    # Save file
    file_id, file_path = await processor.save_file(file, user_id)

    # Extract content
    extracted = await processor.extract_content(file_path, mime_type)

    # Create response
    response = FileUploadResponse(
        id=file_id,
        filename=Path(filename).name,
        original_filename=filename,
        mime_type=mime_type,
        file_size_bytes=file_size,
        text_content=extracted.get("text_content"),
        preview_text=extracted.get("preview_text"),
        metadata=extracted.get("metadata", {}),
        processing_status="completed",
        created_at=datetime.now(timezone.utc),
    )

    # Store metadata in memory
    _file_storage[file_id] = {
        "response": response.model_dump(),
        "file_path": str(file_path),
        "user_id": user_id,
        "conversation_id": conversation_id,
        "expires_at": datetime.now(timezone.utc)
        + timedelta(hours=max(1, settings.upload_registry_ttl_hours)),
    }

    logger.info(f"[FILE_UPLOAD] User {user_id} uploaded {filename} ({file_size} bytes)")

    return response


@router.post("/upload/batch", response_model=List[FileUploadResponse])
async def upload_files(
    files: List[UploadFile] = File(...),
    user_id: str = Query(..., description="User ID"),
    conversation_id: Optional[str] = Query(None, description="Conversation ID"),
    processor: FileProcessor = Depends(get_file_processor),
):
    """
    Upload multiple files at once.

    Returns list of uploaded file responses.
    Files that fail validation are skipped with errors logged.
    """
    results = []
    errors = []

    await _run_upload_registry_maintenance(
        context="batch_upload_start",
        processor=processor,
    )

    for file in files:
        try:
            await _run_upload_registry_maintenance(
                context="batch_upload_item",
                processor=processor,
                reserve_slots=1,
            )
            if len(_file_storage) >= max(1, settings.upload_registry_max_entries):
                raise HTTPException(
                    status_code=503,
                    detail="Upload capacity reached. Please retry shortly.",
                )

            filename = file.filename or "unnamed"

            # Read file content to get size
            content = await file.read()
            file_size = len(content)
            await file.seek(0)

            # Validate file
            FileValidator.validate_file(filename, file.content_type, file_size)

            # Get proper MIME type
            mime_type = FileValidator.get_mime_type(filename, file.content_type)

            # Save file
            file_id, file_path = await processor.save_file(file, user_id)

            # Extract content
            extracted = await processor.extract_content(file_path, mime_type)

            # Create response
            response = FileUploadResponse(
                id=file_id,
                filename=Path(filename).name,
                original_filename=filename,
                mime_type=mime_type,
                file_size_bytes=file_size,
                text_content=extracted.get("text_content"),
                preview_text=extracted.get("preview_text"),
                metadata=extracted.get("metadata", {}),
                processing_status="completed",
                created_at=datetime.now(timezone.utc),
            )

            # Store metadata
            _file_storage[file_id] = {
                "response": response.model_dump(),
                "file_path": str(file_path),
                "user_id": user_id,
                "conversation_id": conversation_id,
                "expires_at": datetime.now(timezone.utc)
                + timedelta(hours=max(1, settings.upload_registry_ttl_hours)),
            }

            results.append(response)
            logger.info(
                f"[FILE_UPLOAD] User {user_id} uploaded {filename} ({file_size} bytes)"
            )

        except HTTPException as e:
            errors.append({"filename": file.filename, "error": e.detail})
            logger.warning(f"[FILE_UPLOAD] Failed: {file.filename} - {e.detail}")
        except Exception as e:
            errors.append({"filename": file.filename, "error": str(e)})
            logger.error(f"[FILE_UPLOAD] Error: {file.filename} - {e}")

    if errors and not results:
        raise HTTPException(
            status_code=400,
            detail={"message": "All files failed to upload", "errors": errors},
        )

    return results


@router.get("", response_model=FileListResponse)
async def list_files(
    user_id: str = Query(..., description="User ID"),
    conversation_id: Optional[str] = Query(None, description="Filter by conversation"),
):
    """
    List uploaded files for a user.

    Optionally filter by conversation_id.
    """
    await _run_upload_registry_maintenance(context="list", processor=file_processor)

    files = []

    for _, data in list(_file_storage.items()):
        # Check user
        if data.get("user_id") != user_id:
            continue

        # Check conversation filter
        if conversation_id and data.get("conversation_id") != conversation_id:
            continue

        files.append(FileUploadResponse(**data["response"]))

    return FileListResponse(files=files, total=len(files))


@router.get("/{file_id}", response_model=FileUploadResponse)
async def get_file(
    file_id: str,
    user_id: str = Query(..., description="User ID"),
):
    """Get details of a specific uploaded file."""
    await _run_upload_registry_maintenance(context="get", processor=file_processor)

    data = _file_storage.get(file_id)

    if not data:
        raise HTTPException(status_code=404, detail="File not found")

    if data.get("user_id") != user_id:
        raise HTTPException(status_code=403, detail="Access denied")

    return FileUploadResponse(**data["response"])


@router.delete("/{file_id}")
async def delete_file(
    file_id: str,
    user_id: str = Query(..., description="User ID"),
    processor: FileProcessor = Depends(get_file_processor),
):
    """Delete an uploaded file."""
    data = _file_storage.get(file_id)

    if not data:
        raise HTTPException(status_code=404, detail="File not found")

    if data.get("user_id") != user_id:
        raise HTTPException(status_code=403, detail="Access denied")

    # Delete from disk
    file_path = Path(data.get("file_path", ""))
    if file_path.exists():
        await processor.delete_file(file_path)

    # Remove from storage
    del _file_storage[file_id]

    logger.info(f"[FILE_DELETE] User {user_id} deleted file {file_id}")

    return {"status": "deleted", "file_id": file_id}


@router.post("/cleanup")
async def cleanup_files(
    background_tasks: BackgroundTasks,
    hours: int = Query(24, ge=1, le=168, description="Delete files older than N hours"),
    processor: FileProcessor = Depends(get_file_processor),
):
    """
    Trigger cleanup of expired files.

    This endpoint:
    1. Deletes files older than specified hours from disk
    2. Removes expired entries from memory storage

    Runs in background for quick response.
    """
    # Clean memory storage immediately
    expired_count = await prune_expired_entries(processor=processor)
    max_pruned_count = await enforce_max_entries(processor=processor)

    # Schedule disk cleanup in background
    background_tasks.add_task(processor.cleanup_expired_files, hours)

    logger.info(
        "[UPLOAD_REGISTRY_PRUNE] context=cleanup expired_removed=%s max_removed=%s size=%s",
        expired_count,
        max_pruned_count,
        len(_file_storage),
    )

    return {
        "status": "cleanup_started",
        "memory_entries_cleared": expired_count,
        "max_entries_cleared": max_pruned_count,
        "message": f"Disk cleanup running in background for files older than {hours} hours",
    }
