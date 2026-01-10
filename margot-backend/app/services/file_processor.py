"""File processing service for content extraction and validation."""
import logging
import mimetypes
from pathlib import Path
from typing import Optional, Dict, Any, Tuple
from datetime import datetime, timezone, timedelta
import uuid
import aiofiles
import aiofiles.os

from fastapi import HTTPException, UploadFile

logger = logging.getLogger(__name__)


class FileValidator:
    """Validates uploaded files for security."""

    MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB

    ALLOWED_MIME_TYPES = {
        'text/plain',
        'text/markdown',
        'text/x-markdown',
        'application/json',
        'text/csv',
        'text/javascript',
        'application/javascript',
        'text/x-python',
        'application/x-python-code',
        'text/x-typescript',
        'application/pdf',
        'image/png',
        'image/jpeg',
        'image/gif',
        'image/webp',
        'application/zip',
        'application/x-zip-compressed',
    }

    ALLOWED_EXTENSIONS = {
        '.txt', '.md', '.json', '.csv',
        '.py', '.js', '.ts', '.tsx', '.jsx',
        '.pdf', '.png', '.jpg', '.jpeg', '.gif', '.webp',
        '.zip'
    }

    # Extension to MIME type mapping for common files
    EXTENSION_MIME_MAP = {
        '.txt': 'text/plain',
        '.md': 'text/markdown',
        '.json': 'application/json',
        '.csv': 'text/csv',
        '.py': 'text/x-python',
        '.js': 'text/javascript',
        '.ts': 'text/x-typescript',
        '.tsx': 'text/x-typescript',
        '.jsx': 'text/javascript',
        '.pdf': 'application/pdf',
        '.png': 'image/png',
        '.jpg': 'image/jpeg',
        '.jpeg': 'image/jpeg',
        '.gif': 'image/gif',
        '.webp': 'image/webp',
        '.zip': 'application/zip',
    }

    @classmethod
    def validate_file(cls, filename: str, content_type: Optional[str], file_size: int) -> None:
        """
        Validate uploaded file for security.

        Args:
            filename: Original filename
            content_type: MIME type from upload
            file_size: Size in bytes

        Raises:
            HTTPException(400) if validation fails
        """
        # Check file size
        if file_size > cls.MAX_FILE_SIZE:
            raise HTTPException(
                status_code=400,
                detail=f"File too large. Max size: {cls.MAX_FILE_SIZE / (1024 * 1024):.0f}MB"
            )

        # Check for null bytes in filename (security)
        if '\x00' in filename:
            raise HTTPException(
                status_code=400,
                detail="Invalid filename"
            )

        # Check extension
        ext = Path(filename).suffix.lower()
        if ext not in cls.ALLOWED_EXTENSIONS:
            raise HTTPException(
                status_code=400,
                detail=f"File extension not allowed: {ext}"
            )

        # Validate content type if provided, but also accept based on extension
        if content_type:
            normalized_type = content_type.split(';')[0].strip().lower()
            expected_type = cls.EXTENSION_MIME_MAP.get(ext)

            # Allow if content type matches any allowed type or expected type for extension
            if normalized_type not in cls.ALLOWED_MIME_TYPES and normalized_type != expected_type:
                # Be lenient - if extension is allowed, accept the file
                logger.warning(f"MIME type mismatch: got {normalized_type}, expected {expected_type} for {ext}")

    @classmethod
    def get_mime_type(cls, filename: str, content_type: Optional[str]) -> str:
        """Get MIME type from extension or provided content type."""
        ext = Path(filename).suffix.lower()
        return cls.EXTENSION_MIME_MAP.get(ext, content_type or 'application/octet-stream')


