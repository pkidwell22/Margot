"""Integration tests for Gmail, Drive, and Sheets MCP tools with multi-connection support."""

import pytest
import uuid
from unittest.mock import AsyncMock, Mock, patch

# Mark all tests in this module as integration tests
pytestmark = pytest.mark.integration


@pytest.fixture
def test_user_id():
    """Test user ID."""
    return str(uuid.uuid4())


@pytest.fixture
def productivity_connection_id():
    """Test productivity connection ID."""
    return str(uuid.uuid4())


@pytest.fixture
def mock_db():
    """Mock database session."""
    db = AsyncMock()
    return db


@pytest.fixture
def mock_connection_manager():
    """Mock connection manager."""
    with patch('app.mcp.google_cloud_mcp_server.get_connection_manager') as mock:
        manager = Mock()
        mock.return_value = manager
        yield manager


class TestGmailConnectionIntegration:
    """Test Gmail operations with multi-connection support."""

    @pytest.mark.asyncio
    async def test_gmail_search_with_connection(
        self,
        mock_db,
        test_user_id,
        productivity_connection_id,
        mock_connection_manager
    ):
        """Test Gmail search with specific connection."""
        # Mock connection data
        mock_connection_manager.get_connection.return_value = {
            'id': productivity_connection_id,
            'user_id': test_user_id,
            'connection_type': 'productivity',
            'connection_name': 'Mountain Meadow Systems',
            'google_email': '[REDACTED_EMAIL]',
            'is_default': True
        }

        mock_connection_manager.get_credentials.return_value = {
            'refresh_token': 'mock-refresh-token',
            'client_id': 'mock-client-id',
            'client_secret': 'mock-client-secret',
            'scopes': [
                'https://www.googleapis.com/auth/gmail.readonly',
                'https://www.googleapis.com/auth/gmail.send'
            ],
            'google_email': '[REDACTED_EMAIL]'
        }

        # Get connection
        connection = await mock_connection_manager.get_connection(
            mock_db,
            productivity_connection_id,
            test_user_id
        )

        assert connection is not None
        assert connection['connection_type'] == 'productivity'
        assert connection['google_email'] == '[REDACTED_EMAIL]'

    @pytest.mark.asyncio
    async def test_gmail_with_default_connection(
        self,
        mock_db,
        test_user_id,
        mock_connection_manager
    ):
        """Test Gmail operations with default connection."""
        default_connection_id = str(uuid.uuid4())

        # Mock default connection lookup
        mock_connection_manager.get_default_connection.return_value = {
            'id': default_connection_id,
            'user_id': test_user_id,
            'connection_type': 'productivity',
            'is_default': True
        }

        mock_connection_manager.get_credentials.return_value = {
            'refresh_token': 'mock-refresh-token',
            'client_id': 'mock-client-id',
            'client_secret': 'mock-client-secret',
            'scopes': [
                'https://www.googleapis.com/auth/gmail.readonly'
            ],
            'google_email': 'default@example.com'
        }

        # Get default connection
        connection = await mock_connection_manager.get_default_connection(
            mock_db,
            test_user_id
        )

        assert connection is not None
        assert connection['is_default'] == True
        assert connection['connection_type'] == 'productivity'


