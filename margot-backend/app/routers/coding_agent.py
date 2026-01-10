"""API endpoints for Freya coding subagent."""
from fastapi import APIRouter, Depends, HTTPException
from typing import List

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.coding_task import CodingTaskRequest, CodingTaskResponse
from app.services.coding_agent import get_coding_agent
from app.database import get_db

router = APIRouter(prefix="/coding-agent", tags=["coding-agent"])


@router.post("/execute", response_model=CodingTaskResponse)
async def execute_coding_task(
    request: CodingTaskRequest,
    db: AsyncSession = Depends(get_db)
):
    """
    Execute a coding task with the Freya coding subagent.

    The agent will:
    1. Retrieve relevant best practices from RAG
    2. Plan the implementation approach
    3. Use tools to read/write code via Desktop Commander
    4. Generate tests if requested
    5. Return results with reasoning trace

    **Request Body**:
    - **task**: High-level description of the coding task (min 10 chars)
    - **user_id**: User identifier for personalization
    - **context**: Optional additional context (file paths, requirements)
    - **max_iterations**: Max ReAct loop iterations (1-30, default 20)
    - **include_tests**: Whether to generate tests (default true)
    - **language**: Target programming language (optional)
    - **framework**: Target framework (optional)

    **Response**:
    - **task_id**: Unique identifier for this execution
    - **status**: completed, failed, or partial
    - **iterations**: Number of ReAct iterations used
    - **files_modified**: List of modified file paths
    - **files_created**: List of created file paths
    - **tests_generated**: List of generated test file paths
    - **summary**: Human-readable summary of what was done
    - **reasoning_trace**: List of reasoning steps (from <think> blocks)
    - **practices_used**: IDs of best practices used from RAG
    - **execution_time_ms**: Total execution time in milliseconds
    - **token_usage**: Prompt and completion token counts
    - **error**: Error message if status is failed/partial
    """
    try:
        agent = get_coding_agent()
        return await agent.execute_coding_task(db, request)
    except Exception as e:
        raise HTTPException(500, f"Coding task failed: {str(e)}")


@router.get("/tools", response_model=List[dict])
async def list_available_tools():
    """
    List tools available to the coding agent.

    Returns the tool definitions that Freya can use during task execution:
    - read_file: Read file contents
    - write_file: Create/modify files
    - list_directory: List directory contents
    - search_files: Search for files/patterns
    - execute_command: Run shell commands
    """
    agent = get_coding_agent()
    return agent.tools


@router.get("/health")
async def coding_agent_health():
    """
    Check coding agent health and configuration.

    Returns model info and RAG system status.
    """
    agent = get_coding_agent()
    return {
        "status": "healthy",
        "model": agent.MODEL,
        "temperature": agent.TEMPERATURE,
        "max_tokens": agent.MAX_TOKENS,
        "tools_available": len(agent.tools),
        "rag_enabled": True
    }
