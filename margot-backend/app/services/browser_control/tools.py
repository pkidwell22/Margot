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
                        "description": "Description of what to click (e.g., 'Easy Apply button', 'blue Submit button')"
                    },
                    "context": {
                        "type": "string",
                        "description": "Optional context (e.g., 'on LinkedIn job listing', 'in the right panel')"
                    }
                },
                "required": ["target"]
            }
        }
    }
]


def get_internal_tool_names() -> list[str]:
    """Get list of internal tool names for routing."""
    return [t["function"]["name"] for t in INTERNAL_TOOLS]


def _extract_screenshot_base64(screenshot_result: Any) -> Optional[str]:
    """
    Extract base64 image data from browser_screenshot result.

    The screenshot tool returns data in various formats depending on the
    Playwright MCP implementation. This function handles common patterns.

    Args:
        screenshot_result: Result from playwright.call_tool("browser_screenshot", {})

    Returns:
        Base64 encoded image string, or None if extraction fails
    """
    if not screenshot_result:
        return None

    try:
        # Pattern 1: Direct content with base64 data
        if isinstance(screenshot_result, dict):
            content = screenshot_result.get("content", "")

            # If content is a list (MCP format), extract text/image items
            if isinstance(content, list):
                for item in content:
                    if isinstance(item, dict):
                        # Image content block
                        if item.get("type") == "image":
                            source = item.get("source", {})
                            if source.get("type") == "base64":
                                return source.get("data")
                        # Text with base64 data
                        elif item.get("type") == "text":
                            text = item.get("text", "")
                            if text.startswith("data:image"):
                                # Extract base64 from data URL
                                return text.split(",", 1)[1] if "," in text else None

            # If content is a string
            elif isinstance(content, str):
                # Check for data URL format
                if content.startswith("data:image"):
                    return content.split(",", 1)[1] if "," in content else None
                # Check if it's raw base64
                elif len(content) > 100:  # Likely base64 data
                    return content

            # Pattern 2: Nested result structure
            if "result" in screenshot_result:
                return _extract_screenshot_base64({"content": screenshot_result["result"]})

        # Pattern 3: Direct string (raw base64)
        elif isinstance(screenshot_result, str):
            if screenshot_result.startswith("data:image"):
                return screenshot_result.split(",", 1)[1] if "," in screenshot_result else None
            elif len(screenshot_result) > 100:
                return screenshot_result

    except Exception as e:
        logger.error(f"[VISUAL-CLICK] Failed to extract screenshot base64: {e}")

    return None


async def execute_internal_tool(
    tool_name: str,
    params: dict,
    skill_registry: Any,
    file_handler: Any = None,
    browser_agent: Any = None,
    page_snapshot: str = "",
    playwright: Any = None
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
        playwright: PlaywrightMCPClient instance for visual_click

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

    elif tool_name == "visual_click":
        # BROWSER-014: Visual Click Assistant
        if not playwright:
            return {"success": False, "error": "Playwright client not available for visual_click"}

        target = params.get("target")
        if not target:
            return {"success": False, "error": "target is required for visual_click"}

        context = params.get("context", "")

        try:
            from .visual_click import get_visual_click_assistant

            # Step 1: Take screenshot
            logger.info(f"[VISUAL-CLICK] Taking screenshot for target: {target}")
            screenshot_result = await playwright.call_tool("browser_screenshot", {})

            if not screenshot_result:
                return {"success": False, "error": "Failed to take screenshot"}

            # Extract base64 from screenshot result
            screenshot_base64 = _extract_screenshot_base64(screenshot_result)
            if not screenshot_base64:
                return {"success": False, "error": "Could not extract screenshot data"}

            # Step 2: Use vision to identify element
            assistant = get_visual_click_assistant()
            identification = await assistant.identify_element(
                screenshot_base64=screenshot_base64,
                target_description=target,
                context=context
            )

            if not identification.get("found"):
                return {
                    "success": False,
                    "error": f"Could not visually identify: {target}",
                    "details": identification
                }

            # Step 3: Try clicking with identified element text
            element_text = identification.get("element_text", target)
            element_type = identification.get("element_type", "unknown")
            confidence = identification.get("confidence", "unknown")

            logger.info(
                f"[VISUAL-CLICK] Attempting click on '{element_text}' "
                f"(type: {element_type}, confidence: {confidence})"
            )

            click_result = await playwright.call_tool("browser_click", {
                "element": element_text
            })

            if click_result and click_result.get("content"):
                # Check if click succeeded
                content = str(click_result.get("content", ""))
                if "error" not in content.lower():
                    return {
                        "success": True,
                        "result": f"Clicked '{element_text}' (identified by vision)",
                        "method": "element_text",
                        "identification": identification
                    }

            # Step 4: Fallback to coordinate clicking
            logger.info(f"[VISUAL-CLICK] Element click failed, trying coordinates")

            # Take fresh screenshot for coordinates
            screenshot_result2 = await playwright.call_tool("browser_screenshot", {})
            screenshot_base64_2 = _extract_screenshot_base64(screenshot_result2)

            if screenshot_base64_2:
                coords = await assistant.get_click_coordinates(
                    screenshot_base64=screenshot_base64_2,
                    target_description=target
                )

                if coords.get("found") and coords.get("x") and coords.get("y"):
                    x, y = coords["x"], coords["y"]

                    # Use JavaScript to click at coordinates
                    js_click = await playwright.call_tool("browser_evaluate", {
                        "expression": f"""
                            (function() {{
                                const element = document.elementFromPoint({x}, {y});
                                if (element) {{
                                    element.click();
                                    return 'Clicked: ' + element.tagName + ' ' + (element.textContent || '').substring(0, 50);
                                }}
                                return 'No element at coordinates';
                            }})()
                        """
                    })

                    js_result = str(js_click.get("content", "")) if js_click else ""

                    if "Clicked:" in js_result:
                        return {
                            "success": True,
                            "result": f"Clicked at ({x}, {y}): {js_result}",
                            "method": "coordinates",
                            "coordinates": {"x": x, "y": y}
                        }

            return {
                "success": False,
                "error": f"Visual click failed for: {target}",
                "tried": ["element_text", "coordinates"]
            }

        except Exception as e:
            logger.error(f"[VISUAL-CLICK] Error: {e}")
            return {"success": False, "error": f"Visual click error: {e}"}

    return {"success": False, "error": f"Unknown internal tool: {tool_name}"}
