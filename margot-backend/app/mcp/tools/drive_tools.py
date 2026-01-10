"""Google Drive MCP tools for file and folder operations."""

import io
import logging
import mimetypes
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Any
from pathlib import Path

from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload, MediaIoBaseDownload
from googleapiclient.errors import HttpError
from google.oauth2.credentials import Credentials

logger = logging.getLogger(__name__)


class DriveTools:
    """Google Drive API tools for MCP server."""

    # Common MIME types
    MIME_TYPES = {
        'folder': 'application/vnd.google-apps.folder',
        'doc': 'application/vnd.google-apps.document',
        'sheet': 'application/vnd.google-apps.spreadsheet',
        'slide': 'application/vnd.google-apps.presentation',
        'pdf': 'application/pdf',
        'text': 'text/plain',
        'csv': 'text/csv',
    }

    # Export formats for Google Workspace files
    EXPORT_FORMATS = {
        'doc': {
            'text': 'text/plain',
            'html': 'text/html',
            'pdf': 'application/pdf',
            'docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
        },
        'sheet': {
            'csv': 'text/csv',
            'pdf': 'application/pdf',
            'xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        }
    }

    def __init__(self, credentials: Credentials):
        """
        Initialize Drive service with credentials.

        Args:
            credentials: Google OAuth2 credentials
        """
        self.service = build('drive', 'v3', credentials=credentials)

    # ========================================
    # File Search & Listing
    # ========================================

    def search_files(
        self,
        query: str,
        max_results: int = 20,
        order_by: str = "modifiedTime desc"
    ) -> Dict[str, Any]:
        """
        Search files in Google Drive.

        Args:
            query: Search query using Drive API query syntax
                Examples:
                - "name contains 'report'"
                - "mimeType='application/pdf'"
                - "starred = true"
                - "modifiedTime > '2024-01-01T00:00:00'"
            max_results: Maximum number of results (1-100)
            order_by: Sort order (modifiedTime desc, name, createdTime desc, etc.)

        Returns:
            Dict with files list and metadata
        """
        try:
            # Ensure max_results is within bounds
            max_results = max(1, min(100, max_results))

            # Execute search
            results = self.service.files().list(
                q=query,
                pageSize=max_results,
                orderBy=order_by,
                fields="nextPageToken, files(id, name, mimeType, size, modifiedTime, "
                       "createdTime, owners, webViewLink, iconLink, parents, starred, "
                       "webContentLink, description)"
            ).execute()

            files = results.get('files', [])

            logger.info(f"Drive search '{query}': {len(files)} files found")

            return {
                "files": files,
                "result_count": len(files),
                "next_page_token": results.get('nextPageToken')
            }

        except HttpError as e:
            logger.error(f"Drive API error in search_files: {e}")
            raise

    def list_files_in_folder(
        self,
        folder_id: str,
        max_results: int = 20,
        order_by: str = "name"
    ) -> Dict[str, Any]:
        """
        List files in a specific folder.

        Args:
            folder_id: Google Drive folder ID
            max_results: Maximum number of results
            order_by: Sort order

        Returns:
            Dict with files list
        """
        try:
            # Build query for files in folder
            query = f"'{folder_id}' in parents and trashed = false"

            return self.search_files(query, max_results, order_by)

        except HttpError as e:
            logger.error(f"Drive API error in list_files_in_folder: {e}")
            raise

    def list_recent_files(
        self,
        max_results: int = 20,
        days: int = 7
    ) -> Dict[str, Any]:
        """
        List recently modified files.

        Args:
            max_results: Maximum number of results
            days: Number of days to look back

        Returns:
            Dict with files list
        """
        try:
            # Calculate date threshold
            date_threshold = datetime.utcnow() - timedelta(days=days)
            date_str = date_threshold.strftime('%Y-%m-%dT%H:%M:%S')

            # Build query for recent files
            query = f"modifiedTime > '{date_str}' and trashed = false"

            return self.search_files(query, max_results, "modifiedTime desc")

        except HttpError as e:
            logger.error(f"Drive API error in list_recent_files: {e}")
            raise

    # ========================================
    # File Reading & Metadata
    # ========================================

    def get_file_metadata(
        self,
        file_id: str,
        include_permissions: bool = False
    ) -> Dict[str, Any]:
        """
        Get detailed metadata for a file.

        Args:
            file_id: Google Drive file ID
            include_permissions: Include sharing permissions

        Returns:
            Dict with file metadata
        """
        try:
            fields = "id, name, mimeType, size, createdTime, modifiedTime, owners, " \
                    "parents, webViewLink, webContentLink, iconLink, description, " \
                    "starred, trashed, version, headRevisionId"

            if include_permissions:
                fields += ", permissions"

            file_metadata = self.service.files().get(
                fileId=file_id,
                fields=fields
            ).execute()

            logger.info(f"Retrieved metadata for file {file_id}")

            return file_metadata

        except HttpError as e:
            logger.error(f"Drive API error in get_file_metadata: {e}")
            raise

    def read_file_content(
        self,
        file_id: str,
        mime_type: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Read content of a file (Google Docs, Sheets, text files).

        Args:
            file_id: Google Drive file ID
            mime_type: Export MIME type for Google Workspace files
                - Google Docs: 'text/plain', 'text/html', 'application/pdf'
                - Google Sheets: 'text/csv', 'application/pdf'

        Returns:
            Dict with file content
        """
        try:
            # Get file metadata to determine type
            metadata = self.service.files().get(
                fileId=file_id,
                fields='mimeType, name, size'
            ).execute()

            file_mime_type = metadata['mimeType']
            file_name = metadata['name']

            # Handle Google Workspace files (need export)
            if file_mime_type.startswith('application/vnd.google-apps'):
                # Use provided mime_type or default
                if not mime_type:
                    if 'document' in file_mime_type:
                        mime_type = 'text/plain'
                    elif 'spreadsheet' in file_mime_type:
                        mime_type = 'text/csv'
                    else:
                        mime_type = 'text/plain'

                # Export the file
                request = self.service.files().export_media(
                    fileId=file_id,
                    mimeType=mime_type
                )
                content_bytes = request.execute()
                content = content_bytes.decode('utf-8', errors='ignore')

            else:
                # Regular file - download directly
                request = self.service.files().get_media(fileId=file_id)
                fh = io.BytesIO()
                downloader = MediaIoBaseDownload(fh, request)

                done = False
                while not done:
                    status, done = downloader.next_chunk()

                content_bytes = fh.getvalue()

                # Try to decode as text
                try:
                    content = content_bytes.decode('utf-8')
                except UnicodeDecodeError:
                    # Binary file - return base64
                    import base64
                    content = base64.b64encode(content_bytes).decode('ascii')
                    mime_type = 'application/octet-stream'

            logger.info(f"Read content from file {file_id} ({file_name})")

            return {
                "content": content,
                "mime_type": mime_type or file_mime_type,
                "file_name": file_name,
                "size": len(content)
            }

        except HttpError as e:
            logger.error(f"Drive API error in read_file_content: {e}")
            raise

    def export_google_doc(
        self,
        file_id: str,
        format: str = "text"
    ) -> Dict[str, Any]:
        """
        Export a Google Doc in specified format.

        Args:
            file_id: Google Doc file ID
            format: Export format (text, html, pdf, docx)

        Returns:
            Dict with exported content
        """
        try:
            # Map format to MIME type
            format_map = {
                'text': 'text/plain',
                'html': 'text/html',
                'pdf': 'application/pdf',
                'docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
            }

            mime_type = format_map.get(format, 'text/plain')

            # Export the document
            request = self.service.files().export_media(
                fileId=file_id,
                mimeType=mime_type
            )
            content_bytes = request.execute()

            # Handle based on format
            if format in ['text', 'html']:
                content = content_bytes.decode('utf-8', errors='ignore')
            else:
                # Binary formats - return base64
                import base64
                content = base64.b64encode(content_bytes).decode('ascii')

            logger.info(f"Exported document {file_id} as {format}")

            return {
                "content": content,
                "format": format,
                "mime_type": mime_type,
                "size": len(content_bytes)
            }

        except HttpError as e:
            logger.error(f"Drive API error in export_google_doc: {e}")
            raise

    # ========================================
    # File Operations
    # ========================================

    def download_file(
        self,
        file_id: str,
        destination_path: str
    ) -> Dict[str, Any]:
        """
        Download a file to local filesystem.

        Args:
            file_id: Google Drive file ID
            destination_path: Local path to save file

        Returns:
            Dict with download status
        """
        try:
            # Get file metadata
            metadata = self.service.files().get(
                fileId=file_id,
                fields='name, mimeType, size'
            ).execute()

            file_name = metadata['name']
            file_mime_type = metadata['mimeType']

            # Ensure destination path
            dest_path = Path(destination_path)
            if dest_path.is_dir():
                dest_path = dest_path / file_name

            # Download file
            if file_mime_type.startswith('application/vnd.google-apps'):
                # Google Workspace file - export as PDF
                export_mime_type = 'application/pdf'
                request = self.service.files().export_media(
                    fileId=file_id,
                    mimeType=export_mime_type
                )

                # Update extension if needed
                if not str(dest_path).endswith('.pdf'):
                    dest_path = dest_path.with_suffix('.pdf')
            else:
                # Regular file
                request = self.service.files().get_media(fileId=file_id)

            # Download to file
            with open(dest_path, 'wb') as fh:
                downloader = MediaIoBaseDownload(fh, request)
                done = False
                while not done:
                    status, done = downloader.next_chunk()
                    if status:
                        logger.debug(f"Download {int(status.progress() * 100)}%")

            file_size = dest_path.stat().st_size

            logger.info(f"Downloaded file {file_id} to {dest_path}")

            return {
                "success": True,
                "file_path": str(dest_path),
                "file_name": dest_path.name,
                "size": file_size,
                "mime_type": file_mime_type
            }

        except HttpError as e:
            logger.error(f"Drive API error in download_file: {e}")
            raise

    def upload_file(
        self,
        file_path: str,
        name: Optional[str] = None,
        parent_folder_id: Optional[str] = None,
        mime_type: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Upload a file to Google Drive.

        Args:
            file_path: Local file path
            name: Name for the file in Drive (defaults to filename)
            parent_folder_id: Folder ID to upload to (defaults to My Drive)
            mime_type: MIME type for the uploaded file. If a Google Workspace type
                (e.g., application/vnd.google-apps.document), the file will be
                converted during upload. If not provided, auto-detected.

        Returns:
            Dict with uploaded file info
        """
        try:
            path = Path(file_path)

            if not path.exists():
                raise FileNotFoundError(f"File not found: {file_path}")

            # Determine name
            file_name = name or path.name

            # Check if requesting conversion to Google Workspace format
            google_workspace_types = [
                'application/vnd.google-apps.document',
                'application/vnd.google-apps.spreadsheet',
                'application/vnd.google-apps.presentation',
            ]

            target_mime_type = None
            source_mime_type = None

            if mime_type and mime_type in google_workspace_types:
                # User wants to convert to Google Workspace format
                target_mime_type = mime_type
                # Detect actual source file type
                source_mime_type, _ = mimetypes.guess_type(file_path)
                source_mime_type = source_mime_type or 'application/octet-stream'
                logger.info(f"Converting {source_mime_type} to {target_mime_type}")
            else:
                # No conversion - use provided or auto-detected type
                if not mime_type:
                    mime_type, _ = mimetypes.guess_type(file_path)
                    mime_type = mime_type or 'application/octet-stream'
                source_mime_type = mime_type

            # Build file metadata
            file_metadata = {'name': file_name}
            if parent_folder_id:
                file_metadata['parents'] = [parent_folder_id]
            if target_mime_type:
                # Set target type for conversion
                file_metadata['mimeType'] = target_mime_type

            # Create media upload with SOURCE file type
            media = MediaFileUpload(
                file_path,
                mimetype=source_mime_type,
                resumable=True
            )

            # Upload file
            file = self.service.files().create(
                body=file_metadata,
                media_body=media,
                fields='id, name, webViewLink, size, mimeType'
            ).execute()

            logger.info(f"Uploaded file {file_name} (ID: {file['id']})")

            return {
                "id": file['id'],
                "name": file['name'],
                "webViewLink": file.get('webViewLink'),
                "size": int(file.get('size', 0)),
                "mime_type": file.get('mimeType')
            }

        except HttpError as e:
            logger.error(f"Drive API error in upload_file: {e}")
            raise

    # ========================================
    # Folder Operations
    # ========================================

    def list_folders(
        self,
        parent_folder_id: Optional[str] = None,
        max_results: int = 20
    ) -> Dict[str, Any]:
        """
        List folders in Drive.

        Args:
            parent_folder_id: Parent folder ID (None for root)
            max_results: Maximum number of results

        Returns:
            Dict with folders list
        """
        try:
            # Build query for folders
            query = f"mimeType='{self.MIME_TYPES['folder']}' and trashed = false"
            if parent_folder_id:
                query += f" and '{parent_folder_id}' in parents"

            results = self.service.files().list(
                q=query,
                pageSize=max_results,
                orderBy='name',
                fields="files(id, name, parents, modifiedTime, createdTime, webViewLink)"
            ).execute()

            folders = results.get('files', [])

            logger.info(f"Listed {len(folders)} folders")

            return {
                "folders": folders,
                "result_count": len(folders)
            }

        except HttpError as e:
            logger.error(f"Drive API error in list_folders: {e}")
            raise

    def create_folder(
        self,
        name: str,
        parent_folder_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Create a new folder.

        Args:
            name: Folder name
            parent_folder_id: Parent folder ID (defaults to My Drive)

        Returns:
            Dict with new folder info
        """
        try:
            # Build folder metadata
            file_metadata = {
                'name': name,
                'mimeType': self.MIME_TYPES['folder']
            }

            if parent_folder_id:
                file_metadata['parents'] = [parent_folder_id]

            # Create folder
            folder = self.service.files().create(
                body=file_metadata,
                fields='id, name, webViewLink'
            ).execute()

            logger.info(f"Created folder '{name}' (ID: {folder['id']})")

            return {
                "id": folder['id'],
                "name": folder['name'],
                "webViewLink": folder.get('webViewLink')
            }

        except HttpError as e:
            logger.error(f"Drive API error in create_folder: {e}")
            raise