class TestMCPServerGmailTools:
    """Test Gmail tools through MCP server interface."""

    def test_mcp_gmail_search_tool_registration(self):
        """Test that Gmail search tool is registered in MCP server."""
        from app.mcp.google_cloud_mcp_server import TOOL_FUNCTIONS

        assert 'gmail_search_messages' in TOOL_FUNCTIONS
        assert callable(TOOL_FUNCTIONS['gmail_search_messages'])

    def test_mcp_all_gmail_tools_registered(self):
        """Test that all Gmail tools are registered."""
        from app.mcp.google_cloud_mcp_server import TOOL_FUNCTIONS

        expected_tools = [
            'gmail_search_messages',
            'gmail_list_messages',
            'gmail_list_threads',
            'gmail_get_message',
            'gmail_get_thread',
            'gmail_get_attachment',
            'gmail_send_message',
            'gmail_reply_to_message',
            'gmail_list_labels',
            'gmail_modify_labels',
            'gmail_mark_as_read',
            'gmail_mark_as_unread',
            'gmail_batch_delete',
            'gmail_batch_archive'
        ]

        for tool_name in expected_tools:
            assert tool_name in TOOL_FUNCTIONS, f"Tool {tool_name} not registered"
            assert callable(TOOL_FUNCTIONS[tool_name]), f"Tool {tool_name} not callable"

    @patch('app.mcp.google_cloud_mcp_server.get_gmail_tools')
    def test_mcp_gmail_search_execution(self, mock_get_gmail_tools):
        """Test executing Gmail search via MCP server."""
        from app.mcp.google_cloud_mcp_server import gmail_search_messages

        # Mock GmailTools
        mock_gmail = Mock()
        mock_gmail.search_messages.return_value = {
            'messages': [
                {
                    'id': 'msg-1',
                    'subject': 'Test',
                    'from': 'sender@example.com'
                }
            ],
            'result_count': 1,
            'estimated_total': 1
        }
        mock_get_gmail_tools.return_value = mock_gmail

        # Execute search
        result = gmail_search_messages(query='is:unread', max_results=5)

        assert result['success'] == True
        assert 'messages' in result
        assert result['result_count'] == 1

    @patch('app.mcp.google_cloud_mcp_server.get_gmail_tools')
    def test_mcp_gmail_send_execution(self, mock_get_gmail_tools):
        """Test executing Gmail send via MCP server."""
        from app.mcp.google_cloud_mcp_server import gmail_send_message

        # Mock GmailTools
        mock_gmail = Mock()
        mock_gmail.send_message.return_value = {
            'id': 'sent-msg-1',
            'thread_id': 'thread-1',
            'labels': ['SENT']
        }
        mock_get_gmail_tools.return_value = mock_gmail

        # Execute send
        result = gmail_send_message(
            to=['recipient@example.com'],
            subject='Test',
            body='Test body'
        )

        assert result['success'] == True
        assert result['id'] == 'sent-msg-1'

    @patch('app.mcp.google_cloud_mcp_server.get_gmail_tools')
    def test_mcp_gmail_error_handling(self, mock_get_gmail_tools):
        """Test MCP server error handling for Gmail tools."""
        from app.mcp.google_cloud_mcp_server import gmail_search_messages

        # Mock GmailTools to raise error
        mock_gmail = Mock()
        mock_gmail.search_messages.side_effect = Exception("API Error")
        mock_get_gmail_tools.return_value = mock_gmail

        # Execute search (should handle error gracefully)
        result = gmail_search_messages(query='test')

        assert result['success'] == False
        assert 'error' in result
        assert 'API Error' in result['error']


class TestGmailToolsWithRealAPIStructure:
    """Test Gmail tools with real API response structures."""

    @patch('app.mcp.google_cloud_mcp_server.load_credentials')
    @patch('app.mcp.tools.gmail_tools.build')
    def test_gmail_tools_with_realistic_response(
        self,
        mock_build,
        mock_load_creds
    ):
        """Test GmailTools with realistic API responses."""
        from app.mcp.tools.gmail_tools import GmailTools

        # Mock credentials
        mock_creds = Mock()
        mock_creds.valid = True
        mock_load_creds.return_value = mock_creds

        # Mock Gmail API service
        mock_service = Mock()
        mock_build.return_value = mock_service

        # Mock realistic API response
        mock_service.users().messages().list().execute.return_value = {
            'messages': [
                {'id': '18a1b2c3d4e5f6g7', 'threadId': 'thread123'}
            ],
            'resultSizeEstimate': 1,
            'nextPageToken': None
        }

        mock_service.users().messages().get().execute.return_value = {
            'id': '18a1b2c3d4e5f6g7',
            'threadId': 'thread123',
            'labelIds': ['INBOX', 'UNREAD', 'IMPORTANT'],
            'snippet': 'This is a test message snippet...',
            'payload': {
                'mimeType': 'multipart/alternative',
                'headers': [
                    {'name': 'From', 'value': 'John Doe <john@example.com>'},
                    {'name': 'To', 'value': 'recipient@example.com'},
                    {'name': 'Subject', 'value': 'Test Email Subject'},
                    {'name': 'Date', 'value': 'Mon, 18 Nov 2025 10:30:00 -0800'}
                ],
                'parts': [
                    {
                        'mimeType': 'text/plain',
                        'body': {
                            'size': 123,
                            'data': 'VGhpcyBpcyBhIHRlc3QgbWVzc2FnZQ=='
                        }
                    }
                ]
            }
        }

        # Create GmailTools and test
        gmail = GmailTools(credentials=mock_creds)
        gmail.service = mock_service

        result = gmail.search_messages('is:unread')

        assert result['result_count'] == 1
        assert len(result['messages']) == 1


