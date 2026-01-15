#!/usr/bin/env python3
"""
Development server runner with proper file watching configuration.
Only watches app/ directory, ignores everything else.
"""
import uvicorn
from pathlib import Path

if __name__ == "__main__":
    # Get the backend directory
    backend_dir = Path(__file__).parent
    app_dir = backend_dir / "app"
    
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        reload_dirs=[str(app_dir)],  # ONLY watch app/
        reload_includes=["*.py"],     # Only .py files
        reload_excludes=[
            "**/venv/**",
            "**/tests/**",
            "**/scripts/**",
            "**/alembic/**",
            "**/__pycache__/**",
            "**/.git/**",
            "**/node_modules/**",
        ],
    )
