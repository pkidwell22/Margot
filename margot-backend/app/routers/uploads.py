"""API routes for file upload management."""
import logging
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Optional, List
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete

from app.database import get_db
from app.services.file_processor import FileProcessor, FileValidator, file_processor
from app.models.file_attachment import FileUploadResponse, FileListResponse

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/files", tags=["files"])


# In-memory storage for file metadata (simple approach - files expire in 24 hours)
# In production, this would be stored in the database
_file_storage: dict[str, dict] = {}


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
        "expires_at": datetime.now(timezone.utc) + timedelta(hours=24),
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

    for file in files:
        try:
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
                "expires_at": datetime.now(timezone.utc) + timedelta(hours=24),
            }

            results.append(response)
            logger.info(f"[FILE_UPLOAD] User {user_id} uploaded {filename} ({file_size} bytes)")

        except HTTPException as e:
            errors.append({"filename": file.filename, "error": e.detail})
            logger.warning(f"[FILE_UPLOAD] Failed: {file.filename} - {e.detail}")
        except Exception as e:
            errors.append({"filename": file.filename, "error": str(e)})
            logger.error(f"[FILE_UPLOAD] Error: {file.filename} - {e}")

    if errors and not results:
        raise HTTPException(
            status_code=400,
            detail={"message": "All files failed to upload", "errors": errors}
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
    now = datetime.now(timezone.utc)
    files = []

    for file_id, data in list(_file_storage.items()):
        # Check expiration
        if data.get("expires_at") and data["expires_at"] < now:
            del _file_storage[file_id]
            continue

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
    data = _file_storage.get(file_id)

    if not data:
        raise HTTPException(status_code=404, detail="File not found")

    if data.get("user_id") != user_id:
        raise HTTPException(status_code=403, detail="Access denied")

    # Check expiration
    now = datetime.now(timezone.utc)
    if data.get("expires_at") and data["expires_at"] < now:
        del _file_storage[file_id]
        raise HTTPException(status_code=404, detail="File expired")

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
    now = datetime.now(timezone.utc)
    expired_count = 0

    for file_id, data in list(_file_storage.items()):
        if data.get("expires_at") and data["expires_at"] < now:
            del _file_storage[file_id]
            expired_count += 1

    # Schedule disk cleanup in background
    background_tasks.add_task(processor.cleanup_expired_files, hours)

    logger.info(f"[FILE_CLEANUP] Cleared {expired_count} expired entries from memory")

    return {
        "status": "cleanup_started",
        "memory_entries_cleared": expired_count,
        "message": f"Disk cleanup running in background for files older than {hours} hours"
    }