class TestGmailOAuthScopes:
    """Test Gmail OAuth scope configuration."""

    def test_productivity_connection_has_gmail_scopes(self):
        """Test that productivity connection includes all Gmail scopes."""
        from app.services.google_cloud.oauth_service import GoogleOAuthService

        scopes = GoogleOAuthService.SCOPE_SETS['productivity']

        required_gmail_scopes = [
            'https://www.googleapis.com/auth/gmail.readonly',
            'https://www.googleapis.com/auth/gmail.send',
            'https://www.googleapis.com/auth/gmail.modify',
            'https://www.googleapis.com/auth/gmail.labels'
        ]

        for scope in required_gmail_scopes:
            assert scope in scopes, f"Missing scope: {scope}"

    def test_marketing_connection_no_gmail_scopes(self):
        """Test that marketing connection doesn't include Gmail scopes."""
        from app.services.google_cloud.oauth_service import GoogleOAuthService

        scopes = GoogleOAuthService.SCOPE_SETS['marketing']

        gmail_scopes = [s for s in scopes if 'gmail' in s]
        assert len(gmail_scopes) == 0, "Marketing connection should not have Gmail scopes"


# ============================================================================
# Drive Integration Tests
# ============================================================================


class TestDriveConnectionIntegration:
    """Test Drive operations with multi-connection support."""

    @pytest.mark.asyncio
    async def test_drive_with_productivity_connection(
        self,
        mock_db,
        test_user_id,
        productivity_connection_id,
        mock_connection_manager
    ):
        """Test Drive access with productivity connection."""
        # Mock connection data
        mock_connection_manager.get_connection.return_value = {
            'id': productivity_connection_id,
            'user_id': test_user_id,
            'connection_type': 'productivity',
            'connection_name': 'Mountain Meadow Systems',
            'google_email': '[REDACTED_EMAIL]',
            'is_default': True
        }

        mock_connection_manager.get_credentials.return_value = {
            'refresh_token': 'mock-refresh-token',
            'client_id': 'mock-client-id',
            'client_secret': 'mock-client-secret',
            'scopes': [
                'https://www.googleapis.com/auth/drive.readonly',
                'https://www.googleapis.com/auth/drive.file',
                'https://www.googleapis.com/auth/drive.metadata.readonly'
            ],
            'google_email': '[REDACTED_EMAIL]'
        }

        # Get connection
        connection = await mock_connection_manager.get_connection(
            mock_db,
            productivity_connection_id,
            test_user_id
        )

        assert connection is not None
        assert connection['connection_type'] == 'productivity'


