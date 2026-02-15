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
from app.services.llm_service import LLMService, get_llm_service
from app.mcp.desktop_commander_client import get_desktop_commander_client
from app.models.coding_task import (
    CodingTaskRequest,
    CodingTaskResponse,
    ReasoningDetail
)
from app.models.coding_practice import PracticeSearchRequest
from app.services.lint_middleware import lint_after_write
from app.services.git_service import (
    get_git_service,
    git_start_task,
    git_commit,
    git_undo_last_change,
    git_status,
    git_diff,
    git_finish_task,
    git_log
)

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

    def __init__(self, llm_service=None):
        self.rag_system = CodingRAGSystem()
        self.llm_service = llm_service or get_llm_service()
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
            },
            # Git tools for version control
            {
                "type": "function",
                "function": {
                    "name": "git_start_task",
                    "description": "Start a new coding task on a dedicated branch. Creates a branch like 'freya/task-description-timestamp'. Call this at the start of a coding task to enable version control and rollback.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "task_description": {
                                "type": "string",
                                "description": "Short description of the task (used in branch name)"
                            }
                        },
                        "required": ["task_description"]
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "git_commit",
                    "description": "Commit current changes with a descriptive message. Use after completing a logical unit of work or after writing/modifying files.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "message": {
                                "type": "string",
                                "description": "Commit message describing the change"
                            }
                        },
                        "required": ["message"]
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "git_undo_last_change",
                    "description": "Undo the last commit by performing a hard reset to HEAD~1. Use when the user says 'undo' or when you need to revert a mistake. This permanently discards the last commit.",
                    "parameters": {
                        "type": "object",
                        "properties": {}
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "git_status",
                    "description": "Get current git status including branch name, modified files, staged files, and commits ahead of the original branch.",
                    "parameters": {
                        "type": "object",
                        "properties": {}
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "git_diff",
                    "description": "Show diff from a reference point. Use to see what changes have been made.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "ref": {
                                "type": "string",
                                "description": "Git reference to diff against (default: HEAD for unstaged changes)",
                                "default": "HEAD"
                            }
                        }
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "git_finish_task",
                    "description": "Finish the current coding task. Optionally merge the task branch back to the original branch.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "merge": {
                                "type": "boolean",
                                "description": "If true, merge the task branch to the original branch",
                                "default": False
                            }
                        }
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
4. **write_file**: Create or modify files with your generated code (auto-linted, auto-committed!)
5. **execute_command**: Run tests, linters, or other validation commands

## Git Version Control

Your work is automatically tracked in Git for safety and reversibility.

**Task Lifecycle:**
1. When you start a coding task, call `git_start_task` to create a dedicated branch
2. After each successful file write + lint pass, changes are auto-committed
3. You can undo changes if needed with `git_undo_last_change`
4. Task branches can be merged when complete with `git_finish_task`

**Available Git Tools:**
- `git_start_task(task_description)`: Create a new branch for this task
- `git_commit(message)`: Commit current changes with a message
- `git_undo_last_change()`: Rollback the last commit
- `git_status()`: Check current branch, modified files, commits ahead
- `git_diff(ref)`: View changes from a reference point
- `git_finish_task(merge)`: Complete the task, optionally merge to original branch

**Best Practices:**
1. Call `git_start_task` at the beginning of a coding task
2. Use descriptive commit messages after logical changes
3. Check `git_status` before finishing to ensure all changes are committed
4. Offer to merge when task is complete

**When User Says "Undo":**
1. Call `git_undo_last_change()`
2. Report what was reverted
3. Ask if they want you to try a different approach

## Automatic Code Linting

When you write files, the harness automatically runs linters and reports results.

**Lint Status Values:**
- PASSED: No issues found. Code looks good!
- ERROR: Critical errors found. You MUST fix these before proceeding.
- WARNING: Non-critical issues. Consider fixing for cleaner code.
- SKIPPED: No linter available for this file type.

**When you see lint errors:**
1. Read the error messages carefully (line, column, code, message)
2. Fix ALL errors before telling the user you're done
3. Re-write the file with corrections
4. The linter will run again automatically

**Example lint error response:**
```json
{{
  "success": true,
  "file_path": "/path/to/file.py",
  "lint_status": "ERROR",
  "lint_errors": [
    {{"line": 12, "column": 5, "code": "E302", "message": "expected 2 blank lines, found 1"}}
  ],
  "lint_summary": "1 error(s) found. Fix before proceeding."
}}
```

**Your response when errors exist:**
"I've written the file but the linter found issues. Let me fix them..."
[Then immediately re-write with corrections]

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

                # Run lint middleware on the written file
                lint_result = await lint_after_write(path)

                # Log lint status for debugging
                if lint_result.get("lint_status") == "ERROR":
                    logger.warning(f"[FREYA] File written with lint errors: {path}")

                # Build response with lint results merged in
                response = {
                    "success": result.get("success", False),
                    "path": path,
                    "bytes_written": len(content),
                    "is_new": is_new,
                    "error": result.get("error"),
                    **lint_result  # Merge lint_status, lint_errors, lint_warnings, lint_summary
                }

                # Auto-commit if lint passed and file write succeeded
                if result.get("success") and lint_result.get("lint_status") == "PASSED":
                    try:
                        project_path = settings.coding_agent_allowed_paths[0] if settings.coding_agent_allowed_paths else "."
                        file_name = Path(path).name
                        action = "Add" if is_new else "Update"
                        commit_result = await git_commit(
                            project_path=project_path,
                            message=f"{action} {file_name}"
                        )
                        if commit_result.get("success") and commit_result.get("commit_hash"):
                            response["git_commit"] = commit_result.get("commit_hash")
                            logger.info(f"[FREYA] Auto-committed: {commit_result.get('commit_hash')}")
                    except Exception as e:
                        # Don't fail the write if git commit fails
                        logger.warning(f"[FREYA] Auto-commit failed (non-fatal): {e}")

                return response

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

            # Git tools - use project path from sandbox settings
            elif tool_name == "git_start_task":
                project_path = settings.coding_agent_allowed_paths[0] if settings.coding_agent_allowed_paths else "."
                return await git_start_task(
                    project_path=project_path,
                    task_description=arguments.get("task_description", "coding-task")
                )

            elif tool_name == "git_commit":
                project_path = settings.coding_agent_allowed_paths[0] if settings.coding_agent_allowed_paths else "."
                return await git_commit(
                    project_path=project_path,
                    message=arguments.get("message", "Code changes")
                )

            elif tool_name == "git_undo_last_change":
                project_path = settings.coding_agent_allowed_paths[0] if settings.coding_agent_allowed_paths else "."
                return await git_undo_last_change(project_path=project_path)

            elif tool_name == "git_status":
                project_path = settings.coding_agent_allowed_paths[0] if settings.coding_agent_allowed_paths else "."
                return await git_status(project_path=project_path)

            elif tool_name == "git_diff":
                project_path = settings.coding_agent_allowed_paths[0] if settings.coding_agent_allowed_paths else "."
                return await git_diff(
                    project_path=project_path,
                    ref=arguments.get("ref", "HEAD")
                )

            elif tool_name == "git_finish_task":
                project_path = settings.coding_agent_allowed_paths[0] if settings.coding_agent_allowed_paths else "."
                return await git_finish_task(
                    project_path=project_path,
                    merge=arguments.get("merge", False)
                )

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
