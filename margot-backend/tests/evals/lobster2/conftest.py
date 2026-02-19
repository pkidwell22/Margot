"""
LOBSTER2-010: Eval-specific pytest configuration.
"""

import pytest


def pytest_collection_modifyitems(items):
    """Auto-apply the 'eval' marker to all tests in this directory."""
    for item in items:
        if "evals/lobster2" in str(item.fspath):
            item.add_marker(pytest.mark.eval)


@pytest.fixture
def eval_artifacts_dir(tmp_path):
    """Provide a temporary artifacts directory for eval scenarios."""
    artifacts = tmp_path / "lobster2"
    artifacts.mkdir(parents=True, exist_ok=True)
    return artifacts