class FileProcessor:
    """Processes uploaded files for content extraction."""

    # Upload directory
    UPLOAD_DIR = Path("/tmp/margot-uploads")

    # Maximum text content to extract (10K chars)
    MAX_TEXT_CONTENT = 10000

    # Preview text length
    PREVIEW_LENGTH = 500

    def __init__(self):
        """Initialize file processor and ensure upload directory exists."""
        self.upload_dir = self.UPLOAD_DIR

    async def ensure_upload_dir(self) -> None:
        """Create upload directory if it doesn't exist."""
        try:
            await aiofiles.os.makedirs(str(self.upload_dir), exist_ok=True)
        except Exception as e:
            logger.error(f"Failed to create upload directory: {e}")
            raise HTTPException(
                status_code=500,
                detail="Failed to initialize file storage"
            )

    async def save_file(self, file: UploadFile, user_id: str) -> Tuple[str, Path]:
        """
        Save uploaded file to disk.

        Args:
            file: Uploaded file
            user_id: User ID for organization

        Returns:
            Tuple of (file_id, file_path)
        """
        await self.ensure_upload_dir()

        # Generate unique file ID
        file_id = str(uuid.uuid4())

        # Create user-specific subdirectory
        user_dir = self.upload_dir / user_id
        try:
            await aiofiles.os.makedirs(str(user_dir), exist_ok=True)
        except Exception as e:
            logger.error(f"Failed to create user directory: {e}")
            raise HTTPException(
                status_code=500,
                detail="Failed to save file"
            )

        # Sanitize filename and create unique path
        safe_filename = self._sanitize_filename(file.filename or "unnamed")
        file_path = user_dir / f"{file_id}_{safe_filename}"

        # Save file
        try:
            async with aiofiles.open(file_path, 'wb') as f:
                content = await file.read()
                await f.write(content)

            logger.info(f"[FILE_UPLOAD] Saved file: {file_path} ({len(content)} bytes)")
            return file_id, file_path

        except Exception as e:
            logger.error(f"Failed to save file: {e}")
            raise HTTPException(
                status_code=500,
                detail="Failed to save file"
            )

    async def extract_content(self, file_path: Path, mime_type: str) -> Dict[str, Any]:
        """
        Extract text content and metadata from file.

        Args:
            file_path: Path to saved file
            mime_type: MIME type of file

        Returns:
            Dict with text_content, preview_text, and metadata
        """
        result = {
            "text_content": None,
            "preview_text": None,
            "metadata": {
                "extracted_at": datetime.now(timezone.utc).isoformat(),
            }
        }

        try:
            if mime_type.startswith('text/') or mime_type in ['application/json', 'application/javascript']:
                result = await self._extract_text_content(file_path, result)

            elif mime_type == 'application/pdf':
                result = await self._extract_pdf_content(file_path, result)

            elif mime_type.startswith('image/'):
                result = await self._extract_image_metadata(file_path, mime_type, result)

            elif mime_type in ['application/zip', 'application/x-zip-compressed']:
                result = await self._extract_zip_info(file_path, result)

            else:
                # Unknown type - just record that we can't extract content
                result["metadata"]["extraction_note"] = "Content extraction not supported for this file type"

        except Exception as e:
            logger.warning(f"Content extraction failed for {file_path}: {e}")
            result["metadata"]["extraction_error"] = str(e)

        return result

    async def _extract_text_content(self, file_path: Path, result: Dict) -> Dict:
        """Extract content from text-based files."""
        try:
            async with aiofiles.open(file_path, 'r', encoding='utf-8') as f:
                content = await f.read()

            # Truncate if needed
            if len(content) > self.MAX_TEXT_CONTENT:
                result["text_content"] = content[:self.MAX_TEXT_CONTENT] + "\n... [truncated]"
                result["metadata"]["truncated"] = True
                result["metadata"]["original_length"] = len(content)
            else:
                result["text_content"] = content

            # Create preview
            result["preview_text"] = content[:self.PREVIEW_LENGTH]
            if len(content) > self.PREVIEW_LENGTH:
                result["preview_text"] += "..."

            # Count lines
            result["metadata"]["line_count"] = content.count('\n') + 1

        except UnicodeDecodeError:
            # Try with different encoding
            try:
                async with aiofiles.open(file_path, 'r', encoding='latin-1') as f:
                    content = await f.read()
                result["text_content"] = content[:self.MAX_TEXT_CONTENT]
                result["preview_text"] = content[:self.PREVIEW_LENGTH]
                result["metadata"]["encoding"] = "latin-1"
            except Exception:
                result["metadata"]["extraction_error"] = "Unable to decode file content"

        return result

    async def _extract_pdf_content(self, file_path: Path, result: Dict) -> Dict:
        """Extract content from PDF files."""
        try:
            # Try to import PyPDF2
            from PyPDF2 import PdfReader

            reader = PdfReader(str(file_path))
            text_parts = []

            result["metadata"]["page_count"] = len(reader.pages)

            for page_num, page in enumerate(reader.pages):
                try:
                    text = page.extract_text()
                    if text:
                        text_parts.append(f"--- Page {page_num + 1} ---\n{text}")
                except Exception as e:
                    text_parts.append(f"--- Page {page_num + 1} --- [extraction failed: {e}]")

            full_text = "\n\n".join(text_parts)

            # Truncate if needed
            if len(full_text) > self.MAX_TEXT_CONTENT:
                result["text_content"] = full_text[:self.MAX_TEXT_CONTENT] + "\n... [truncated]"
                result["metadata"]["truncated"] = True
            else:
                result["text_content"] = full_text

            result["preview_text"] = full_text[:self.PREVIEW_LENGTH]
            if len(full_text) > self.PREVIEW_LENGTH:
                result["preview_text"] += "..."

        except ImportError:
            result["metadata"]["extraction_error"] = "PDF extraction not available (PyPDF2 not installed)"
        except Exception as e:
            result["metadata"]["extraction_error"] = f"PDF extraction failed: {str(e)}"

        return result

    async def _extract_image_metadata(self, file_path: Path, mime_type: str, result: Dict) -> Dict:
        """Extract metadata from images and include base64 data for Nano Banana editing."""
        import base64

        try:
            from PIL import Image

            with Image.open(file_path) as img:
                result["metadata"]["width"] = img.width
                result["metadata"]["height"] = img.height
                result["metadata"]["format"] = img.format
                result["metadata"]["mode"] = img.mode

                # Extract EXIF if available
                if hasattr(img, '_getexif') and img._getexif():
                    exif = img._getexif()
                    if exif:
                        result["metadata"]["has_exif"] = True

            # Read the raw image data as base64 for Nano Banana image editing
            async with aiofiles.open(file_path, 'rb') as f:
                image_bytes = await f.read()
                base64_data = base64.b64encode(image_bytes).decode('utf-8')

            # Store base64 in text_content for Nano Banana to use
            # The frontend will pass this to the image editing API
            result["text_content"] = base64_data
            result["metadata"]["is_base64_image"] = True
            result["metadata"]["base64_length"] = len(base64_data)

            # Create a preview description
            result["preview_text"] = f"Image: {file_path.name} ({result['metadata'].get('width', '?')}x{result['metadata'].get('height', '?')})"

            logger.info(f"[FILE_UPLOAD] Extracted base64 image data: {len(base64_data)} chars")

        except ImportError:
            result["metadata"]["extraction_error"] = "Image processing not available (Pillow not installed)"
            result["text_content"] = f"[Image file: {file_path.name}]"
            result["preview_text"] = f"Image: {file_path.name}"
        except Exception as e:
            result["metadata"]["extraction_error"] = f"Image processing failed: {str(e)}"
            result["text_content"] = f"[Image file: {file_path.name}]"
            result["preview_text"] = f"Image: {file_path.name}"

        return result

    async def _extract_zip_info(self, file_path: Path, result: Dict) -> Dict:
        """Extract file listing from ZIP archives."""
        try:
            import zipfile

            with zipfile.ZipFile(file_path, 'r') as zf:
                file_list = zf.namelist()
                result["metadata"]["file_count"] = len(file_list)
                result["metadata"]["files"] = file_list[:100]  # Limit to first 100

                # Calculate total uncompressed size
                total_size = sum(info.file_size for info in zf.infolist())
                result["metadata"]["uncompressed_size"] = total_size

            # Create content description
            files_preview = "\n".join(f"  - {f}" for f in file_list[:20])
            if len(file_list) > 20:
                files_preview += f"\n  ... and {len(file_list) - 20} more files"

            result["text_content"] = (
                f"[ZIP Archive: {file_path.name}]\n"
                f"Contains {len(file_list)} files:\n{files_preview}"
            )
            result["preview_text"] = f"ZIP archive with {len(file_list)} files"

        except Exception as e:
            result["metadata"]["extraction_error"] = f"ZIP extraction failed: {str(e)}"
            result["text_content"] = f"[ZIP Archive: {file_path.name}]"
            result["preview_text"] = f"ZIP archive: {file_path.name}"

        return result

    async def delete_file(self, file_path: Path) -> bool:
        """Delete a file from disk."""
        try:
            if file_path.exists():
                await aiofiles.os.remove(str(file_path))
                logger.info(f"[FILE_DELETE] Deleted file: {file_path}")
                return True
            return False
        except Exception as e:
            logger.error(f"Failed to delete file {file_path}: {e}")
            return False

    async def cleanup_expired_files(self, hours: int = 24) -> int:
        """
        Delete files older than specified hours.

        Args:
            hours: Hours after which files expire (default 24)

        Returns:
            Number of files deleted
        """
        cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
        deleted_count = 0

        try:
            if not self.upload_dir.exists():
                return 0

            for user_dir in self.upload_dir.iterdir():
                if user_dir.is_dir():
                    for file_path in user_dir.iterdir():
                        if file_path.is_file():
                            stat = file_path.stat()
                            file_time = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc)
                            if file_time < cutoff:
                                await self.delete_file(file_path)
                                deleted_count += 1

                    # Remove empty user directories
                    try:
                        user_dir.rmdir()  # Only succeeds if empty
                    except OSError:
                        pass  # Directory not empty

            logger.info(f"[FILE_CLEANUP] Removed {deleted_count} expired files")
            return deleted_count

        except Exception as e:
            logger.error(f"File cleanup failed: {e}")
            return deleted_count

    def _sanitize_filename(self, filename: str) -> str:
        """Sanitize filename for safe storage."""
        # Remove path separators and null bytes
        safe_name = filename.replace('/', '_').replace('\\', '_').replace('\x00', '')
        # Limit length
        if len(safe_name) > 200:
            ext = Path(safe_name).suffix
            safe_name = safe_name[:200-len(ext)] + ext
        return safe_name


# Global instance
file_processor = FileProcessor()
