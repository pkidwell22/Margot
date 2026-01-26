#!/usr/bin/env python3
"""
Check existing OAuth connections in the database.
"""

import asyncio
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.database import get_db_session
from app.services.google_cloud.connection_manager import get_connection_manager


async def check_connections():
    """Check existing OAuth connections."""

    print("=" * 80)
    print("Existing Google Cloud OAuth Connections")
    print("=" * 80)
    print()

    user_id = "default-user"

    async with get_db_session() as db:
        try:
            connection_manager = get_connection_manager()

            # Get all connections (including inactive)
            all_connections = await connection_manager.list_connections(
                db, user_id, active_only=False
            )

            if not all_connections:
                print(f"No connections found for user '{user_id}'")
                print()
                return

            print(f"Found {len(all_connections)} connections for user '{user_id}':")
            print()

            for idx, conn in enumerate(all_connections, 1):
                print(f"{idx}. {conn['name']}")
                print(f"   ID: {conn['id']}")
                print(f"   Type: {conn['connection_type']}")
                print(f"   Email: {conn['google_email']}")
                print(f"   Active: {conn['is_active']}")
                print(f"   Default: {conn['is_default']}")
                print(f"   Created: {conn['created_at']}")
                print(f"   Last Used: {conn['last_used_at']}")
                print(f"   Scopes: {len(conn['scopes'])} scopes")
                print()

            # Check default connection
            default = await connection_manager.get_default_connection(db, user_id)
            if default:
                print(f"Default Connection: {default['name']} ({default['google_email']})")
            else:
                print("No default connection set")

            print()
            print("=" * 80)

        except Exception as e:
            print(f"ERROR: {e}")
            import traceback
            traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(check_connections())
