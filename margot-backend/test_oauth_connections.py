#!/usr/bin/env python3
"""
Quick OAuth Connection Test

Tests if Google Cloud OAuth connections are properly set up.
"""

import asyncio
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.database import get_db
from app.services.google_cloud.connection_manager import get_connection_manager


async def test_connections():
    """Test Google Cloud OAuth connections."""
    
    print("=" * 60)
    print("Google Cloud OAuth Connection Test")
    print("=" * 60)
    print()
    
    # Get database session
    async for db in get_db():
        connection_manager = get_connection_manager()
        
        # Test 1: List all connections
        print("📋 Test 1: Listing connections...")
        try:
            connections = await connection_manager.list_connections(
                db, 
                user_id="default-user",
                active_only=False
            )
            
            if not connections:
                print("❌ No connections found!")
                print()
                print("You need to create OAuth connections first.")
                print("See OAUTH_SETUP_GUIDE.md for instructions.")
                return False
                
            print(f"✅ Found {len(connections)} connection(s)")
            print()
            
            # Display each connection
            for conn in connections:
                print(f"Connection: {conn['display_name']}")
                print(f"  - ID: {conn['connection_id']}")
                print(f"  - Type: {conn['connection_type']}")
                print(f"  - Status: {'✅ Active' if conn['is_active'] else '❌ Inactive'}")
                print(f"  - Default: {'Yes' if conn['is_default'] else 'No'}")
                print(f"  - Created: {conn['created_at']}")
                print()
            
            # Test 2: Check for required connection types
            print("📋 Test 2: Checking required connection types...")
            
            has_productivity = any(c['connection_type'] == 'productivity' for c in connections)
            has_marketing = any(c['connection_type'] == 'marketing' for c in connections)
            
            if not has_productivity:
                print("⚠️  No productivity connection (for Gmail, Drive, Sheets)")
            else:
                print("✅ Productivity connection exists")
                
            if not has_marketing:
                print("⚠️  No marketing connection (for GA4, GSC, GMC)")
            else:
                print("✅ Marketing connection exists")
            
            print()
            
            # Test 3: Check for active connections
            active_connections = [c for c in connections if c['is_active']]
            
            if not active_connections:
                print("❌ No active connections found!")
                print("Your connections may have expired tokens.")
                return False
                
            print(f"✅ {len(active_connections)} active connection(s)")
            
            # Test 4: Test credentials loading
            print()
            print("📋 Test 3: Testing credential loading...")
            
            for conn in active_connections[:1]:  # Test first active connection
                try:
                    creds = await connection_manager.get_credentials(
                        db,
                        connection_id=conn['connection_id'],
                        user_id="default-user"
                    )
                    
                    if creds:
                        print(f"✅ Successfully loaded credentials for: {conn['display_name']}")
                        print(f"  - Has access token: {bool(creds.token)}")
                        print(f"  - Has refresh token: {bool(creds.refresh_token)}")
                    else:
                        print(f"❌ Failed to load credentials for: {conn['display_name']}")
                        
                except Exception as e:
                    print(f"❌ Error loading credentials: {e}")
            
            print()
            print("=" * 60)
            print("✅ OAuth setup test complete!")
            print("=" * 60)
            
            return True
            
        except Exception as e:
            print(f"❌ Error during test: {e}")
            import traceback
            traceback.print_exc()
            return False


async def main():
    """Main test function."""
    try:
        success = await test_connections()
        
        if success:
            print()
            print("Next steps:")
            print("1. Try using Gmail tools: gmail_list_messages")
            print("2. Try using Drive tools: drive_search_files")
            print("3. Try using Sheets tools: sheets_read_range")
            sys.exit(0)
        else:
            print()
            print("Setup required:")
            print("1. Read OAUTH_SETUP_GUIDE.md")
            print("2. Create OAuth connections")
            print("3. Run this test again")
            sys.exit(1)
            
    except Exception as e:
        print(f"❌ Fatal error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
