"""
AppleScript execution tool for the Coordinator.

Provides the ability to execute AppleScript code to automate macOS apps
and system tasks, with safety checks for destructive operations.
"""

import asyncio
import logging
import re
from typing import Optional

logger = logging.getLogger(__name__)

# Patterns that indicate potentially destructive operations
# These will require user confirmation before execution
DESTRUCTIVE_PATTERNS = [
    r"\bshutdown\b",
    r"\brestart\b",
    r"\bshut\s+down\b",
    r"\bempty\s+(the\s+)?trash\b",
    r"\bdelete\s+(every|all)\b",
    r"\brm\s+-rf\b",
    r"\berase\s+disk\b",
    r"\bformat\s+disk\b",
    r"\bquit\s+every\s+application\b",
    r"\bkill\s+all\b",
    r"\bsleep\b",           # System sleep - requires confirmation
    r"\blog\s+out\b",       # User logout - requires confirmation
]

# Maximum allowed timeout in seconds
MAX_TIMEOUT = 120

# Tool schema for Coordinator
RUN_APPLESCRIPT_TOOL = {
    "type": "function",
    "function": {
        "name": "run_applescript",
        "description": """Execute AppleScript to automate macOS apps and system tasks.

USE THIS WHEN:
- Automating native Mac apps (Finder, Calendar, Reminders, Contacts, Music, etc.)
- Creating files/folders via Finder
- Managing calendar events or reminders
- Controlling system settings (volume, dark mode, etc.)
- Text-to-speech with 'say' command
- Running shell commands via 'do shell script'

DO NOT USE WHEN:
- Task requires vision/screen interaction (use mac_control instead)
- An API tool exists for the task (use gmail_* for email, etc.)
- Task involves websites (use browser_* tools)

EXAMPLES:
- "Create a folder on Desktop" → run_applescript
- "Add a reminder for tomorrow" → run_applescript
- "Set volume to 50%" → run_applescript
- "Send a text message" → mac_control (needs Messages app UI)
- "Check my Gmail" → gmail_search (API exists)""",
        "parameters": {
            "type": "object",
            "properties": {
                "script": {
                    "type": "string",
                    "description": "The AppleScript code to execute. Can be single-line or multi-line."
                },
                "timeout": {
                    "type": "integer",
                    "description": "Timeout in seconds (default 30, max 120)",
                    "default": 30
                }
            },
            "required": ["script"]
        }
    }
}


def check_destructive_script(script: str) -> Optional[str]:
    """
    Check if a script contains potentially destructive operations.

    Args:
        script: The AppleScript code to check

    Returns:
        Warning message if destructive pattern found, None if safe
    """
    script_lower = script.lower()

    for pattern in DESTRUCTIVE_PATTERNS:
        if re.search(pattern, script_lower):
            return f"Blocked: Script contains potentially destructive operation matching '{pattern}'. Ask the user for confirmation before retrying."

    return None


async def handle_applescript(
    script: str,
    timeout: int = 30
) -> dict:
    """
    Execute AppleScript via osascript subprocess.

    Args:
        script: The AppleScript code to execute
        timeout: Timeout in seconds (max 120)

    Returns:
        Result dict with success status and output/error
    """
    logger.info(f"[APPLESCRIPT] Executing script (timeout={timeout}s)")
    logger.debug(f"[APPLESCRIPT] Script content: {script[:200]}...")

    # Validate timeout
    if timeout > MAX_TIMEOUT:
        logger.warning(f"[APPLESCRIPT] Timeout {timeout}s exceeds max {MAX_TIMEOUT}s, capping")
        timeout = MAX_TIMEOUT

    if timeout < 1:
        timeout = 30

    # Check for destructive operations
    warning = check_destructive_script(script)
    if warning:
        logger.warning(f"[APPLESCRIPT] Blocked destructive script: {warning}")
        return {
            "success": False,
            "content": warning,
            "requires_confirmation": True
        }

    try:
        # Use stdin for multi-line scripts, -e for single-line
        if "\n" in script:
            proc = await asyncio.create_subprocess_exec(
                "osascript", "-",
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            stdout, stderr = await asyncio.wait_for(
                proc.communicate(script.encode("utf-8")),
                timeout=timeout
            )
        else:
            proc = await asyncio.create_subprocess_exec(
                "osascript", "-e", script,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            stdout, stderr = await asyncio.wait_for(
                proc.communicate(),
                timeout=timeout
            )

        stdout_text = stdout.decode("utf-8").strip() if stdout else ""
        stderr_text = stderr.decode("utf-8").strip() if stderr else ""

        if proc.returncode == 0:
            result_content = stdout_text or "(executed successfully with no output)"
            logger.info(f"[APPLESCRIPT] Success: {result_content[:100]}...")
            return {
                "success": True,
                "content": result_content
            }
        else:
            error_msg = stderr_text or f"Script failed with exit code {proc.returncode}"
            logger.error(f"[APPLESCRIPT] Error: {error_msg}")
            return {
                "success": False,
                "content": f"AppleScript error: {error_msg}"
            }

    except asyncio.TimeoutError:
        logger.error(f"[APPLESCRIPT] Timeout after {timeout}s")
        return {
            "success": False,
            "content": f"Script timed out after {timeout} seconds"
        }
    except Exception as e:
        logger.error(f"[APPLESCRIPT] Execution error: {e}")
        return {
            "success": False,
            "content": f"Failed to execute AppleScript: {str(e)}"
        }


def get_applescript_tool_definition() -> dict:
    """Get the tool definition for run_applescript."""
    return RUN_APPLESCRIPT_TOOL
