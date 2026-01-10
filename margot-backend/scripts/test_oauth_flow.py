#!/usr/bin/env python3
"""
Test script for Google Cloud multi-connection OAuth flow.

This script tests the new multi-connection OAuth implementation by:
1. Starting an OAuth flow for a productivity connection
2. Opening browser for user authentication
3. Waiting for callback and connection creation
4. Verifying the connection was created
"""

import asyncio
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.database import get_db_session
from app.services.google_cloud.oauth_service import get_oauth_service
from app.services.google_cloud.connection_manager import get_connection_manager
from app.config import settings
import webbrowser


async def test_oauth_flow():
    """Test the OAuth flow with the new multi-connection system."""

    print("=" * 80)
    print("Google Cloud Multi-Connection OAuth Flow Test")
    print("=" * 80)
    print()

    # Configuration
    user_id = "test-user"
    connection_name = "Personal Gmail"
    connection_type = "productivity"
    use_secondary_client = True

    print(f"User ID: {user_id}")
    print(f"Connection Name: {connection_name}")
    print(f"Connection Type: {connection_type}")
    print(f"Using Secondary Client: {use_secondary_client}")
    print()

    # Get database session
    print("[1/5] Getting database session...")
    async with get_db_session() as db:
        try:
            # Select OAuth client
            print("[2/5] Selecting OAuth client...")
            client_secret_path = settings.google_client_secret_path
            if use_secondary_client and settings.google_client_secret_path_2:
                client_secret_path = settings.google_client_secret_path_2
                print(f"   Using secondary client: {client_secret_path}")
            else:
                print(f"   Using primary client: {client_secret_path}")

            # Get OAuth service
            oauth_service = get_oauth_service(client_secret_path)

            # Initiate OAuth flow
            print("[3/5] Starting OAuth flow...")
            flow_result = await oauth_service.initiate_oauth_flow(
                db=db,
                user_id=user_id,
                connection_name=connection_name,
                connection_type=connection_type,
                description="Test connection for OAuth flow verification"
            )

            print(f"   Authorization URL: {flow_result['authorization_url'][:80]}...")
            print(f"   State Token: {flow_result['state_token'][:40]}...")
            print()
            print("   Opening browser for authentication...")
            print("   Please complete the Google sign-in in your browser.")
            print()

            # Open browser
            webbrowser.open(flow_result['authorization_url'])

            # Wait for callback
            print("[4/5] Waiting for OAuth callback (120 seconds timeout)...")
            connection = await oauth_service.wait_for_callback(timeout=120)

            if not connection:
                print()
                print("ERROR: OAuth flow failed or timed out!")
                print("Please check:")
                print("  1. You completed the sign-in in the browser")
                print("  2. The OAuth client is properly configured")
                print("  3. The redirect URI is correct (http://localhost:808X/callback)")
                return False

            print()
            print("SUCCESS: OAuth flow completed!")
            print(f"   Connection ID: {connection['id']}")
            print(f"   Name: {connection['name']}")
            print(f"   Email: {connection['google_email']}")
            print(f"   Type: {connection['connection_type']}")
            print(f"   Scopes: {len(connection['scopes'])} scopes")
            print(f"   Is Default: {connection['is_default']}")
            print()

            # Verify connection in database
            print("[5/5] Verifying connection in database...")
            connection_manager = get_connection_manager()

            # List all connections
            connections = await connection_manager.list_connections(db, user_id)
            print(f"   Total connections for user '{user_id}': {len(connections)}")

            for idx, conn in enumerate(connections, 1):
                print(f"   {idx}. {conn['name']} ({conn['connection_type']}) - {conn['google_email']}")
                if conn['is_default']:
                    print(f"      DEFAULT")

            print()
            print("=" * 80)
            print("TEST COMPLETED SUCCESSFULLY!")
            print("=" * 80)
            print()
            print("Next steps:")
            print("  1. Test listing connections via API:")
            print(f"     GET http://localhost:8000/api/google-cloud/connections?user_id={user_id}")
            print()
            print("  2. Test getting default connection:")
            print(f"     GET http://localhost:8000/api/google-cloud/connections/default/{user_id}")
            print()
            print("  3. Test system status:")
            print(f"     GET http://localhost:8000/api/google-cloud/status?user_id={user_id}")
            print()

            return True

        except Exception as e:
            print()
            print(f"ERROR: {e}")
            import traceback
            traceback.print_exc()
            return False


if __name__ == "__main__":
    print()
    success = asyncio.run(test_oauth_flow())
    sys.exit(0 if success else 1)
