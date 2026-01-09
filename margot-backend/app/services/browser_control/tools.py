"""
Internal tools for Browser Agent.

These tools are available to the agent during execution,
but NOT exposed to the Coordinator. The agent uses these for:
- Loading skills (domain knowledge)
- Reading local files (resume, documents)
"""

import logging
from typing import Any, Optional

logger = logging.getLogger(__name__)


# Tool definitions for the agent's internal LLM calls
INTERNAL_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "load_browser_skill",
            "description": """Load a skill file for site-specific knowledge.

Use this BEFORE starting work on a website when you need detailed guidance.
Skills contain: site-specific selectors, multi-step workflows, known gotchas.

Load skills PROACTIVELY - if you're about to work on LinkedIn, load the skill FIRST.""",
            "parameters": {
                "type": "object",
                "properties": {
                    "skill_name": {
                        "type": "string",
                        "description": "Name of the skill to load (e.g., 'linkedin_jobs')"
                    }
                },
                "required": ["skill_name"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "read_local_file",
            "description": """Read a file from the user's local filesystem.

Use this to access documents like resumes, cover letters, or reference materials.""",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Path to the file (can use ~ for home directory)"
                    }
                },
                "required": ["path"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "list_available_skills",
            "description": "List all available browser skills if you're unsure what's available.",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "generate_cover_letter",
            "description": """Generate a tailored cover letter for the current job posting.

Use this when a LinkedIn Easy Apply form requires a cover letter.
The cover letter will be generated based on:
- Job details extracted from the current page
- User's resume and achievements
- Example cover letters for voice/style matching

Returns the cover letter text to be typed into the form.""",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": []
            }
        }
    }
]


def get_internal_tool_names() -> list[str]:
    """Get list of internal tool names for routing."""
    return [t["function"]["name"] for t in INTERNAL_TOOLS]


async def execute_internal_tool(
    tool_name: str,
    params: dict,
    skill_registry: Any,
    file_handler: Any = None,
    browser_agent: Any = None,
    page_snapshot: str = ""
) -> dict:
    """
    Execute an internal browser agent tool.

    Args:
        tool_name: Name of the internal tool
        params: Tool parameters
        skill_registry: SkillRegistry instance
        file_handler: BrowserFileHandler instance for file operations
        browser_agent: BrowserAgent instance for cover letter generation
        page_snapshot: Current page snapshot for context

    Returns:
        {success: bool, result: Any, error: str}
    """

    if tool_name == "generate_cover_letter":
        if not browser_agent:
            return {"success": False, "error": "Browser agent not available"}

        try:
            cover_letter = await browser_agent.generate_cover_letter(
                snapshot=page_snapshot
            )
            return {
                "success": True,
                "result": cover_letter,
                "message": f"Generated cover letter ({len(cover_letter.split())} words)"
            }
        except Exception as e:
            logger.error(f"Cover letter generation failed: {e}")
            return {"success": False, "error": f"Cover letter generation failed: {e}"}

    elif tool_name == "load_browser_skill":
        skill_name = params.get("skill_name")
        if not skill_name:
            return {"success": False, "error": "skill_name is required"}

        content = skill_registry.load_skill(skill_name)
        if content:
            return {
                "success": True,
                "result": content,
                "message": f"Loaded skill: {skill_name}"
            }
        else:
            available = [s["name"] for s in skill_registry.list_skills()]
            return {
                "success": False,
                "error": f"Skill '{skill_name}' not found. Available: {available}"
            }

    elif tool_name == "list_available_skills":
        skills = skill_registry.list_skills()
        return {
            "success": True,
            "result": skills
        }

    elif tool_name == "read_local_file":
        if not file_handler:
            return {"success": False, "error": "File handler not available"}

        path = params.get("path")
        if not path:
            return {"success": False, "error": "path is required"}

        content = await file_handler.read_document_text(path)
        if content:
            return {
                "success": True,
                "result": content,
                "path": path
            }
        else:
            return {
                "success": False,
                "error": f"Could not read file: {path}"
            }

    return {"success": False, "error": f"Unknown internal tool: {tool_name}"}
