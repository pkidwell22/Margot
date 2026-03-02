"""
File Handler for Browser Agent

Uses Desktop Commander to access local files (resume, documents)
and prepare them for browser upload.
"""

import json
import logging
from pathlib import Path
from typing import Optional

from app.mcp.desktop_commander_client import get_desktop_commander_client

logger = logging.getLogger(__name__)

# Common resume file extensions
RESUME_EXTENSIONS = (".pdf", ".docx", ".doc")

# Default resume path - loaded from user profile config
def _get_default_resume_path() -> str:
    """Lazy-load resume path from user_config to avoid circular imports."""
    from app.services.browser_control.user_config import USER_PROFILE
    return USER_PROFILE.get("resume_path", "")


DEFAULT_RESUME_PATH = _get_default_resume_path()

# MIME type mapping
MIME_TYPES = {
    ".pdf": "application/pdf",
    ".doc": "application/msword",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain",
    ".rtf": "application/rtf",
}


class BrowserFileHandler:
    """Handle file operations for browser automation."""

    def _expand_path(self, file_path: str) -> str:
        """Expand ~ to home directory."""
        if file_path.startswith("~"):
            return str(Path.home() / file_path[2:])
        return file_path

    async def get_file_for_upload(self, file_path: str) -> Optional[dict]:
        """
        Get a file from the local filesystem for browser upload.

        Args:
            file_path: Path to file (can use ~ for home directory)

        Returns:
            {
                "path": "/absolute/path/to/file",
                "name": "resume.pdf",
                "size": 12345,
                "mime_type": "application/pdf",
                "exists": True
            }
            or None if file not found
        """
        file_path = self._expand_path(file_path)

        dc = await get_desktop_commander_client()

        try:
            # Check if file exists using get_file_info
            result = await dc.call_tool("get_file_info", {"path": file_path})

            if not result.get("success"):
                logger.error(f"[FILE_HANDLER] File not found: {file_path}")
                return None

            # Parse the content to get file info
            content = result.get("content", "")

            # get_file_info returns JSON-like content
            try:
                # Try to parse as JSON first
                file_info = json.loads(content)
                size = file_info.get("size", 0)
            except json.JSONDecodeError:
                # Fallback: extract size from text content
                size = 0
                if "size:" in content.lower():
                    try:
                        # Look for size in the content
                        import re

                        match = re.search(r"size[:\s]+(\d+)", content, re.IGNORECASE)
                        if match:
                            size = int(match.group(1))
                    except:
                        pass

            # Determine mime type from extension
            ext = Path(file_path).suffix.lower()
            mime_type = MIME_TYPES.get(ext, "application/octet-stream")

            return {
                "path": file_path,
                "name": Path(file_path).name,
                "size": size,
                "mime_type": mime_type,
                "exists": True,
            }

        except Exception as e:
            logger.error(f"[FILE_HANDLER] Failed to get file info for {file_path}: {e}")
            return None

    async def read_document_text(self, file_path: str) -> Optional[str]:
        """
        Read text content from a document (PDF, DOCX, TXT).

        For text files, returns content directly.
        For PDF/DOCX, Desktop Commander may extract text.

        Args:
            file_path: Path to file (can use ~ for home directory)

        Returns:
            Text content of the file, or None on failure
        """
        file_path = self._expand_path(file_path)

        dc = await get_desktop_commander_client()

        try:
            result = await dc.call_tool("read_file", {"path": file_path})

            if result.get("success"):
                content = result.get("content", "")
                logger.info(
                    f"[FILE_HANDLER] Read {len(content)} chars from {Path(file_path).name}"
                )
                return content
            else:
                logger.error(f"[FILE_HANDLER] Failed to read: {result.get('error')}")
                return None

        except Exception as e:
            logger.error(f"[FILE_HANDLER] Failed to read document {file_path}: {e}")
            return None

    async def write_document_text(self, file_path: str, content: str) -> dict:
        """
        Write text content to a local file.

        Args:
            file_path: Target path (can use ~ for home directory)
            content: Text content to write

        Returns:
            Dict with success/error and write metadata
        """
        file_path = self._expand_path(file_path)

        dc = await get_desktop_commander_client()

        try:
            result = await dc.call_tool(
                "write_file", {"path": file_path, "content": content}
            )

            if result.get("success"):
                logger.info(
                    f"[FILE_HANDLER] Wrote {len(content)} chars to {Path(file_path).name}"
                )
                return {
                    "success": True,
                    "path": file_path,
                    "bytes_written": len(content),
                }

            return {
                "success": False,
                "path": file_path,
                "error": result.get("error", "write_failed"),
            }

        except Exception as e:
            logger.error(f"[FILE_HANDLER] Failed to write document {file_path}: {e}")
            return {
                "success": False,
                "path": file_path,
                "error": str(e),
            }

    def get_default_resume(self) -> Optional[str]:
        """
        Get the default configured resume path.

        Returns:
            Default resume path if configured and file exists, None otherwise
        """
        if DEFAULT_RESUME_PATH and Path(DEFAULT_RESUME_PATH).exists():
            logger.info(f"[FILE_HANDLER] Using default resume: {DEFAULT_RESUME_PATH}")
            return DEFAULT_RESUME_PATH
        return None

    async def find_resume(self, search_paths: list[str] = None) -> Optional[str]:
        """
        Find user's resume in common locations.

        Checks default resume first, then searches common locations.

        Args:
            search_paths: Paths to search (defaults to common locations)

        Returns:
            Path to resume file if found, None otherwise
        """
        # Check default resume first
        default = self.get_default_resume()
        if default:
            return default

        if search_paths is None:
            search_paths = [
                "~/Desktop/AI Docs",
                "~/Desktop",
                "~/Documents",
                "~/Downloads",
            ]

        dc = await get_desktop_commander_client()

        for search_path in search_paths:
            expanded = self._expand_path(search_path)

            try:
                result = await dc.call_tool("list_directory", {"path": expanded})

                if result.get("success"):
                    content = result.get("content", "")

                    # Parse directory listing to find resume files
                    # list_directory returns a formatted string with file names
                    lines = content.split("\n")
                    for line in lines:
                        # Extract filename from the line
                        # Format varies, but filename is typically the main content
                        line_lower = line.lower().strip()

                        # Check if this looks like a resume file
                        if "resume" in line_lower or "cv" in line_lower:
                            # Check if it has a valid extension
                            for ext in RESUME_EXTENSIONS:
                                if ext in line_lower:
                                    # Extract the actual filename
                                    # This is a simplification - might need adjustment
                                    # based on actual list_directory output format
                                    parts = line.strip().split()
                                    for part in parts:
                                        if part.lower().endswith(ext):
                                            resume_path = str(Path(expanded) / part)
                                            logger.info(
                                                f"[FILE_HANDLER] Found resume: {resume_path}"
                                            )
                                            return resume_path
                                        # Handle filenames with spaces by joining parts
                                        if (
                                            "resume" in part.lower()
                                            or "cv" in part.lower()
                                        ):
                                            # Try to reconstruct filename
                                            filename = " ".join(parts).strip()
                                            if filename.lower().endswith(
                                                RESUME_EXTENSIONS
                                            ):
                                                resume_path = str(
                                                    Path(expanded) / filename
                                                )
                                                logger.info(
                                                    f"[FILE_HANDLER] Found resume: {resume_path}"
                                                )
                                                return resume_path

            except Exception as e:
                logger.debug(f"[FILE_HANDLER] Error searching {search_path}: {e}")
                continue

        logger.warning("[FILE_HANDLER] No resume found in common locations")
        return None

    async def file_exists(self, file_path: str) -> bool:
        """
        Check if a file exists.

        Args:
            file_path: Path to file (can use ~ for home directory)

        Returns:
            True if file exists, False otherwise
        """
        file_path = self._expand_path(file_path)

        dc = await get_desktop_commander_client()

        try:
            result = await dc.call_tool("get_file_info", {"path": file_path})
            return result.get("success", False)
        except Exception:
            return False


# Singleton instance
_handler: Optional[BrowserFileHandler] = None


async def get_file_handler() -> BrowserFileHandler:
    """Get the singleton BrowserFileHandler instance."""
    global _handler
    if _handler is None:
        _handler = BrowserFileHandler()
    return _handler
