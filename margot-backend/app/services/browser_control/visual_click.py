"""
Visual Click Assistant - Claude Vision integration for browser agent.

BROWSER-014: Uses Claude's vision capabilities to identify and click UI elements
when accessibility snapshots fail to capture them properly.

This is a specialist helper that the browser agent can call when standard
browser_click fails to find or click an element.
"""

import base64
import json
import logging
import os
from typing import Dict, Any, Optional, Tuple

from anthropic import AsyncAnthropic

logger = logging.getLogger(__name__)


class VisualClickAssistant:
    """
    Claude Vision-powered click assistant for browser automation.

    Helps the browser agent click elements that are:
    - Not in accessibility snapshot
    - Ambiguously described
    - Visually identifiable but text-unclear
    """

    def __init__(self):
        api_key = os.getenv("ANTHROPIC_API_KEY")
        if not api_key:
            raise ValueError("ANTHROPIC_API_KEY not set in environment")

        self.client = AsyncAnthropic(api_key=api_key)
        self.model = "claude-sonnet-4-20250514"  # Vision capable, fast
        self.max_tokens = 500

    async def identify_element(
        self,
        screenshot_base64: str,
        target_description: str,
        context: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Identify an element for clicking using vision.

        Args:
            screenshot_base64: Base64 encoded screenshot (PNG)
            target_description: What we want to click (e.g., "Easy Apply button")
            context: Optional additional context (e.g., "on LinkedIn job page")

        Returns:
            Dict with element identification info:
            {
                "found": bool,
                "element_text": str,  # Exact text for browser_click
                "element_type": str,  # button, link, div, etc.
                "aria_label": str,    # aria-label if visible
                "css_selector_hint": str,
                "confidence": str,    # high/medium/low
                "notes": str
            }
        """

        system_prompt = """You are a browser automation assistant helping to click UI elements.

Given a screenshot, identify the target element and provide:
1. The EXACT text visible on/in the element (for text-based clicking)
2. A CSS selector if you can determine it
3. Confidence level (high/medium/low)

If there are multiple similar elements, identify the most likely target.
For LinkedIn specifically:
- "Easy Apply" is usually a BLUE button in the job details panel (right side)
- Grey "Apply" buttons redirect externally (different from Easy Apply)
- The Easy Apply button is typically near the job title at the top of the details panel

Respond with JSON only:
{
    "found": true/false,
    "element_text": "exact button/link text",
    "element_type": "button/link/div/input",
    "aria_label": "aria-label if visible or guessed",
    "css_selector_hint": "best guess CSS selector",
    "confidence": "high/medium/low",
    "notes": "any relevant observations"
}"""

        user_content = [
            {
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": "image/png",
                    "data": screenshot_base64
                }
            },
            {
                "type": "text",
                "text": f"Find this element to click: {target_description}"
                       + (f"\nContext: {context}" if context else "")
            }
        ]

        try:
            response = await self.client.messages.create(
                model=self.model,
                max_tokens=self.max_tokens,
                system=system_prompt,
                messages=[{"role": "user", "content": user_content}]
            )

            content = response.content[0].text.strip()

            # Handle markdown code blocks if present
            if content.startswith("```"):
                content = content.split("```")[1]
                if content.startswith("json"):
                    content = content[4:]
                content = content.strip()

            result = json.loads(content)

            logger.info(
                f"[VISUAL-CLICK] Identified element: {result.get('element_text')} "
                f"(type: {result.get('element_type')}, confidence: {result.get('confidence')})"
            )

            return result

        except json.JSONDecodeError as e:
            logger.error(f"[VISUAL-CLICK] Failed to parse response: {e}")
            return {
                "found": False,
                "error": f"Invalid JSON response: {e}"
            }
        except Exception as e:
            logger.error(f"[VISUAL-CLICK] Failed to identify element: {e}")
            return {
                "found": False,
                "error": str(e)
            }

    async def get_click_coordinates(
        self,
        screenshot_base64: str,
        target_description: str,
        viewport_size: Tuple[int, int] = (1920, 1080)
    ) -> Dict[str, Any]:
        """
        Get exact coordinates to click using vision.

        Use this as fallback when element-based clicking fails.

        Args:
            screenshot_base64: Base64 encoded screenshot
            target_description: What to click
            viewport_size: Browser viewport dimensions for coordinate scaling

        Returns:
            Dict with x, y coordinates:
            {
                "found": bool,
                "x": int,
                "y": int,
                "confidence": str,
                "element_description": str
            }
        """

        system_prompt = f"""You are a browser automation assistant.

Given a screenshot, find the target element and return the EXACT pixel coordinates to click.

The screenshot represents a viewport of {viewport_size[0]}x{viewport_size[1]} pixels.
Return the CENTER coordinates of the target element.

For LinkedIn Easy Apply:
- Look for a BLUE button with white text "Easy Apply"
- Usually in the right panel (job details), near the top
- NOT the grey badge on job cards in the left list

Respond with JSON only:
{{
    "found": true/false,
    "x": pixel_x_coordinate,
    "y": pixel_y_coordinate,
    "confidence": "high/medium/low",
    "element_description": "what you found"
}}"""

        user_content = [
            {
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": "image/png",
                    "data": screenshot_base64
                }
            },
            {
                "type": "text",
                "text": f"Find and return coordinates for: {target_description}"
            }
        ]

        try:
            response = await self.client.messages.create(
                model=self.model,
                max_tokens=300,
                system=system_prompt,
                messages=[{"role": "user", "content": user_content}]
            )

            content = response.content[0].text.strip()

            # Handle markdown code blocks if present
            if content.startswith("```"):
                content = content.split("```")[1]
                if content.startswith("json"):
                    content = content[4:]
                content = content.strip()

            result = json.loads(content)

            if result.get("found"):
                logger.info(
                    f"[VISUAL-CLICK] Found coordinates: ({result['x']}, {result['y']}) "
                    f"for '{result.get('element_description')}' "
                    f"(confidence: {result.get('confidence')})"
                )
            else:
                logger.warning(f"[VISUAL-CLICK] Could not find coordinates for: {target_description}")

            return result

        except json.JSONDecodeError as e:
            logger.error(f"[VISUAL-CLICK] Failed to parse coordinates response: {e}")
            return {
                "found": False,
                "error": f"Invalid JSON response: {e}"
            }
        except Exception as e:
            logger.error(f"[VISUAL-CLICK] Failed to get coordinates: {e}")
            return {
                "found": False,
                "error": str(e)
            }

    async def diagnose_form(
        self,
        screenshot_base64: str,
        context: str = ""
    ) -> Dict[str, Any]:
        """
        Diagnose why a form isn't progressing.

        Identifies empty required fields, validation errors, and suggests
        values to fill in (especially for LinkedIn Easy Apply experience questions).

        Args:
            screenshot_base64: Base64 encoded screenshot (PNG)
            context: Additional context about the form

        Returns:
            {
                "diagnosis": "brief explanation of what's blocking progress",
                "empty_fields": [
                    {"label": "field label text", "suggested_value": "value to enter"}
                ],
                "validation_errors": ["error message 1", ...],
                "next_action": "what to do next"
            }
        """

        system_prompt = f"""You are analyzing a web form to diagnose why it's stuck and not progressing.

CONTEXT: {context if context else "Form appears stuck"}

Look for:
1. Empty required fields (marked with * or showing validation errors)
2. Validation error messages (red text, alert icons)
3. The state of the Next/Submit/Continue button
4. Any modal or dialog that might be blocking

For LinkedIn Easy Apply experience fields, suggest reasonable values:
- "How many years of experience with X?" → suggest "3" or "5" (whole numbers)
- Yes/No questions → suggest "Yes" if it seems beneficial
- Skill proficiency → suggest "Advanced" or "Intermediate"

IMPORTANT: Focus on fields that are visually empty or showing errors.

Respond with JSON only:
{{
    "diagnosis": "brief explanation (e.g., '4 empty required fields with validation errors')",
    "empty_fields": [
        {{"label": "exact field label text as shown", "suggested_value": "value to enter"}}
    ],
    "validation_errors": ["error message 1"],
    "next_action": "fill empty fields then click Next"
}}"""

        user_content = [
            {
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": "image/png",
                    "data": screenshot_base64
                }
            },
            {
                "type": "text",
                "text": "Analyze this form and identify what's preventing progress. Find all empty required fields."
            }
        ]

        try:
            response = await self.client.messages.create(
                model=self.model,
                max_tokens=800,  # Need more tokens for form analysis
                system=system_prompt,
                messages=[{"role": "user", "content": user_content}]
            )

            content = response.content[0].text.strip()

            # Handle markdown code blocks if present
            if content.startswith("```"):
                content = content.split("```")[1]
                if content.startswith("json"):
                    content = content[4:]
                content = content.strip()

            result = json.loads(content)

            logger.info(
                f"[VISUAL-CLICK] Form diagnosis: {result.get('diagnosis')} | "
                f"Empty fields: {len(result.get('empty_fields', []))}"
            )

            return result

        except json.JSONDecodeError as e:
            logger.error(f"[VISUAL-CLICK] Failed to parse form diagnosis: {e}")
            return {
                "diagnosis": "Failed to parse response",
                "empty_fields": [],
                "error": f"Invalid JSON: {e}"
            }
        except Exception as e:
            logger.error(f"[VISUAL-CLICK] Form diagnosis failed: {e}")
            return {
                "diagnosis": "Analysis failed",
                "empty_fields": [],
                "error": str(e)
            }


# Singleton instance
_assistant: Optional[VisualClickAssistant] = None


def get_visual_click_assistant() -> VisualClickAssistant:
    """Get the visual click assistant singleton."""
    global _assistant
    if _assistant is None:
        _assistant = VisualClickAssistant()
    return _assistant
