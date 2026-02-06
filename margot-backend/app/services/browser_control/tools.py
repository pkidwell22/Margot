"""
Internal tools for Browser Agent.

These tools are available to the agent during execution,
but NOT exposed to the Coordinator. The agent uses these for:
- Loading skills (domain knowledge)
- Reading local files (resume, documents)
- Generating cover letters
- Visual clicking
"""

import json
import logging
from pathlib import Path
from typing import Any, Optional
from app.services.llm_service import get_llm_service
from .screenshot_utils import extract_base64_from_screenshot_result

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
                        "description": "Name of the skill to load (e.g., 'linkedin_jobs')",
                    }
                },
                "required": ["skill_name"],
            },
        },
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
                        "description": "Path to the file (can use ~ for home directory)",
                    }
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_local_file",
            "description": """Write local text content to a temporary file.

Use this to persist external analysis/context (for example PageSpeed results)
that you need to reference while completing long browser tasks.

For safety, only temporary paths are allowed: /tmp/... or /private/tmp/....""",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Temporary file path (must be in /tmp or /private/tmp)",
                    },
                    "content": {
                        "type": "string",
                        "description": "Text content to write",
                    },
                    "append": {
                        "type": "boolean",
                        "description": "Append to existing file instead of overwrite",
                        "default": False,
                    },
                },
                "required": ["path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_available_skills",
            "description": "List all available browser skills if you're unsure what's available.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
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
                "properties": {
                    "job_title": {"type": "string", "description": "Job title"},
                    "company": {"type": "string", "description": "Company name"},
                    "requirements": {
                        "type": "string",
                        "description": "Key requirements",
                    },
                    "snapshot": {
                        "type": "string",
                        "description": "Page content if extraction fails",
                    },
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "visual_click",
            "description": """Use Claude's vision to click an element that's hard to find.

BROWSER-014: Visual Click Assistant for reliable UI interaction.

Use this when:
- browser_click keeps failing to find/click an element
- The element isn't showing in the accessibility snapshot
- You need to click something visually identifiable but text-unclear
- Multiple similar elements exist (e.g., "Apply" vs "Easy Apply")

Examples:
- "Easy Apply button" on LinkedIn (blue button, not grey badge)
- Icon buttons without text labels
- Buttons with dynamic text/IDs

This takes a screenshot and uses Claude Vision to identify and click the element.
Falls back to coordinate-based clicking if element text matching fails.""",
            "parameters": {
                "type": "object",
                "properties": {
                    "target": {
                        "type": "string",
                        "description": "Description of what to click (e.g., 'Easy Apply button', 'blue Submit button')",
                    },
                    "context": {
                        "type": "string",
                        "description": "Optional context (e.g., 'on LinkedIn job listing', 'in the right panel')",
                    },
                },
                "required": ["target"],
            },
        },
    },
]


def get_internal_tool_names() -> list[str]:
    """Get list of internal tool names for routing."""
    return [t["function"]["name"] for t in INTERNAL_TOOLS]


def _extract_screenshot_base64(screenshot_result: Any) -> Optional[str]:
    """Extract base64 image data from browser_take_screenshot result."""
    return extract_base64_from_screenshot_result(screenshot_result)


def _is_temp_path(path: str) -> bool:
    """Allow only OS temp paths for write_local_file safety."""
    try:
        resolved = Path(path).expanduser().resolve(strict=False)
        resolved_str = str(resolved)
        return resolved_str.startswith("/tmp/") or resolved_str.startswith(
            "/private/tmp/"
        )
    except Exception:
        return False


# Standalone handlers


async def handle_cover_letter(
    job_title: str, company: str, requirements: str, snapshot: str = ""
) -> str:
    """Generate a tailored cover letter."""
    # Use existing cover letter generator logic
    from .cover_letter import get_cover_letter_generator
    from .user_config import get_user_context, get_example_cover_letters

    # Construct minimal job context if not provided
    job_context = {
        "job_title": job_title or "Position",
        "company_name": company or "Company",
        "requirements": [requirements] if requirements else [],
        "responsibilities": [],
    }

    # If snapshot provided and we need more info, we could extract it,
    # but for now rely on params

    user_context = get_user_context()
    example_letters = get_example_cover_letters()

    generator = get_cover_letter_generator()
    cover_letter = await generator.generate(
        job_context=job_context,
        user_context=user_context,
        example_letters=example_letters,
        max_words=250,
    )

    return cover_letter


