"""Pydantic models for file attachments."""
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field
from datetime import datetime


class FileAttachment(BaseModel):
    """A file attachment for a message."""
    id: str
    filename: str
    mime_type: str
    file_size_bytes: int
    preview_text: Optional[str] = None
    text_content: Optional[str] = None  # Full content for LLM context


class FileUploadResponse(BaseModel):
    """Response model for file upload."""
    id: str
    filename: str
    original_filename: str
    mime_type: str
    file_size_bytes: int
    text_content: Optional[str] = None
    preview_text: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
    processing_status: str = "completed"
    created_at: datetime


class FileListResponse(BaseModel):
    """Response model for listing files."""
    files: List[FileUploadResponse]
    total: int


class FileValidationError(BaseModel):
    """Model for file validation errors."""
    filename: str
    error: str
