#!/usr/bin/env python3
"""
OAuth Connection Restore Script

Run this when connections expire:
    python scripts/restore_oauth.py

Opens browser automatically. Just login and grant permissions.
"""

import subprocess
import sys
import time
import webbrowser
from pathlib import Path

# Add parent to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

import requests

import os

API_BASE = "http://127.0.0.1:8000/api/google-cloud/connections"
USER_ID = os.environ.get("MARGOT_USER_ID", "default-user")

CONNECTIONS = [
    {
        "connection_name": os.environ.get("MARGOT_PRODUCTIVITY_CONNECTION", "Productivity"),
        "connection_type": "productivity",
        "use_secondary_client": True,
        "description": "Gmail, Drive, Sheets, Calendar"
    },
    {
        "connection_name": os.environ.get("MARGOT_MARKETING_CONNECTION", "Marketing"),
        "connection_type": "marketing",
        "use_secondary_client": False,
        "description": "GA4, GSC, GMC"
    }
]


def check_server():
    """Check if backend is running."""
    try:
        r = requests.get("http://127.0.0.1:8000/api/health", timeout=2)
        return r.status_code == 200
    except:
        return False


def start_server():
    """Start the backend server."""
    print("Starting backend server...")
    backend_dir = Path(__file__).parent.parent
    venv_python = backend_dir / "venv" / "bin" / "python"
    
    proc = subprocess.Popen(
        [str(venv_python), "-m", "uvicorn", "app.main:app", "--port", "8000"],
        cwd=str(backend_dir),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL
    )
    
    # Wait for server to start
    for _ in range(10):
        time.sleep(1)
        if check_server():
            print("✓ Server started")
            return proc
    
    print("✗ Server failed to start")
    sys.exit(1)


def restore_connection(conn: dict) -> bool:
    """Restore a single OAuth connection."""
    print(f"\n{'='*50}")
    print(f"Restoring: {conn['connection_name']}")
    print(f"Type: {conn['connection_type']}")
    print(f"{'='*50}")
    
    # Start OAuth flow
    try:
        r = requests.post(
            f"{API_BASE}/oauth/start",
            params={"user_id": USER_ID},
            json=conn,
            timeout=10
        )
        r.raise_for_status()
        data = r.json()
    except Exception as e:
        print(f"✗ Failed to start OAuth: {e}")
        return False
    
    auth_url = data.get("auth_url")
    if not auth_url:
        print("✗ No auth_url returned")
        return False
    
    print(f"\nOpening browser for {conn['connection_name']}...")
    print("Login and grant permissions.\n")
    
    webbrowser.open(auth_url)
    
    input("Press ENTER after completing authorization...")
    return True


def verify_connections():
    """Verify all connections are active."""
    print(f"\n{'='*50}")
    print("Verifying connections...")
    print(f"{'='*50}\n")
    
    try:
        r = requests.get(f"{API_BASE}", params={"user_id": USER_ID}, timeout=10)
        r.raise_for_status()
        connections = r.json().get("connections", [])
    except Exception as e:
        print(f"✗ Failed to verify: {e}")
        return
    
    for conn in connections:
        status = "✓ ACTIVE" if conn.get("is_active") else "✗ INACTIVE"
        print(f"  {conn.get('connection_name', 'Unknown')}: {status}")


def main():
    print("\n" + "="*50)
    print("  OAUTH CONNECTION RESTORE")
    print("="*50)
    
    # Check/start server
    server_proc = None
    if not check_server():
        server_proc = start_server()
    else:
        print("✓ Server already running")
    
    try:
        # Restore each connection
        for conn in CONNECTIONS:
            restore_connection(conn)
        
        # Verify
        verify_connections()
        
        print("\n✓ Done!\n")
        
    finally:
        if server_proc:
            print("Stopping server...")
            server_proc.terminate()


if __name__ == "__main__":
    main()