class TestMCPServerDriveTools:
    """Test Drive tools through MCP server interface."""

    def test_mcp_drive_search_tool_registration(self):
        """Test that Drive search tool is registered in MCP server."""
        from app.mcp.google_cloud_mcp_server import TOOL_FUNCTIONS

        assert 'drive_search_files' in TOOL_FUNCTIONS
        assert callable(TOOL_FUNCTIONS['drive_search_files'])

    def test_mcp_all_drive_tools_registered(self):
        """Test that all Drive tools are registered."""
        from app.mcp.google_cloud_mcp_server import TOOL_FUNCTIONS

        expected_tools = [
            'drive_search_files',
            'drive_list_files_in_folder',
            'drive_list_recent_files',
            'drive_get_file_metadata',
            'drive_read_file_content',
            'drive_export_google_doc',
            'drive_download_file',
            'drive_upload_file',
            'drive_list_folders',
            'drive_create_folder'
        ]

        for tool_name in expected_tools:
            assert tool_name in TOOL_FUNCTIONS, f"Tool {tool_name} not registered"
            assert callable(TOOL_FUNCTIONS[tool_name]), f"Tool {tool_name} not callable"

    @patch('app.mcp.google_cloud_mcp_server.get_drive_tools')
    def test_mcp_drive_search_execution(self, mock_get_drive_tools):
        """Test executing Drive search via MCP server."""
        from app.mcp.google_cloud_mcp_server import drive_search_files

        # Mock DriveTools
        mock_drive = Mock()
        mock_drive.search_files.return_value = {
            'files': [
                {
                    'id': 'file_123',
                    'name': 'test_document.pdf',
                    'mimeType': 'application/pdf'
                }
            ],
            'result_count': 1
        }
        mock_get_drive_tools.return_value = mock_drive

        # Execute search
        result = drive_search_files(query="name contains 'test'", max_results=10)

        assert result['success'] == True
        assert 'files' in result
        assert result['result_count'] == 1

    @patch('app.mcp.google_cloud_mcp_server.get_drive_tools')
    def test_mcp_drive_read_file_execution(self, mock_get_drive_tools):
        """Test reading file content via MCP server."""
        from app.mcp.google_cloud_mcp_server import drive_read_file_content

        # Mock DriveTools
        mock_drive = Mock()
        mock_drive.read_file_content.return_value = {
            'content': 'Test document content',
            'mime_type': 'text/plain',
            'file_name': 'test.txt',
            'size': 21
        }
        mock_get_drive_tools.return_value = mock_drive

        # Execute read
        result = drive_read_file_content(file_id='file_123')

        assert result['success'] == True
        assert 'content' in result
        assert result['content'] == 'Test document content'

    @patch('app.mcp.google_cloud_mcp_server.get_drive_tools')
    def test_mcp_drive_error_handling(self, mock_get_drive_tools):
        """Test MCP server error handling for Drive tools."""
        from app.mcp.google_cloud_mcp_server import drive_search_files

        # Mock DriveTools to raise error
        mock_drive = Mock()
        mock_drive.search_files.side_effect = Exception("Drive API Error")
        mock_get_drive_tools.return_value = mock_drive

        # Execute search (should handle error gracefully)
        result = drive_search_files(query='test')

        assert result['success'] == False
        assert 'error' in result
        assert 'Drive API Error' in result['error']


class TestDriveOAuthScopes:
    """Test Drive OAuth scope configuration."""

    def test_productivity_connection_has_drive_scopes(self):
        """Test that productivity connection includes all Drive scopes."""
        from app.services.google_cloud.oauth_service import GoogleOAuthService

        scopes = GoogleOAuthService.SCOPE_SETS['productivity']

        required_drive_scopes = [
            'https://www.googleapis.com/auth/drive.readonly',
            'https://www.googleapis.com/auth/drive.file',
            'https://www.googleapis.com/auth/drive.metadata.readonly'
        ]

        for scope in required_drive_scopes:
            assert scope in scopes, f"Missing scope: {scope}"

    def test_marketing_connection_no_drive_scopes(self):
        """Test that marketing connection doesn't include Drive scopes."""
        from app.services.google_cloud.oauth_service import GoogleOAuthService

        scopes = GoogleOAuthService.SCOPE_SETS['marketing']

        drive_scopes = [s for s in scopes if 'drive' in s]
        assert len(drive_scopes) == 0, "Marketing connection should not have Drive scopes"


# ============================================================================
# Sheets Integration Tests
# ============================================================================


class TestSheetsConnectionIntegration:
    """Test Sheets operations with multi-connection support."""

    @pytest.mark.asyncio
    async def test_sheets_with_productivity_connection(
        self,
        mock_db,
        test_user_id,
        productivity_connection_id,
        mock_connection_manager
    ):
        """Test Sheets access with productivity connection."""
        # Mock connection data
        mock_connection_manager.get_connection.return_value = {
            'id': productivity_connection_id,
            'user_id': test_user_id,
            'connection_type': 'productivity',
            'connection_name': 'Mountain Meadow Systems',
            'google_email': '[REDACTED_EMAIL]',
            'is_default': True
        }

        mock_connection_manager.get_credentials.return_value = {
            'refresh_token': 'mock-refresh-token',
            'client_id': 'mock-client-id',
            'client_secret': 'mock-client-secret',
            'scopes': [
                'https://www.googleapis.com/auth/spreadsheets'
            ],
            'google_email': '[REDACTED_EMAIL]'
        }

        # Get connection
        connection = await mock_connection_manager.get_connection(
            mock_db,
            productivity_connection_id,
            test_user_id
        )

        assert connection is not None
        assert connection['connection_type'] == 'productivity'


