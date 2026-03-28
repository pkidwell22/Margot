"""Unit tests for Google Drive MCP tools."""

import pytest
from unittest.mock import Mock, MagicMock, patch, mock_open
from pathlib import Path
from app.services.google_cloud.tools.drive_tools import DriveTools


@pytest.fixture
def mock_credentials():
    """Create mock OAuth credentials."""
    creds = Mock()
    creds.valid = True
    return creds


@pytest.fixture
def drive_tools(mock_credentials):
    """Create DriveTools instance with mocked credentials."""
    with patch('app.services.google_cloud.tools.drive_tools.build') as mock_build:
        mock_service = MagicMock()
        mock_build.return_value = mock_service
        tools = DriveTools(credentials=mock_credentials)
        tools.service = mock_service
        yield tools


class TestFileSearchAndListing:
    """Tests for file search and listing operations."""

    def test_search_files(self, drive_tools):
        """Test file search with query."""
        # Mock Drive API response
        drive_tools.service.files().list().execute.return_value = {
            'files': [
                {
                    'id': 'file_123',
                    'name': 'test_report.pdf',
                    'mimeType': 'application/pdf',
                    'size': '1024000',
                    'modifiedTime': '2025-01-01T12:00:00Z',
                    'webViewLink': 'https://drive.google.com/file/d/file_123'
                }
            ],
            'nextPageToken': 'token_123'
        }

        # Reset mock after chain setup so we can assert on the production call
        list_mock = drive_tools.service.files().list
        list_mock.reset_mock()

        result = drive_tools.search_files("name contains 'report'", max_results=10)

        assert result['result_count'] == 1
        assert result['files'][0]['name'] == 'test_report.pdf'
        assert result['next_page_token'] == 'token_123'
        list_mock.assert_called_once()

    def test_search_files_max_results_clamping(self, drive_tools):
        """Test that max_results is clamped to 1-100."""
        drive_tools.service.files().list().execute.return_value = {'files': []}

        # Test lower bound
        drive_tools.search_files("test", max_results=0)
        call_args = drive_tools.service.files().list.call_args
        assert call_args[1]['pageSize'] == 1

        # Test upper bound
        drive_tools.search_files("test", max_results=200)
        call_args = drive_tools.service.files().list.call_args
        assert call_args[1]['pageSize'] == 100

    def test_list_files_in_folder(self, drive_tools):
        """Test listing files in a specific folder."""
        drive_tools.service.files().list().execute.return_value = {
            'files': [
                {
                    'id': 'file_456',
                    'name': 'document.docx',
                    'mimeType': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
                }
            ]
        }

        result = drive_tools.list_files_in_folder('folder_789', max_results=20)

        assert result['result_count'] == 1
        assert result['files'][0]['name'] == 'document.docx'
        # Check that the query includes the folder ID
        call_args = drive_tools.service.files().list.call_args
        assert 'folder_789' in call_args[1]['q']

    def test_list_recent_files(self, drive_tools):
        """Test listing recently modified files."""
        drive_tools.service.files().list().execute.return_value = {
            'files': [
                {
                    'id': 'file_recent',
                    'name': 'recent_file.txt',
                    'modifiedTime': '2025-01-15T10:00:00Z'
                }
            ]
        }

        result = drive_tools.list_recent_files(max_results=10, days=7)

        assert result['result_count'] == 1
        # Check that query includes modifiedTime filter
        call_args = drive_tools.service.files().list.call_args
        assert 'modifiedTime >' in call_args[1]['q']


