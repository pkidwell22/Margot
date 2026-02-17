"""Pydantic models for coding practices RAG system."""
from pydantic import BaseModel, ConfigDict, Field, field_validator
from typing import Optional, Dict, Any, List
from uuid import UUID
from datetime import datetime
from enum import Enum


class PracticeCategory(str, Enum):
    """Categories for organizing coding best practices."""

    # Architecture & Design
    SOFTWARE_ENGINEERING = "software_engineering"
    ARCHITECTURE = "architecture"
    DESIGN_PATTERNS = "design_patterns"

    # Frontend
    FRONTEND_DESIGN = "frontend_design"
    REACT_PATTERNS = "react_patterns"
    TAILWIND_DESIGN = "tailwind_design"
    ACCESSIBILITY = "accessibility"

    # Backend
    BACKEND_PATTERNS = "backend_patterns"
    FASTAPI_PATTERNS = "fastapi_patterns"
    ASYNC_PATTERNS = "async_patterns"
    DATABASE_PATTERNS = "database_patterns"

    # Quality
    TESTING = "testing"
    SECURITY = "security"
    PERFORMANCE = "performance"
    ERROR_HANDLING = "error_handling"

    # Tools
    GIT_WORKFLOW = "git_workflow"
    CI_CD = "ci_cd"


class CodingPracticeCreate(BaseModel):
    """Request model for creating a coding practice."""

    user_id: Optional[str] = None  # None = global practice
    category: PracticeCategory
    title: str = Field(..., min_length=1, max_length=200)
    content: str = Field(..., min_length=10)
    language: Optional[str] = Field(None, max_length=50)
    framework: Optional[str] = Field(None, max_length=50)
    confidence: float = Field(1.0, ge=0.0, le=1.0)
    metadata: Optional[Dict[str, Any]] = None

    @field_validator('language', 'framework', mode='before')
    @classmethod
    def lowercase_tech(cls, v):
        """Normalize language/framework to lowercase."""
        return v.lower() if v else v


class CodingPracticeResponse(BaseModel):
    """Response model for a coding practice."""

    id: UUID
    user_id: Optional[str]
    category: PracticeCategory
    title: str
    content: str
    language: Optional[str]
    framework: Optional[str]
    confidence: float
    usage_count: int
    success_rate: float
    metadata: Optional[Dict[str, Any]]
    similarity: Optional[float] = None  # For search results
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class CodingPracticeUpdate(BaseModel):
    """Request model for updating a coding practice."""

    title: Optional[str] = Field(None, min_length=1, max_length=200)
    content: Optional[str] = Field(None, min_length=10)
    confidence: Optional[float] = Field(None, ge=0.0, le=1.0)
    metadata: Optional[Dict[str, Any]] = None


class PracticeSearchRequest(BaseModel):
    """Request model for searching practices."""

    query: str = Field(..., min_length=1)
    category: Optional[PracticeCategory] = None
    language: Optional[str] = None
    framework: Optional[str] = None
    user_id: Optional[str] = None
    include_global: bool = True
    min_confidence: float = Field(0.5, ge=0.0, le=1.0)
    top_k: int = Field(5, ge=1, le=20)


class PracticeSearchResponse(BaseModel):
    """Response model for practice search."""

    practices: List[CodingPracticeResponse]
    total_count: int
    query: str
