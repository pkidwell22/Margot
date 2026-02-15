"""Global test configuration and compatibility shims."""

from __future__ import annotations

import inspect
import sys
from pathlib import Path

import httpx


def _ensure_repo_root_on_path() -> None:
    """Ensure tests can import the `app` package regardless of cwd/import mode."""
    repo_root = Path(__file__).resolve().parents[1]
    root_str = str(repo_root)
    if root_str not in sys.path:
        sys.path.insert(0, root_str)


def _patch_httpx_client_for_starlette_testclient() -> None:
    """Compatibility shim for Starlette TestClient with newer httpx.

    Starlette TestClient passes `app=` to httpx.Client.__init__. Newer httpx
    versions removed this kwarg, which breaks import-time client creation in
    legacy tests. This shim is test-only and safely ignores the unsupported
    kwarg when needed.
    """
    if "app" in inspect.signature(httpx.Client.__init__).parameters:
        return

    original_init = httpx.Client.__init__

    def _compatible_init(self, *args, **kwargs):
        kwargs.pop("app", None)
        return original_init(self, *args, **kwargs)

    httpx.Client.__init__ = _compatible_init


_ensure_repo_root_on_path()
_patch_httpx_client_for_starlette_testclient()