async def handle_visual_click(target: str, context: str, playwright: Any) -> dict:
    """Use visual click assistant."""
    from .visual_click import get_visual_click_assistant

    # Step 1: Take screenshot
    logger.info(f"[VISUAL-CLICK] Taking screenshot for target: {target}")
    screenshot_result = await playwright.call_tool("browser_take_screenshot", {})

    if not screenshot_result:
        return {"success": False, "error": "Failed to take screenshot"}

    screenshot_base64 = _extract_screenshot_base64(screenshot_result)
    if not screenshot_base64:
        return {"success": False, "error": "Could not extract screenshot data"}

    # Step 2: Use vision to identify element
    assistant = get_visual_click_assistant()
    identification = await assistant.identify_element(
        screenshot_base64=screenshot_base64, target_description=target, context=context
    )

    if not identification.get("found"):
        return {
            "success": False,
            "error": f"Could not visually identify: {target}",
            "details": identification,
        }

    # Step 3: Try clicking with identified element text
    element_text = identification.get("element_text", target)

    logger.info(f"[VISUAL-CLICK] Attempting click on '{element_text}'")

    click_function = (
        "() => {"
        f"const target = {json.dumps(element_text)};"
        "const buttons = Array.from(document.querySelectorAll('button'));"
        "const match = buttons.find(btn => (btn.innerText || '').includes(target));"
        "if (match) { match.click(); return true; }"
        "return false;"
        "}"
    )
    click_result = await playwright.call_tool(
        "browser_evaluate", {"function": click_function}
    )

    if click_result and click_result.get("success"):
        return {
            "success": True,
            "result": f"Clicked button containing '{element_text}' (identified by vision)",
            "method": "dom_button",
        }

    # Step 4: Fallback to coordinate clicking
    logger.info(f"[VISUAL-CLICK] Element click failed, trying coordinates")

    screenshot_result2 = await playwright.call_tool("browser_take_screenshot", {})
    screenshot_base64_2 = _extract_screenshot_base64(screenshot_result2)

    if screenshot_base64_2:
        coords = await assistant.get_click_coordinates(
            screenshot_base64=screenshot_base64_2, target_description=target
        )

        if coords.get("found") and coords.get("x") and coords.get("y"):
            x, y = coords["x"], coords["y"]

            # Use JavaScript to click at coordinates
            js_click = await playwright.call_tool(
                "browser_evaluate",
                {
                    "function": f"""
                    () => {{
                        const element = document.elementFromPoint({x}, {y});
                        if (element) {{
                            element.click();
                            return 'Clicked: ' + element.tagName;
                        }}
                        return 'No element at coordinates';
                    }}
                """
                },
            )

            return {
                "success": True,
                "result": f"Clicked at ({x}, {y})",
                "method": "coordinates",
                "coordinates": {"x": x, "y": y},
            }

    return {"success": False, "error": f"Visual click failed for: {target}"}


async def execute_internal_tool(
    tool_name: str,
    params: dict,
    skill_registry: Any = None,
    file_handler: Any = None,
    browser_agent: Any = None,
    page_snapshot: str = "",
    playwright: Any = None,
) -> dict:
    """
    Execute an internal browser agent tool.
    Maintained for backward compatibility and routing.
    """

    if tool_name == "generate_cover_letter":
        # New implementation uses standalone handler
        try:
            cover_letter = await handle_cover_letter(
                job_title=params.get("job_title", ""),
                company=params.get("company", ""),
                requirements=params.get("requirements", ""),
                snapshot=page_snapshot,
            )
            return {
                "success": True,
                "result": cover_letter,
                "message": f"Generated cover letter ({len(cover_letter.split())} words)",
            }
        except Exception as e:
            logger.error(f"Cover letter generation failed: {e}")
            return {"success": False, "error": f"Cover letter generation failed: {e}"}

    elif tool_name == "visual_click":
        if not playwright:
            return {"success": False, "error": "Playwright client not available"}

        try:
            return await handle_visual_click(
                target=params.get("target"),
                context=params.get("context", ""),
                playwright=playwright,
            )
        except Exception as e:
            return {"success": False, "error": str(e)}

    elif tool_name == "load_browser_skill":
        if not skill_registry:
            return {"success": False, "error": "Skill registry not available"}

        skill_name = params.get("skill_name")
        if not skill_name:
            return {"success": False, "error": "skill_name is required"}

        content = skill_registry.load_skill(skill_name)
        if content:
            return {
                "success": True,
                "result": content,
                "message": f"Loaded skill: {skill_name}",
            }
        else:
            available = [s["name"] for s in skill_registry.list_skills()]
            return {
                "success": False,
                "error": f"Skill '{skill_name}' not found. Available: {available}",
            }

    elif tool_name == "list_available_skills":
        if not skill_registry:
            return {"success": False, "error": "Skill registry not available"}
        skills = skill_registry.list_skills()
        return {"success": True, "result": skills}

    elif tool_name == "read_local_file":
        if not file_handler:
            return {"success": False, "error": "File handler not available"}

        path = params.get("path")
        if not path:
            return {"success": False, "error": "path is required"}

        content = await file_handler.read_document_text(path)
        if content:
            return {"success": True, "result": content, "path": path}
        else:
            return {"success": False, "error": f"Could not read file: {path}"}

    elif tool_name == "write_local_file":
        if not file_handler:
            return {"success": False, "error": "File handler not available"}

        path = params.get("path")
        content = params.get("content", "")
        append = bool(params.get("append", False))

        if not path:
            return {"success": False, "error": "path is required"}

        if not _is_temp_path(path):
            return {
                "success": False,
                "error": "write_local_file only allows temporary paths under /tmp or /private/tmp",
            }

        try:
            final_content = content
            if append:
                existing = await file_handler.read_document_text(path)
                final_content = (existing or "") + content

            write_result = await file_handler.write_document_text(path, final_content)
            if not write_result.get("success"):
                return write_result

            return {
                "success": True,
                "path": write_result.get("path", path),
                "bytes_written": write_result.get("bytes_written", len(final_content)),
                "message": "Appended temporary file"
                if append
                else "Wrote temporary file",
            }
        except Exception as e:
            return {"success": False, "error": str(e)}

    return {"success": False, "error": f"Unknown internal tool: {tool_name}"}
