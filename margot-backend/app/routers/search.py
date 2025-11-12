"""Search endpoints - DEPRECATED"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter(prefix="/search", tags=["search"])


class SearchRequest(BaseModel):
    """Web search request"""
    query: str
    num_results: int = 10


@router.post("/web")
async def search_web(request: SearchRequest):
    """
    DEPRECATED: Use /api/chat/completions instead
    
    This endpoint bypasses the coordinator and cannot route to Desktop Commander.
    All requests should go through the chat endpoint for proper tool routing.
    """
    raise HTTPException(
        status_code=410,  # Gone
        detail={
            "error": "This endpoint is deprecated",
            "message": "Please use POST /api/chat/completions for all queries",
            "reason": "Direct search bypasses coordinator logic and Desktop Commander routing",
            "migration": {
                "old": "POST /api/search/web with {query: '...'}",
                "new": "POST /api/chat/completions with {messages: [{role: 'user', content: '...'}]}"
            }
        }
    )
