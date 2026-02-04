"""
Screenshot utilities for Browser Control.
"""

import base64
import json
import logging
import os
import re
from typing import Any, Optional

logger = logging.getLogger(__name__)

_SCREENSHOT_PATH_PATTERN = re.compile(r"save it as\s+(\/\S+\.png)")
_SCREENSHOT_MARKDOWN_PATTERN = re.compile(r"\(([^)]+\.png)\)")


def _read_file_base64(path: str) -> Optional[str]:
    try:
        # TODO: Clean up screenshot files once flow is stable.
        with open(path, "rb") as file_handle:
            return base64.b64encode(file_handle.read()).decode("utf-8")
    except OSError as exc:
        logger.warning(f"[SCREENSHOT] Failed to read screenshot file {path}: {exc}")
        return None


def _extract_from_text(text: str) -> Optional[str]:
    if not text:
        return None

    match = _SCREENSHOT_PATH_PATTERN.search(text)
    if match:
        path = match.group(1)
        if not path.startswith("/"):
            path = os.path.abspath(path)
        if os.path.exists(path):
            return _read_file_base64(path)
        logger.warning(f"[SCREENSHOT] Screenshot path not found: {path}")

    match = _SCREENSHOT_MARKDOWN_PATTERN.search(text)
    if match:
        path = match.group(1)
        if path.startswith("file://"):
            path = path[len("file://") :]
        if not path.startswith("/"):
            path = os.path.abspath(path)
        if os.path.exists(path):
            return _read_file_base64(path)
        logger.warning(f"[SCREENSHOT] Screenshot markdown path not found: {path}")

    stripped = text.strip()
    if "base64," in stripped:
        return stripped.split("base64,", 1)[1]

    if stripped.startswith("["):
        try:
            parsed = json.loads(stripped)
        except json.JSONDecodeError:
            parsed = None
        if isinstance(parsed, list):
            for item in parsed:
                if isinstance(item, dict):
                    if item.get("type") == "image":
                        if item.get("data"):
                            return item["data"]
                        source = item.get("source", {})
                        if source.get("type") == "base64":
                            return source.get("data")
                    if item.get("type") == "text":
                        candidate = _extract_from_text(item.get("text", ""))
                        if candidate:
                            return candidate

    if stripped.endswith(".png") and os.path.exists(stripped):
        return _read_file_base64(stripped)

    if len(stripped) > 100 and " " not in stripped and "###" not in stripped:
        return stripped

    return None


def extract_base64_from_screenshot_result(result: Any) -> Optional[str]:
    """Extract base64 image data from Playwright screenshot result."""
    if not result:
        return None

    if isinstance(result, dict):
        if "content" in result:
            content = result.get("content", "")
            if isinstance(content, list):
                for item in content:
                    if isinstance(item, dict):
                        if item.get("type") == "image":
                            if item.get("data"):
                                return item["data"]
                            source = item.get("source", {})
                            if source.get("type") == "base64":
                                return source.get("data")
                        if item.get("type") == "text":
                            candidate = _extract_from_text(item.get("text", ""))
                            if candidate:
                                return candidate
            elif isinstance(content, dict):
                if content.get("data"):
                    return content["data"]
            elif isinstance(content, str):
                candidate = _extract_from_text(content)
                if candidate:
                    return candidate

        if "result" in result:
            return extract_base64_from_screenshot_result({"content": result["result"]})

    if isinstance(result, str):
        return _extract_from_text(result)

    return None