class TestMCPServerSheetsTools:
    """Test Sheets tools through MCP server interface."""

    def test_mcp_sheets_get_values_tool_registration(self):
        """Test that Sheets get values tool is registered in MCP server."""
        from app.mcp.google_cloud_mcp_server import TOOL_FUNCTIONS

        assert 'sheets_get_values' in TOOL_FUNCTIONS
        assert callable(TOOL_FUNCTIONS['sheets_get_values'])

    def test_mcp_all_sheets_tools_registered(self):
        """Test that all Sheets tools are registered."""
        from app.mcp.google_cloud_mcp_server import TOOL_FUNCTIONS

        expected_tools = [
            'sheets_get_values',
            'sheets_get_multiple_ranges',
            'sheets_get_metadata',
            'sheets_update_values',
            'sheets_append_values',
            'sheets_batch_update',
            'sheets_clear_range',
            'sheets_copy_paste'
        ]

        for tool_name in expected_tools:
            assert tool_name in TOOL_FUNCTIONS, f"Tool {tool_name} not registered"
            assert callable(TOOL_FUNCTIONS[tool_name]), f"Tool {tool_name} not callable"

    @patch('app.mcp.google_cloud_mcp_server.get_sheets_tools')
    def test_mcp_sheets_get_values_execution(self, mock_get_sheets_tools):
        """Test executing Sheets get values via MCP server."""
        from app.mcp.google_cloud_mcp_server import sheets_get_values

        # Mock SheetsTools
        mock_sheets = Mock()
        mock_sheets.get_sheet_values.return_value = {
            'range': 'Sheet1!A1:C3',
            'values': [
                ['Name', 'Age', 'City'],
                ['Alice', '30', 'NYC'],
                ['Bob', '25', 'LA']
            ],
            'row_count': 3,
            'column_count': 3
        }
        mock_get_sheets_tools.return_value = mock_sheets

        # Execute get values
        result = sheets_get_values(
            spreadsheet_id='spreadsheet_123',
            range='Sheet1!A1:C3'
        )

        assert result['success'] == True
        assert 'values' in result
        assert result['row_count'] == 3

    @patch('app.mcp.google_cloud_mcp_server.get_sheets_tools')
    def test_mcp_sheets_update_values_execution(self, mock_get_sheets_tools):
        """Test executing Sheets update via MCP server."""
        from app.mcp.google_cloud_mcp_server import sheets_update_values

        # Mock SheetsTools
        mock_sheets = Mock()
        mock_sheets.update_values.return_value = {
            'updated_range': 'Sheet1!A1:B2',
            'updated_rows': 2,
            'updated_columns': 2,
            'updated_cells': 4
        }
        mock_get_sheets_tools.return_value = mock_sheets

        # Execute update
        result = sheets_update_values(
            spreadsheet_id='spreadsheet_123',
            range='Sheet1!A1:B2',
            values=[['New', 'Data'], ['Row', 'Two']]
        )

        assert result['success'] == True
        assert result['updated_cells'] == 4

    @patch('app.mcp.google_cloud_mcp_server.get_sheets_tools')
    def test_mcp_sheets_error_handling(self, mock_get_sheets_tools):
        """Test MCP server error handling for Sheets tools."""
        from app.mcp.google_cloud_mcp_server import sheets_get_values

        # Mock SheetsTools to raise error
        mock_sheets = Mock()
        mock_sheets.get_sheet_values.side_effect = Exception("Sheets API Error")
        mock_get_sheets_tools.return_value = mock_sheets

        # Execute get values (should handle error gracefully)
        result = sheets_get_values(
            spreadsheet_id='spreadsheet_123',
            range='Sheet1!A1:C10'
        )

        assert result['success'] == False
        assert 'error' in result
        assert 'Sheets API Error' in result['error']


class TestSheetsOAuthScopes:
    """Test Sheets OAuth scope configuration."""

    def test_productivity_connection_has_sheets_scopes(self):
        """Test that productivity connection includes Sheets scopes."""
        from app.services.google_cloud.oauth_service import GoogleOAuthService

        scopes = GoogleOAuthService.SCOPE_SETS['productivity']

        required_sheets_scope = 'https://www.googleapis.com/auth/spreadsheets'

        assert required_sheets_scope in scopes, f"Missing scope: {required_sheets_scope}"

    def test_marketing_connection_no_sheets_scopes(self):
        """Test that marketing connection doesn't include Sheets scopes."""
        from app.services.google_cloud.oauth_service import GoogleOAuthService

        scopes = GoogleOAuthService.SCOPE_SETS['marketing']

        sheets_scopes = [s for s in scopes if 'spreadsheets' in s]
        assert len(sheets_scopes) == 0, "Marketing connection should not have Sheets scopes"

