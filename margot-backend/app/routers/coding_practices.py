"""API endpoints for coding practices RAG system."""
from fastapi import APIRouter, Depends, HTTPException, Query
from typing import Optional, List
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.coding_practice import (
    PracticeCategory,
    CodingPracticeCreate,
    CodingPracticeResponse,
    CodingPracticeUpdate,
    PracticeSearchRequest,
    PracticeSearchResponse
)
from app.services.coding_rag import CodingRAGSystem
from app.database import get_db

router = APIRouter(prefix="/coding-practices", tags=["coding-practices"])
rag_system = CodingRAGSystem()


@router.post("/", response_model=CodingPracticeResponse, status_code=201)
async def create_practice(
    practice: CodingPracticeCreate,
    db: AsyncSession = Depends(get_db)
):
    """
    Create a new coding practice.

    - **user_id**: Optional. If None, creates a global practice
    - **category**: Practice category (e.g., react_patterns, fastapi_patterns)
    - **title**: Short descriptive title
    - **content**: Full practice content (will be embedded)
    - **language**: Optional programming language
    - **framework**: Optional framework
    - **confidence**: Quality score 0.0-1.0 (default 1.0)
    """
    practice_id = await rag_system.upsert_practice(db, practice)
    result = await rag_system.get_practice(db, practice_id)

    if not result:
        raise HTTPException(500, "Failed to create practice")

    return result


@router.post("/search", response_model=PracticeSearchResponse)
async def search_practices(
    request: PracticeSearchRequest,
    db: AsyncSession = Depends(get_db)
):
    """
    Search for relevant coding practices using semantic similarity.

    Uses vector similarity search combined with filters:
    - **query**: Natural language search query
    - **category**: Optional category filter
    - **language**: Optional language filter
    - **framework**: Optional framework filter
    - **user_id**: Optional user scope
    - **include_global**: Include global practices (default True)
    - **min_confidence**: Minimum confidence threshold (default 0.5)
    - **top_k**: Number of results to return (default 5, max 20)
    """
    return await rag_system.retrieve(db, request)


@router.get("/", response_model=List[CodingPracticeResponse])
async def list_practices(
    user_id: Optional[str] = Query(None, description="Filter by user ID"),
    category: Optional[PracticeCategory] = Query(None, description="Filter by category"),
    limit: int = Query(100, ge=1, le=500, description="Max results"),
    offset: int = Query(0, ge=0, description="Pagination offset"),
    db: AsyncSession = Depends(get_db)
):
    """
    List all coding practices with optional filtering.

    Returns practices sorted by confidence and usage count.
    """
    return await rag_system.get_all_practices(
        db,
        user_id=user_id,
        category=category,
        limit=limit,
        offset=offset
    )


@router.get("/{practice_id}", response_model=CodingPracticeResponse)
async def get_practice(
    practice_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get a specific coding practice by ID."""
    result = await rag_system.get_practice(db, practice_id)

    if not result:
        raise HTTPException(404, "Practice not found")

    return result


@router.patch("/{practice_id}", response_model=CodingPracticeResponse)
async def update_practice(
    practice_id: UUID,
    updates: CodingPracticeUpdate,
    user_id: Optional[str] = Query(None, description="User ID for authorization"),
    db: AsyncSession = Depends(get_db)
):
    """
    Update a coding practice.

    If user_id is provided, authorization check is performed.
    Users can update their own practices and global practices.
    """
    success = await rag_system.update_practice(db, practice_id, updates, user_id)

    if not success:
        raise HTTPException(404, "Practice not found or unauthorized")

    result = await rag_system.get_practice(db, practice_id)
    return result


@router.delete("/{practice_id}", status_code=204)
async def delete_practice(
    practice_id: UUID,
    user_id: Optional[str] = Query(None, description="User ID for authorization"),
    db: AsyncSession = Depends(get_db)
):
    """
    Delete a coding practice.

    If user_id is provided, authorization check is performed.
    """
    success = await rag_system.delete_practice(db, practice_id, user_id)

    if not success:
        raise HTTPException(404, "Practice not found or unauthorized")


@router.post("/{practice_id}/feedback", status_code=204)
async def record_practice_feedback(
    practice_id: UUID,
    success: bool = Query(..., description="Whether the practice led to successful code"),
    db: AsyncSession = Depends(get_db)
):
    """
    Record whether a practice led to successful code generation.

    This updates the practice's usage_count and success_rate metrics.
    """
    # Verify practice exists
    practice = await rag_system.get_practice(db, practice_id)
    if not practice:
        raise HTTPException(404, "Practice not found")

    await rag_system.update_practice_metrics(db, practice_id, success)


@router.get("/categories/list", response_model=List[str])
async def list_categories():
    """List all available practice categories."""
    return [category.value for category in PracticeCategory]
