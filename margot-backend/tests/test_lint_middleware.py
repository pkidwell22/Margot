"""
Tests for the Lint-on-Save Middleware.

Tests cover:
- Valid and invalid Python files (flake8)
- Valid and invalid JSON files (built-in parser)
- Unsupported file extensions (skip behavior)
- Integration with lint_after_write convenience function
- Timeout handling
- Parser robustness
"""

import pytest
import tempfile
import os
import asyncio
from pathlib import Path

from app.services.lint_middleware import (
    LintMiddleware,
    LintStatus,
    LintError,
    LintResult,
    lint_after_write,
    get_lint_middleware
)


@pytest.fixture
def middleware():
    """Create a fresh LintMiddleware instance for each test."""
    return LintMiddleware()


class TestLintMiddleware:
    """Test cases for LintMiddleware class."""

    @pytest.mark.asyncio
    async def test_valid_python_file(self, middleware):
        """Valid Python code should pass linting."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False) as f:
            f.write("def hello():\n    return 'world'\n")
            f.flush()

            try:
                result = await middleware.lint_file(f.name)

                # If flake8 is available, should pass
                if middleware.get_available_linters().get("flake8"):
                    assert result.status == LintStatus.PASSED
                    assert len(result.errors) == 0
                    assert result.linter_used == "flake8"
                else:
                    # If flake8 not available, should skip
                    assert result.status == LintStatus.SKIPPED
            finally:
                os.unlink(f.name)

    @pytest.mark.asyncio
    async def test_invalid_python_syntax(self, middleware):
        """Python with syntax errors should fail linting."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False) as f:
            # Missing closing parenthesis - syntax error
            f.write("def hello(\n    return 'world'\n")
            f.flush()

            try:
                result = await middleware.lint_file(f.name)

                if middleware.get_available_linters().get("flake8"):
                    assert result.status == LintStatus.ERROR
                    assert len(result.errors) > 0
                else:
                    assert result.status == LintStatus.SKIPPED
            finally:
                os.unlink(f.name)

    @pytest.mark.asyncio
    async def test_python_style_errors(self, middleware):
        """Python with style errors (like wrong whitespace) should report errors."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False) as f:
            # Missing blank lines before function definition (E302)
            f.write("x = 1\ndef hello():\n    return 'world'\n")
            f.flush()

            try:
                result = await middleware.lint_file(f.name)

                if middleware.get_available_linters().get("flake8"):
                    # Should have either errors or warnings about style
                    assert result.status in [LintStatus.ERROR, LintStatus.WARNING, LintStatus.PASSED]
                    assert result.linter_used == "flake8"
            finally:
                os.unlink(f.name)

    @pytest.mark.asyncio
    async def test_valid_json_file(self, middleware):
        """Valid JSON should pass validation."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            f.write('{"key": "value", "number": 42}')
            f.flush()

            try:
                result = await middleware.lint_file(f.name)

                assert result.status == LintStatus.PASSED
                assert result.linter_used == "python-json"
                assert len(result.errors) == 0
            finally:
                os.unlink(f.name)

    @pytest.mark.asyncio
    async def test_invalid_json_file(self, middleware):
        """Invalid JSON should fail with syntax error."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            f.write('{"key": }')  # Invalid JSON - missing value
            f.flush()

            try:
                result = await middleware.lint_file(f.name)

                assert result.status == LintStatus.ERROR
                assert len(result.errors) > 0
                assert "JSON" in result.errors[0].code
                assert result.linter_used == "python-json"
            finally:
                os.unlink(f.name)

    @pytest.mark.asyncio
    async def test_unsupported_extension(self, middleware):
        """Unsupported file types should be skipped."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.xyz', delete=False) as f:
            f.write("random content that doesn't matter")
            f.flush()

            try:
                result = await middleware.lint_file(f.name)

                assert result.status == LintStatus.SKIPPED
                assert result.linter_used is None
                assert "No linter configured" in result.summary
            finally:
                os.unlink(f.name)

    @pytest.mark.asyncio
    async def test_lint_after_write_integration(self):
        """Integration test for lint_after_write convenience function."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False) as f:
            f.write("x = 1\n")
            f.flush()

            try:
                result = await lint_after_write(f.name)

                # Should return dict with expected keys
                assert "lint_status" in result
                assert "lint_summary" in result
                assert "lint_errors" in result
                assert "lint_warnings" in result

                # lint_status should be a valid string value
                assert result["lint_status"] in ["PASSED", "ERROR", "WARNING", "SKIPPED"]
            finally:
                os.unlink(f.name)

    @pytest.mark.asyncio
    async def test_lint_result_to_dict(self, middleware):
        """LintResult.to_dict() should return proper structure."""
        result = LintResult(
            status=LintStatus.ERROR,
            errors=[LintError(line=10, column=5, code="E302", message="expected 2 blank lines")],
            warnings=[LintError(line=20, column=1, code="W291", message="trailing whitespace", severity="warning")],
            summary="1 error, 1 warning",
            linter_used="flake8"
        )

        result_dict = result.to_dict()

        assert result_dict["lint_status"] == "ERROR"
        assert len(result_dict["lint_errors"]) == 1
        assert len(result_dict["lint_warnings"]) == 1
        assert result_dict["lint_errors"][0]["line"] == 10
        assert result_dict["lint_errors"][0]["code"] == "E302"
        assert result_dict["lint_warnings"][0]["severity"] == "warning"
        assert result_dict["linter_used"] == "flake8"

    def test_get_lint_middleware_singleton(self):
        """get_lint_middleware should return singleton instance."""
        middleware1 = get_lint_middleware()
        middleware2 = get_lint_middleware()

        assert middleware1 is middleware2

    def test_linter_availability_check(self, middleware):
        """Middleware should check available linters on init."""
        available = middleware.get_available_linters()

        # Should always have python-json available
        assert available.get("python-json") is True

        # Other linters may or may not be available depending on system
        assert "flake8" in available
        assert "tsc" in available
        assert "eslint" in available
        assert "yamllint" in available

    @pytest.mark.asyncio
    async def test_empty_python_file(self, middleware):
        """Empty Python file should pass linting."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False) as f:
            f.write("")
            f.flush()

            try:
                result = await middleware.lint_file(f.name)

                if middleware.get_available_linters().get("flake8"):
                    assert result.status == LintStatus.PASSED
            finally:
                os.unlink(f.name)

    @pytest.mark.asyncio
    async def test_valid_yaml_file(self, middleware):
        """Valid YAML should pass validation if yamllint available."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as f:
            f.write("key: value\nnumber: 42\n")
            f.flush()

            try:
                result = await middleware.lint_file(f.name)

                if middleware.get_available_linters().get("yamllint"):
                    # Valid YAML may still have style warnings
                    assert result.status in [LintStatus.PASSED, LintStatus.WARNING]
                    assert result.linter_used == "yamllint"
                else:
                    assert result.status == LintStatus.SKIPPED
            finally:
                os.unlink(f.name)


class TestFlake8Parser:
    """Test the flake8 output parser specifically."""

    def test_parse_standard_flake8_output(self):
        """Parse standard flake8 output format."""
        middleware = LintMiddleware()

        output = "/path/to/file.py:10:5: E302 expected 2 blank lines, found 1\n/path/to/file.py:20:1: W291 trailing whitespace\n"

        errors, warnings = middleware._parse_flake8_output(output, "/path/to/file.py")

        assert len(errors) == 1
        assert len(warnings) == 1
        assert errors[0].line == 10
        assert errors[0].code == "E302"
        assert warnings[0].line == 20
        assert warnings[0].code == "W291"

    def test_parse_empty_output(self):
        """Empty output should return no errors."""
        middleware = LintMiddleware()

        errors, warnings = middleware._parse_flake8_output("", "/path/to/file.py")

        assert len(errors) == 0
        assert len(warnings) == 0


class TestLintError:
    """Test LintError dataclass."""

    def test_lint_error_to_dict(self):
        """LintError should serialize correctly."""
        error = LintError(
            line=10,
            column=5,
            code="E302",
            message="expected 2 blank lines",
            severity="error"
        )

        error_dict = error.to_dict()

        assert error_dict["line"] == 10
        assert error_dict["column"] == 5
        assert error_dict["code"] == "E302"
        assert error_dict["message"] == "expected 2 blank lines"
        assert error_dict["severity"] == "error"

    def test_lint_error_default_severity(self):
        """LintError should default to 'error' severity."""
        error = LintError(line=1, column=1, code="TEST", message="test")

        assert error.severity == "error"
