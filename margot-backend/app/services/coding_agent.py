"""
Coding Subagent (Freya) using MiniMax-M2 via OpenRouter.

This service provides specialized coding assistance with:
- RAG-enhanced best practices retrieval
- Reasoning block preservation for tool calling continuity
- Multi-step ReAct loop for complex tasks
- Desktop Commander integration for file operations
- Sandbox path validation for secure file access
"""
import json
import logging
from pathlib import Path
from typing import Dict, Any, List, Optional
from uuid import uuid4, UUID
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.services.coding_rag import CodingRAGSystem
from app.services.llm_service import LLMService
from app.mcp.desktop_commander_client import get_desktop_commander_client
from app.models.coding_task import (
    CodingTaskRequest,
    CodingTaskResponse,
    ReasoningDetail
)
from app.models.coding_practice import PracticeSearchRequest

logger = logging.getLogger(__name__)


class CodingAgent:
    """
    Specialized coding subagent using MiniMax-M2.

    Key features:
    - RAG-enhanced with best practices from coding_practices table
    - Reasoning block preservation for tool calling (critical for M2)
    - Multi-step ReAct loop with file operations
    - Integrated with Desktop Commander MCP for real file access
    """

    # MiniMax-M2 model ID on OpenRouter
    MODEL = "minimax/minimax-m2"

    # Temperature optimized for tool calling accuracy
    TEMPERATURE = 0.3

    # Maximum tokens for response
    MAX_TOKENS = 8192

    def __init__(self):
        self.rag_system = CodingRAGSystem()
        self.llm_service = LLMService()
        self._desktop_commander = None

        # Tool definitions for the coding agent
        self.tools = [
            {
                "type": "function",
                "function": {
                    "name": "read_file",
                    "description": "Read the contents of a file. Use this to understand existing code before making changes.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "path": {
                                "type": "string",
                                "description": "Absolute file path to read"
                            }
                        },
                        "required": ["path"]
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "write_file",
                    "description": "Write or create a file with the given content.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "path": {
                                "type": "string",
                                "description": "Absolute file path to write"
                            },
                            "content": {
                                "type": "string",
                                "description": "Content to write to the file"
                            }
                        },
                        "required": ["path", "content"]
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "list_directory",
                    "description": "List files and directories in a given path.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "path": {
                                "type": "string",
                                "description": "Directory path to list"
                            }
                        },
                        "required": ["path"]
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "search_files",
                    "description": "Search for files matching a pattern or containing specific text.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "path": {
                                "type": "string",
                                "description": "Directory to search in"
                            },
                            "pattern": {
                                "type": "string",
                                "description": "Search pattern (glob or text)"
                            },
                            "content_search": {
                                "type": "boolean",
                                "description": "If true, search file contents; if false, search file names",
                                "default": False
                            }
                        },
                        "required": ["path", "pattern"]
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "execute_command",
                    "description": "Execute a shell command. Use for running tests, linting, or other safe operations. Be cautious with destructive commands.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "command": {
                                "type": "string",
                                "description": "Shell command to execute"
                            },
                            "timeout": {
                                "type": "integer",
                                "description": "Timeout in seconds (default 30)",
                                "default": 30
                            }
                        },
                        "required": ["command"]
                    }
                }
            }
        ]

    async def _get_desktop_commander(self):
        """Lazy initialization of Desktop Commander client."""
        if self._desktop_commander is None:
            self._desktop_commander = await get_desktop_commander_client()
        return self._desktop_commander

    def _validate_path(self, path: str) -> str:
        """
        Validate that path is within allowed sandbox directories.

        Returns normalized absolute path if valid.
        Raises ValueError if path is outside sandbox.

        Args:
            path: File or directory path to validate

        Returns:
            Normalized absolute path string

        Raises:
            ValueError: If path is outside allowed sandbox directories
        """
        # If sandbox is disabled, just normalize and return
        if not settings.coding_agent_sandbox_enabled:
            return str(Path(path).expanduser().resolve())

        # Normalize and resolve the path (handles ~, .., symlinks, etc.)
        resolved = Path(path).expanduser().resolve()

        # Check against allowed paths
        for allowed in settings.coding_agent_allowed_paths:
            allowed_path = Path(allowed).resolve()
            try:
                # relative_to() raises ValueError if path is not relative to allowed_path
                resolved.relative_to(allowed_path)
                return str(resolved)
            except ValueError:
                continue

        # Path not in any allowed directory
        allowed_list = ", ".join(settings.coding_agent_allowed_paths)
        raise ValueError(
            f"Access denied: '{path}' is outside the sandbox. "
            f"Allowed paths: {allowed_list}"
        )

    async def execute_coding_task(
        self,
        db: AsyncSession,
        request: CodingTaskRequest
    ) -> CodingTaskResponse:
        """
        Execute coding task with ReAct loop and reasoning preservation.

        Workflow:
        1. Retrieve relevant best practices from RAG
        2. Build enhanced system prompt with practices
        3. Execute ReAct loop with tool calling
        4. Preserve reasoning blocks in conversation history (critical!)
        5. Track file operations and return results

        Args:
            db: Database session
            request: Coding task request

        Returns:
            CodingTaskResponse with results, reasoning trace, and metrics
        """
        task_id = uuid4()
        start_time = datetime.now()

        logger.info(f"[FREYA] Starting task {task_id}: {request.task[:100]}...")

        # Step 1: Retrieve best practices from RAG
        practices_response = await self.rag_system.retrieve(
            db=db,
            request=PracticeSearchRequest(
                query=request.task,
                language=request.language,
                framework=request.framework,
                user_id=request.user_id,
                include_global=True,
                top_k=5
            )
        )

        practices = practices_response.practices
        logger.info(f"[FREYA] Retrieved {len(practices)} relevant practices")

        # Step 2: Build system prompt with practices
        system_prompt = self._build_system_prompt(
            task=request.task,
            practices=practices,
            context=request.context,
            include_tests=request.include_tests
        )

        # Step 3: Initialize conversation
        conversation: List[Dict[str, Any]] = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": request.task}
        ]

        # Tracking variables
        files_modified: List[str] = []
        files_created: List[str] = []
        tests_generated: List[str] = []
        reasoning_trace: List[str] = []
        total_tokens = {"prompt": 0, "completion": 0}

        # Step 4: ReAct loop with reasoning preservation
        for iteration in range(request.max_iterations):
            logger.info(f"[FREYA] Iteration {iteration + 1}/{request.max_iterations}")

            try:
                # Call LLM with tool support and reasoning enabled
                response = await self.llm_service.get_completion(
                    messages=conversation,
                    model=self.MODEL,
                    temperature=self.TEMPERATURE,
                    max_tokens=self.MAX_TOKENS,
                    tools=self.tools,
                    tool_choice="auto",
                    reasoning_enabled=True
                )

                # Track token usage
                if "usage" in response:
                    total_tokens["prompt"] += response["usage"].get("prompt_tokens", 0)
                    total_tokens["completion"] += response["usage"].get("completion_tokens", 0)

                content = response.get("content", "")
                tool_calls = response.get("tool_calls")

                # Build assistant message for conversation history
                assistant_msg: Dict[str, Any] = {
                    "role": "assistant",
                    "content": content or ""
                }

                # **CRITICAL: Preserve reasoning_details if present**
                # MiniMax-M2 requires these to maintain reasoning continuity
                if "reasoning_details" in response and response["reasoning_details"]:
                    assistant_msg["reasoning_details"] = response["reasoning_details"]

                    # Extract thinking for human-readable trace
                    for rd in response["reasoning_details"]:
                        if isinstance(rd, dict) and rd.get("text"):
                            reasoning_trace.append(rd["text"])
                        elif hasattr(rd, "text") and rd.text:
                            reasoning_trace.append(rd.text)

                # Handle tool calls
                if tool_calls:
                    # Serialize tool calls for conversation history
                    assistant_msg["tool_calls"] = [
                        {
                            "id": tc.id if hasattr(tc, "id") else tc.get("id"),
                            "type": "function",
                            "function": {
                                "name": tc.function.name if hasattr(tc, "function") else tc["function"]["name"],
                                "arguments": tc.function.arguments if hasattr(tc, "function") else tc["function"]["arguments"]
                            }
                        }
                        for tc in tool_calls
                    ]

                    conversation.append(assistant_msg)

                    # Execute each tool call
                    for tc in tool_calls:
                        tool_name = tc.function.name if hasattr(tc, "function") else tc["function"]["name"]
                        tool_args_str = tc.function.arguments if hasattr(tc, "function") else tc["function"]["arguments"]
                        tool_id = tc.id if hasattr(tc, "id") else tc.get("id")

                        logger.info(f"[FREYA] Executing tool: {tool_name}")

                        try:
                            tool_args = json.loads(tool_args_str)
                        except json.JSONDecodeError:
                            tool_args = {}

                        # Execute tool via Desktop Commander
                        result = await self._execute_tool(
                            tool_name=tool_name,
                            arguments=tool_args,
                            files_modified=files_modified,
                            files_created=files_created,
                            tests_generated=tests_generated
                        )

                        # Add tool result to conversation
                        conversation.append({
                            "role": "tool",
                            "content": json.dumps(result),
                            "tool_call_id": tool_id
                        })

                    # Continue to next iteration
                    continue

                else:
                    # No tool calls - task complete
                    conversation.append(assistant_msg)

                    logger.info(f"[FREYA] Task completed in {iteration + 1} iterations")

                    # Update practice metrics (mark as successful)
                    for practice in practices:
                        await self.rag_system.update_practice_metrics(
                            db=db,
                            practice_id=practice.id,
                            success=True
                        )

                    # Calculate execution time
                    execution_time = (datetime.now() - start_time).total_seconds() * 1000

                    return CodingTaskResponse(
                        task_id=task_id,
                        status="completed",
                        iterations=iteration + 1,
                        files_modified=list(set(files_modified)),
                        files_created=list(set(files_created)),
                        tests_generated=list(set(tests_generated)),
                        summary=content or "Task completed successfully",
                        reasoning_trace=reasoning_trace,
                        practices_used=[p.id for p in practices],
                        execution_time_ms=int(execution_time),
                        token_usage=total_tokens
                    )

            except Exception as e:
                logger.error(f"[FREYA] Error in iteration {iteration + 1}: {e}")

                # On error, try to continue with a user message about the error
                if iteration < request.max_iterations - 1:
                    conversation.append({
                        "role": "user",
                        "content": f"An error occurred: {str(e)}. Please try a different approach."
                    })
                    continue
                else:
                    # Final iteration - return with error
                    execution_time = (datetime.now() - start_time).total_seconds() * 1000

                    return CodingTaskResponse(
                        task_id=task_id,
                        status="failed",
                        iterations=iteration + 1,
                        files_modified=list(set(files_modified)),
                        files_created=list(set(files_created)),
                        tests_generated=list(set(tests_generated)),
                        summary=f"Task failed: {str(e)}",
                        reasoning_trace=reasoning_trace,
                        practices_used=[p.id for p in practices],
                        execution_time_ms=int(execution_time),
                        token_usage=total_tokens,
                        error=str(e)
                    )

        # Max iterations reached
        logger.warning(f"[FREYA] Max iterations reached: {request.max_iterations}")

        execution_time = (datetime.now() - start_time).total_seconds() * 1000

        return CodingTaskResponse(
            task_id=task_id,
            status="partial",
            iterations=request.max_iterations,
            files_modified=list(set(files_modified)),
            files_created=list(set(files_created)),
            tests_generated=list(set(tests_generated)),
            summary="Partial completion - max iterations reached",
            reasoning_trace=reasoning_trace,
            practices_used=[p.id for p in practices],
            execution_time_ms=int(execution_time),
            token_usage=total_tokens,
            error="Max iterations reached"
        )

    def _build_system_prompt(
        self,
        task: str,
        practices: List[Any],
        context: Dict[str, Any],
        include_tests: bool
    ) -> str:
        """Build enhanced system prompt with RAG practices."""

        # Format practices section
        if practices:
            practices_section = "\n\n".join([
                f"### {p.title}\n"
                f"**Category**: {p.category.value}\n"
                f"**Language**: {p.language or 'any'} | **Framework**: {p.framework or 'any'}\n"
                f"**Confidence**: {p.confidence:.0%} | **Success Rate**: {p.success_rate:.0%}\n\n"
                f"{p.content}"
                for p in practices
            ])
        else:
            practices_section = "No specific practices found. Use general best practices."

        # Format context section
        context_section = json.dumps(context, indent=2) if context else "None provided"

        # Test generation instruction
        test_instruction = """
## Test Generation
When appropriate, generate tests for the code you write:
- Unit tests for functions and methods
- Integration tests for API endpoints
- Use the project's existing test framework
- Follow testing best practices (arrange-act-assert, isolation, etc.)
""" if include_tests else ""

        # Sandbox workspace section
        if settings.coding_agent_sandbox_enabled:
            allowed_paths = ", ".join(settings.coding_agent_allowed_paths)
            workspace_section = f"""
## Workspace (IMPORTANT)
You are working in a sandboxed environment. Your file access is restricted to:
- {allowed_paths}

All file paths MUST be within these directories. Use absolute paths starting with the allowed directory.
Any attempt to access files outside the sandbox will be blocked.
"""
        else:
            workspace_section = ""

        return f"""You are Freya, an expert coding assistant specialized in generating high-quality, production-ready code.

## Your Capabilities
- Read and understand existing codebases
- Generate clean, well-documented code
- Refactor and improve existing code
- Debug and fix issues
- Write comprehensive tests
{workspace_section}
## Best Practices to Follow
{practices_section}

## Additional Context
{context_section}

## Tool Usage Guidelines
1. **read_file**: Always read existing files before modifying them
2. **list_directory**: Explore project structure to understand organization
3. **search_files**: Find related files and existing patterns
4. **write_file**: Create or modify files with your generated code
5. **execute_command**: Run tests, linters, or other validation commands

## Code Quality Standards
- Follow language/framework conventions
- Write clear, self-documenting code
- Include type hints (Python/TypeScript)
- Handle errors gracefully
- Add comments for complex logic
- Ensure code is testable

## Reasoning Process
Your thinking is visible through reasoning blocks. Use them to:
- Explain your approach and decisions
- Show step-by-step problem solving
- Justify architectural choices
- Document trade-offs considered
{test_instruction}
## Instructions
1. Analyze the task and existing code structure
2. Plan your approach before writing code
3. Use tools to read existing code and understand patterns
4. Generate code following the best practices above
5. Validate your changes work correctly

Begin by analyzing the task and planning your approach."""

    async def _execute_tool(
        self,
        tool_name: str,
        arguments: Dict[str, Any],
        files_modified: List[str],
        files_created: List[str],
        tests_generated: List[str]
    ) -> Dict[str, Any]:
        """
        Execute tool via Desktop Commander MCP with sandbox validation.

        Maps our tool names to Desktop Commander tool names and
        tracks file operations for the response.

        All file/directory operations are validated against the sandbox
        before execution to prevent access outside allowed paths.
        """
        # Tools that require path validation
        PATH_TOOLS = {"read_file", "write_file", "list_directory", "search_files"}

        # Validate paths before any file operation
        if tool_name in PATH_TOOLS:
            path_key = "path"
            if path_key in arguments:
                try:
                    arguments[path_key] = self._validate_path(arguments[path_key])
                except ValueError as e:
                    logger.warning(f"[FREYA] Sandbox violation: {e}")
                    return {"success": False, "error": str(e)}

        try:
            dc = await self._get_desktop_commander()

            if tool_name == "read_file":
                result = await dc.call_tool("read_file", {"path": arguments["path"]})
                return {
                    "success": result.get("success", False),
                    "content": result.get("content", ""),
                    "path": arguments["path"],
                    "error": result.get("error")
                }

            elif tool_name == "write_file":
                path = arguments["path"]
                content = arguments["content"]

                # Check if file exists to determine create vs modify
                check_result = await dc.call_tool("read_file", {"path": path})
                is_new = not check_result.get("success", False)

                # Write the file
                result = await dc.call_tool("write_file", {
                    "path": path,
                    "content": content
                })

                if result.get("success"):
                    # Track file operation
                    if is_new:
                        files_created.append(path)
                    else:
                        files_modified.append(path)

                    # Track test files
                    if "test" in path.lower() or path.endswith("_test.py") or path.endswith(".test.ts"):
                        tests_generated.append(path)

                return {
                    "success": result.get("success", False),
                    "path": path,
                    "bytes_written": len(content),
                    "is_new": is_new,
                    "error": result.get("error")
                }

            elif tool_name == "list_directory":
                result = await dc.call_tool("list_directory", {"path": arguments["path"]})
                return {
                    "success": result.get("success", False),
                    "path": arguments["path"],
                    "content": result.get("content", ""),
                    "error": result.get("error")
                }

            elif tool_name == "search_files":
                # Desktop Commander uses different tool name
                result = await dc.call_tool("search_code", {
                    "path": arguments["path"],
                    "pattern": arguments["pattern"],
                    "include": arguments.get("include", "*")
                })
                return {
                    "success": result.get("success", False),
                    "matches": result.get("content", ""),
                    "error": result.get("error")
                }

            elif tool_name == "execute_command":
                result = await dc.call_tool("execute_command", {
                    "command": arguments["command"],
                    "timeout": arguments.get("timeout", 30000)  # Desktop Commander uses ms
                })
                return {
                    "success": result.get("success", False),
                    "output": result.get("content", ""),
                    "error": result.get("error")
                }

            else:
                return {
                    "success": False,
                    "error": f"Unknown tool: {tool_name}"
                }

        except Exception as e:
            logger.error(f"[FREYA] Tool execution error ({tool_name}): {e}")
            return {
                "success": False,
                "error": str(e)
            }


# Singleton instance
_coding_agent: Optional[CodingAgent] = None


def get_coding_agent() -> CodingAgent:
    """Get or create the CodingAgent singleton."""
    global _coding_agent
    if _coding_agent is None:
        _coding_agent = CodingAgent()
    return _coding_agent