class TestFileReadingAndMetadata:
    """Tests for file reading and metadata operations."""

    def test_get_file_metadata(self, drive_tools):
        """Test getting file metadata."""
        drive_tools.service.files().get().execute.return_value = {
            'id': 'file_meta',
            'name': 'document.pdf',
            'mimeType': 'application/pdf',
            'size': '2048000',
            'createdTime': '2025-01-01T00:00:00Z',
            'modifiedTime': '2025-01-15T12:00:00Z',
            'owners': [{'emailAddress': 'owner@example.com'}],
            'webViewLink': 'https://drive.google.com/file/d/file_meta'
        }

        result = drive_tools.get_file_metadata('file_meta')

        assert result['id'] == 'file_meta'
        assert result['name'] == 'document.pdf'
        assert result['size'] == '2048000'

    def test_get_file_metadata_with_permissions(self, drive_tools):
        """Test getting file metadata with permissions."""
        drive_tools.service.files().get().execute.return_value = {
            'id': 'file_perm',
            'name': 'shared.pdf',
            'permissions': [
                {'role': 'owner', 'emailAddress': 'owner@example.com'},
                {'role': 'reader', 'emailAddress': 'reader@example.com'}
            ]
        }

        result = drive_tools.get_file_metadata('file_perm', include_permissions=True)

        assert 'permissions' in result
        assert len(result['permissions']) == 2

    def test_read_file_content_text_file(self, drive_tools):
        """Test reading plain text file content."""
        # Mock file metadata
        drive_tools.service.files().get().execute.return_value = {
            'mimeType': 'text/plain',
            'name': 'test.txt',
            'size': '100'
        }

        # Mock file download
        mock_request = Mock()
        drive_tools.service.files().get_media.return_value = mock_request

        mock_fh = Mock()
        mock_fh.getvalue.return_value = b'Test file content'

        with patch('app.services.google_cloud.tools.drive_tools.io.BytesIO', return_value=mock_fh):
            with patch('app.services.google_cloud.tools.drive_tools.MediaIoBaseDownload') as mock_downloader:
                mock_downloader.return_value.next_chunk.return_value = (None, True)

                result = drive_tools.read_file_content('file_text')

                assert result['content'] == 'Test file content'
                assert result['file_name'] == 'test.txt'

    def test_read_file_content_google_doc(self, drive_tools):
        """Test reading Google Doc content (export)."""
        # Mock file metadata
        drive_tools.service.files().get().execute.return_value = {
            'mimeType': 'application/vnd.google-apps.document',
            'name': 'My Document',
            'size': '0'
        }

        # Mock export
        drive_tools.service.files().export_media().execute.return_value = b'Exported document content'

        result = drive_tools.read_file_content('doc_id')

        assert result['content'] == 'Exported document content'
        assert result['mime_type'] == 'text/plain'  # Default export format

    def test_export_google_doc_as_text(self, drive_tools):
        """Test exporting Google Doc as plain text."""
        drive_tools.service.files().export_media().execute.return_value = b'Document text content'

        result = drive_tools.export_google_doc('doc_export', format='text')

        assert result['content'] == 'Document text content'
        assert result['format'] == 'text'
        assert result['mime_type'] == 'text/plain'

    def test_export_google_doc_as_pdf(self, drive_tools):
        """Test exporting Google Doc as PDF (binary)."""
        drive_tools.service.files().export_media().execute.return_value = b'PDF binary data'

        result = drive_tools.export_google_doc('doc_pdf', format='pdf')

        assert 'content' in result
        assert result['format'] == 'pdf'
        assert result['mime_type'] == 'application/pdf'
        # PDF is base64 encoded
        assert isinstance(result['content'], str)


class TestFileOperations:
    """Tests for file upload and download operations."""

    def test_download_file(self, drive_tools, tmp_path):
        """Test downloading a file to local filesystem."""
        # Mock file metadata
        drive_tools.service.files().get().execute.return_value = {
            'name': 'downloaded.pdf',
            'mimeType': 'application/pdf',
            'size': '1024'
        }

        # Mock download
        mock_request = Mock()
        drive_tools.service.files().get_media.return_value = mock_request

        dest_path = tmp_path / "downloads"
        dest_path.mkdir()

        with patch('app.services.google_cloud.tools.drive_tools.MediaIoBaseDownload') as mock_downloader:
            mock_instance = Mock()
            mock_instance.next_chunk.return_value = (Mock(progress=lambda: 1.0), True)
            mock_downloader.return_value = mock_instance

            with patch('builtins.open', mock_open()):
                with patch.object(Path, 'is_dir', return_value=True):
                    with patch.object(Path, 'stat') as mock_stat:
                        mock_stat.return_value.st_size = 1024

                        result = drive_tools.download_file('file_download', str(dest_path))

                        assert result['success'] == True
                        assert 'file_path' in result
                        assert result['size'] == 1024

    def test_download_google_doc_exports_as_pdf(self, drive_tools, tmp_path):
        """Test downloading Google Doc exports as PDF."""
        # Mock file metadata for Google Doc
        drive_tools.service.files().get().execute.return_value = {
            'name': 'My Document',
            'mimeType': 'application/vnd.google-apps.document',
            'size': '0'
        }

        # Mock export
        mock_request = Mock()
        drive_tools.service.files().export_media.return_value = mock_request

        dest_path = tmp_path / "doc.pdf"

        with patch('app.services.google_cloud.tools.drive_tools.MediaIoBaseDownload') as mock_downloader:
            mock_instance = Mock()
            mock_instance.next_chunk.return_value = (None, True)
            mock_downloader.return_value = mock_instance

            with patch('builtins.open', mock_open()):
                with patch.object(Path, 'is_dir', return_value=False):
                    with patch.object(Path, 'stat') as mock_stat:
                        mock_stat.return_value.st_size = 2048

                        result = drive_tools.download_file('doc_id', str(dest_path))

                        assert result['success'] == True
                        # Should call export_media for Google Workspace files
                        drive_tools.service.files().export_media.assert_called_once()

    def test_upload_file(self, drive_tools, tmp_path):
        """Test uploading a file to Drive."""
        # Create test file
        test_file = tmp_path / "upload_test.txt"
        test_file.write_text("test content")

        # Mock upload response
        drive_tools.service.files().create().execute.return_value = {
            'id': 'uploaded_file_id',
            'name': 'upload_test.txt',
            'webViewLink': 'https://drive.google.com/file/d/uploaded_file_id',
            'size': '12',
            'mimeType': 'text/plain'
        }

        with patch('app.services.google_cloud.tools.drive_tools.MediaFileUpload') as mock_media:
            result = drive_tools.upload_file(str(test_file))

            assert result['id'] == 'uploaded_file_id'
            assert result['name'] == 'upload_test.txt'
            assert 'webViewLink' in result

    def test_upload_file_with_custom_name_and_folder(self, drive_tools, tmp_path):
        """Test uploading file with custom name and parent folder."""
        test_file = tmp_path / "test.pdf"
        test_file.write_text("pdf content")

        drive_tools.service.files().create().execute.return_value = {
            'id': 'custom_upload',
            'name': 'Custom Name.pdf',
            'size': '11'
        }

        with patch('app.services.google_cloud.tools.drive_tools.MediaFileUpload'):
            result = drive_tools.upload_file(
                str(test_file),
                name="Custom Name.pdf",
                parent_folder_id="folder_parent",
                mime_type="application/pdf"
            )

            # Check that parent was set
            call_args = drive_tools.service.files().create.call_args
            assert 'parents' in call_args[1]['body']
            assert call_args[1]['body']['parents'] == ['folder_parent']

    def test_upload_file_not_found_raises_error(self, drive_tools):
        """Test that uploading non-existent file raises error."""
        with pytest.raises(FileNotFoundError):
            drive_tools.upload_file('/nonexistent/file.txt')


