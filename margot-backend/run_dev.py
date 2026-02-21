#!/usr/bin/env python3
"""
Development server runner with proper file watching configuration.
Only watches app/ directory, ignores runtime artifact output paths.
"""

import os
from pathlib import Path

import uvicorn


def _resolve_runtime_dir(raw_path: str, backend_dir: Path) -> Path:
    """Resolve runtime output path (absolute or backend-relative)."""
    candidate = Path(raw_path).expanduser()
    if not candidate.is_absolute():
        candidate = backend_dir / candidate
    return candidate


def _glob_for_dir(path: Path, backend_dir: Path) -> str | None:
    """Build reload-exclude glob for dirs inside backend tree."""
    try:
        relative = path.resolve().relative_to(backend_dir.resolve())
    except ValueError:
        return None

    relative_str = str(relative).replace("\\", "/").strip("/")
    if not relative_str:
        return None
    return f"**/{relative_str}/**"


if __name__ == "__main__":
    # Get the backend directory
    backend_dir = Path(__file__).parent
    app_dir = backend_dir / "app"

    runtime_dirs = [
        backend_dir / "generated_skills",
        backend_dir / "test-artifacts",
        backend_dir / "browser_traces",
        backend_dir / "terminal_logs",
        backend_dir / "data" / "recording_sessions",
        backend_dir / "app" / "services" / "browser_control" / "skills",
    ]

    for env_key in (
        "LOBSTER2_ARTIFACTS_DIR",
        "BROWSER_TRACE_OUTPUT_DIR",
        "MARGOT_BROWSER_TRACE_DIR",
    ):
        env_value = os.getenv(env_key)
        if env_value:
            runtime_dirs.append(_resolve_runtime_dir(env_value, backend_dir))

    runtime_excludes: list[str] = []
    for runtime_dir in runtime_dirs:
        glob_pattern = _glob_for_dir(runtime_dir, backend_dir)
        if glob_pattern:
            runtime_excludes.append(glob_pattern)

    # Keep order stable while deduplicating
    seen = set()
    deduped_runtime_excludes: list[str] = []
    for pattern in runtime_excludes:
        if pattern in seen:
            continue
        seen.add(pattern)
        deduped_runtime_excludes.append(pattern)

    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        reload_dirs=[str(app_dir)],  # ONLY watch app/
        reload_includes=["*.py"],  # Only .py files
        reload_excludes=[
            "**/venv/**",
            "**/tests/**",
            "**/scripts/**",
            "**/alembic/**",
            "**/__pycache__/**",
            "**/.git/**",
            "**/node_modules/**",
            *deduped_runtime_excludes,
        ],
    )
