#!/usr/bin/env python3
"""
Reset OAuth Connections - Delete existing and re-authorize fresh.

This script will:
1. Delete all existing OAuth connections
2. Re-authorize Mountain Meadow (productivity) connection
3. Re-authorize Gate Depot (marketing) connection
"""

import asyncio
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.database import get_db_session
from app.services.google_cloud.connection_manager import get_connection_manager
from app.services.google_cloud.oauth_service import get_oauth_service
from app.config import settings
import webbrowser


async def delete_all_connections(db, user_id: str):
    """Delete all existing OAuth connections."""
    print("\n[Step 1/3] Deleting existing OAuth connections...")
    print("=" * 80)

    connection_manager = get_connection_manager()

    # Get all connections (including inactive)
    all_connections = await connection_manager.list_connections(
        db, user_id, active_only=False
    )

    if not all_connections:
        print("  No existing connections to delete.")
        return

    print(f"  Found {len(all_connections)} existing connections to delete:")
    for conn in all_connections:
        print(f"    - {conn['name']} ({conn['connection_type']}) - {conn['google_email']}")

    # Hard delete from database
    from sqlalchemy import text
    query = text("DELETE FROM google_cloud_connections WHERE user_id = :user_id")
    await db.execute(query, {"user_id": user_id})
    await db.commit()

    print(f"  ✓ Deleted {len(all_connections)} connections")
    print()


async def authorize_connection(
    db,
    user_id: str,
    connection_name: str,
    connection_type: str,
    description: str
):
    """Authorize a new OAuth connection."""

    print(f"\n[Authorizing] {connection_name}")
    print("-" * 80)
    print(f"  Type: {connection_type}")
    print(f"  Description: {description}")
    print()

    # Select OAuth client secret path
    if connection_type == "productivity":
        client_secret_path = settings.google_client_secret_path_2
        print(f"  Using productivity client: {client_secret_path}")
    else:
        client_secret_path = settings.google_client_secret_path
        print(f"  Using marketing client: {client_secret_path}")

    # Get OAuth service
    oauth_service = get_oauth_service(client_secret_path)

    # Initiate OAuth flow
    print("  Starting OAuth flow...")
    flow_result = await oauth_service.initiate_oauth_flow(
        db=db,
        user_id=user_id,
        connection_name=connection_name,
        connection_type=connection_type,
        description=description
    )

    # Open browser
    print(f"  Opening browser for Google authentication...")
    print(f"  Please sign in with the correct Google account in your browser.")
    print()
    webbrowser.open(flow_result["authorization_url"])

    # Wait for callback
    print("  Waiting for authentication (120 seconds timeout)...")
    connection = await oauth_service.wait_for_callback(timeout=120)

    if not connection:
        print("  ✗ OAuth flow failed or timed out!")
        return False

    print(f"  ✓ Successfully authenticated!")
    print(f"    Email: {connection['google_email']}")
    print(f"    Scopes: {len(connection['scopes'])} scopes")
    print(f"    Default: {connection['is_default']}")
    print()

    return True


async def reset_oauth_connections():
    """Main function to reset OAuth connections."""

    print("\n" + "=" * 80)
    print("MARGOT OAUTH CONNECTION RESET")
    print("=" * 80)
    print()
    print("This script will:")
    print("  1. Delete all existing OAuth connections")
    print("  2. Re-authorize Mountain Meadow (productivity)")
    print("  3. Re-authorize Gate Depot (marketing)")
    print()

    user_id = "c1d707fd-3cee-4ad4-a20d-3ba4eda2258e"

    async with get_db_session() as db:
        try:
            # Step 1: Delete existing connections
            await delete_all_connections(db, user_id)

            # Step 2: Authorize Mountain Meadow (productivity)
            print("\n[Step 2/3] Mountain Meadow - Productivity Account")
            print("=" * 80)
            print("  Services: Gmail, Drive, Sheets, Calendar, GSC")
            print("  GA4 Property: 388485174")
            print()
            input("  Press ENTER when ready to authorize Mountain Meadow... ")

            success1 = await authorize_connection(
                db=db,
                user_id=user_id,
                connection_name="Mountain Meadow",
                connection_type="productivity",
                description="Primary productivity account - Gmail, Drive, Sheets, Calendar, GSC, GA4: 388485174"
            )

            if not success1:
                print("\n✗ Failed to authorize Mountain Meadow. Exiting.")
                return False

            # Step 3: Authorize Gate Depot (marketing)
            print("\n[Step 3/3] Gate Depot - Marketing Account")
            print("=" * 80)
            print("  Services: GA4, GMC")
            print("  GA4 Properties: [CLIENT_PROPERTY_ID] (Gate Depot), 346108691 (Light Exports)")
            print()
            input("  Press ENTER when ready to authorize Gate Depot... ")

            success2 = await authorize_connection(
                db=db,
                user_id=user_id,
                connection_name="Gate Depot",
                connection_type="marketing",
                description="Marketing analytics account - GA4: [CLIENT_PROPERTY_ID] + 346108691, GMC"
            )

            if not success2:
                print("\n✗ Failed to authorize Gate Depot. Exiting.")
                return False

            # Summary
            print("\n" + "=" * 80)
            print("OAUTH RESET COMPLETE!")
            print("=" * 80)
            print()

            # List final connections
            connection_manager = get_connection_manager()
            connections = await connection_manager.list_connections(db, user_id)

            print(f"Active connections ({len(connections)}):")
            for idx, conn in enumerate(connections, 1):
                default_marker = " [DEFAULT]" if conn['is_default'] else ""
                print(f"  {idx}. {conn['name']} ({conn['connection_type']}){default_marker}")
                print(f"     Email: {conn['google_email']}")
                print(f"     Scopes: {len(conn['scopes'])}")
                print()

            print("Next steps:")
            print("  1. Test the connections by making an API request")
            print("  2. Verify tokens are refreshing correctly")
            print()

            return True

        except Exception as e:
            print(f"\n✗ ERROR: {e}")
            import traceback
            traceback.print_exc()
            return False


if __name__ == "__main__":
    print()
    success = asyncio.run(reset_oauth_connections())
    sys.exit(0 if success else 1)