class TestFolderOperations:
    """Tests for folder operations."""

    def test_list_folders(self, drive_tools):
        """Test listing folders."""
        drive_tools.service.files().list().execute.return_value = {
            'files': [
                {
                    'id': 'folder_1',
                    'name': 'My Folder',
                    'mimeType': 'application/vnd.google-apps.folder',
                    'modifiedTime': '2025-01-01T00:00:00Z'
                },
                {
                    'id': 'folder_2',
                    'name': 'Another Folder',
                    'mimeType': 'application/vnd.google-apps.folder',
                    'modifiedTime': '2025-01-02T00:00:00Z'
                }
            ]
        }

        result = drive_tools.list_folders()

        assert result['result_count'] == 2
        assert result['folders'][0]['name'] == 'My Folder'
        # Check that query filters for folders
        call_args = drive_tools.service.files().list.call_args
        assert 'application/vnd.google-apps.folder' in call_args[1]['q']

    def test_list_folders_in_parent(self, drive_tools):
        """Test listing folders within a parent folder."""
        drive_tools.service.files().list().execute.return_value = {
            'files': [
                {
                    'id': 'subfolder_1',
                    'name': 'Subfolder',
                    'mimeType': 'application/vnd.google-apps.folder'
                }
            ]
        }

        result = drive_tools.list_folders(parent_folder_id='parent_folder')

        assert result['result_count'] == 1
        # Check that query includes parent filter
        call_args = drive_tools.service.files().list.call_args
        assert 'parent_folder' in call_args[1]['q']
        assert 'in parents' in call_args[1]['q']

    def test_create_folder(self, drive_tools):
        """Test creating a new folder."""
        drive_tools.service.files().create().execute.return_value = {
            'id': 'new_folder_id',
            'name': 'New Folder',
            'webViewLink': 'https://drive.google.com/drive/folders/new_folder_id'
        }

        result = drive_tools.create_folder('New Folder')

        assert result['id'] == 'new_folder_id'
        assert result['name'] == 'New Folder'
        assert 'webViewLink' in result

        # Check that folder MIME type was set
        call_args = drive_tools.service.files().create.call_args
        assert call_args[1]['body']['mimeType'] == 'application/vnd.google-apps.folder'

    def test_create_folder_in_parent(self, drive_tools):
        """Test creating folder within a parent folder."""
        drive_tools.service.files().create().execute.return_value = {
            'id': 'subfolder_id',
            'name': 'Subfolder',
            'webViewLink': 'https://drive.google.com/drive/folders/subfolder_id'
        }

        result = drive_tools.create_folder('Subfolder', parent_folder_id='parent_123')

        # Check that parent was set
        call_args = drive_tools.service.files().create.call_args
        assert 'parents' in call_args[1]['body']
        assert call_args[1]['body']['parents'] == ['parent_123']


class TestErrorHandling:
    """Tests for error handling."""

    def test_search_files_api_error(self, drive_tools):
        """Test handling of Drive API errors."""
        from googleapiclient.errors import HttpError

        mock_resp = Mock()
        mock_resp.status = 403
        mock_resp.reason = 'Forbidden'

        drive_tools.service.files().list().execute.side_effect = HttpError(
            mock_resp, b'Forbidden'
        )

        with pytest.raises(HttpError):
            drive_tools.search_files('test')

    def test_read_file_content_not_found(self, drive_tools):
        """Test reading non-existent file."""
        from googleapiclient.errors import HttpError

        mock_resp = Mock()
        mock_resp.status = 404

        drive_tools.service.files().get().execute.side_effect = HttpError(
            mock_resp, b'File not found'
        )

        with pytest.raises(HttpError):
            drive_tools.read_file_content('nonexistent_file')
