"""
Lint-on-Save Middleware for Freya Coding Agent

Intercepts write_file operations and automatically validates code quality.
This enables Freya to self-correct lint errors without user intervention.

Supported linters:
- Python: flake8
- TypeScript/TSX: tsc
- JavaScript/JSX: eslint
- JSON: Python's built-in json module
- YAML: yamllint
"""

import asyncio
import json
import subprocess
from pathlib import Path
from typing import Optional, Dict, Any, List, Tuple
from dataclasses import dataclass
from enum import Enum
import logging

logger = logging.getLogger(__name__)


class LintStatus(str, Enum):
    PASSED = "PASSED"
    ERROR = "ERROR"
    WARNING = "WARNING"
    SKIPPED = "SKIPPED"  # No linter available for this file type


@dataclass
class LintError:
    line: int
    column: int
    code: str
    message: str
    severity: str = "error"  # error, warning, info

    def to_dict(self) -> Dict[str, Any]:
        return {
            "line": self.line,
            "column": self.column,
            "code": self.code,
            "message": self.message,
            "severity": self.severity
        }


@dataclass
class LintResult:
    status: LintStatus
    errors: List[LintError]
    warnings: List[LintError]
    summary: str
    linter_used: Optional[str] = None
    raw_output: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "lint_status": self.status.value,
            "lint_errors": [e.to_dict() for e in self.errors],
            "lint_warnings": [w.to_dict() for w in self.warnings],
            "lint_summary": self.summary,
            "linter_used": self.linter_used
        }


class LintMiddleware:
    """
    Middleware that runs linters on saved files.

    Usage:
        middleware = LintMiddleware()
        result = await middleware.lint_file("/path/to/file.py")
    """

    # Linter configurations
    LINTER_CONFIG = {
        ".py": {
            "linter": "flake8",
            "command": ["flake8", "--max-line-length=120"],
            "parser": "_parse_flake8_output"
        },
        ".ts": {
            "linter": "tsc",
            "command": ["tsc", "--noEmit", "--pretty", "false"],
            "parser": "_parse_tsc_output"
        },
        ".tsx": {
            "linter": "tsc",
            "command": ["tsc", "--noEmit", "--pretty", "false", "--jsx", "react"],
            "parser": "_parse_tsc_output"
        },
        ".js": {
            "linter": "eslint",
            "command": ["eslint", "--format=json"],
            "parser": "_parse_eslint_output"
        },
        ".jsx": {
            "linter": "eslint",
            "command": ["eslint", "--format=json"],
            "parser": "_parse_eslint_output"
        },
        ".json": {
            "linter": "python-json",  # Built-in Python JSON parser
            "command": None,  # Special handling
            "parser": "_parse_json_syntax"
        },
        ".yaml": {
            "linter": "yamllint",
            "command": ["yamllint", "-f", "parsable"],
            "parser": "_parse_yamllint_output"
        },
        ".yml": {
            "linter": "yamllint",
            "command": ["yamllint", "-f", "parsable"],
            "parser": "_parse_yamllint_output"
        }
    }

    # Timeout for linter execution (seconds)
    LINT_TIMEOUT = 30

    def __init__(self):
        self._available_linters: Dict[str, bool] = {}
        self._check_available_linters()

    def _check_available_linters(self) -> None:
        """Check which linters are installed on the system."""
        linters_to_check = ["flake8", "tsc", "eslint", "yamllint"]

        for linter in linters_to_check:
            try:
                result = subprocess.run(
                    [linter, "--version"],
                    capture_output=True,
                    timeout=5
                )
                self._available_linters[linter] = result.returncode == 0
                if result.returncode == 0:
                    logger.info(f"[LINT] Linter available: {linter}")
            except (subprocess.TimeoutExpired, FileNotFoundError):
                self._available_linters[linter] = False
                logger.warning(f"[LINT] Linter not available: {linter}")

        # Python JSON parser is always available
        self._available_linters["python-json"] = True

    def get_available_linters(self) -> Dict[str, bool]:
        """Return dictionary of available linters."""
        return self._available_linters.copy()

    async def lint_file(self, file_path: str) -> LintResult:
        """
        Run the appropriate linter on a file.

        Args:
            file_path: Absolute path to the file to lint

        Returns:
            LintResult with status, errors, and summary
        """
        path = Path(file_path)
        extension = path.suffix.lower()

        # Check if we have a linter for this file type
        if extension not in self.LINTER_CONFIG:
            return LintResult(
                status=LintStatus.SKIPPED,
                errors=[],
                warnings=[],
                summary=f"No linter configured for {extension} files",
                linter_used=None
            )

        config = self.LINTER_CONFIG[extension]
        linter_name = config["linter"]

        # Check if linter is available
        if not self._available_linters.get(linter_name, False):
            return LintResult(
                status=LintStatus.SKIPPED,
                errors=[],
                warnings=[],
                summary=f"Linter '{linter_name}' not installed. Install with: {self._get_install_command(linter_name)}",
                linter_used=None
            )

        # Special handling for JSON (uses Python's built-in parser)
        if linter_name == "python-json":
            return await self._lint_json(file_path)

        # Run external linter
        command = config["command"] + [file_path]
        parser_method = getattr(self, config["parser"])

        try:
            logger.info(f"[LINT] Running {linter_name} on {file_path}")

            process = await asyncio.create_subprocess_exec(
                *command,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )

            stdout, stderr = await asyncio.wait_for(
                process.communicate(),
                timeout=self.LINT_TIMEOUT
            )

            raw_output = stdout.decode() if stdout else stderr.decode()

            # Parse the output
            errors, warnings = parser_method(raw_output, file_path)

            if errors:
                status = LintStatus.ERROR
                summary = f"{len(errors)} error(s) found. Fix before proceeding."
            elif warnings:
                status = LintStatus.WARNING
                summary = f"{len(warnings)} warning(s) found. Consider fixing."
            else:
                status = LintStatus.PASSED
                summary = "No issues found. Code looks good!"

            return LintResult(
                status=status,
                errors=errors,
                warnings=warnings,
                summary=summary,
                linter_used=linter_name,
                raw_output=raw_output[:1000] if raw_output else None  # Truncate
            )

        except asyncio.TimeoutError:
            return LintResult(
                status=LintStatus.ERROR,
                errors=[LintError(0, 0, "TIMEOUT", f"Linter timed out after {self.LINT_TIMEOUT}s")],
                warnings=[],
                summary="Linter timed out. File may be too large or have infinite loops.",
                linter_used=linter_name
            )
        except Exception as e:
            logger.error(f"[LINT] Error running {linter_name}: {e}")
            return LintResult(
                status=LintStatus.ERROR,
                errors=[LintError(0, 0, "LINT_ERROR", str(e))],
                warnings=[],
                summary=f"Linter failed: {str(e)}",
                linter_used=linter_name
            )

    def _parse_flake8_output(self, output: str, file_path: str) -> Tuple[List[LintError], List[LintError]]:
        """Parse flake8 output (standard format, not JSON)."""
        errors = []
        warnings = []

        if not output.strip():
            return errors, warnings

        try:
            # Parse standard flake8 output format
            # file.py:10:5: E302 expected 2 blank lines, found 1
            for line in output.strip().split('\n'):
                if not line.strip():
                    continue
                if ':' in line:
                    parts = line.split(':', 3)
                    if len(parts) >= 4:
                        code_and_msg = parts[3].strip()
                        code_parts = code_and_msg.split(' ', 1)
                        code = code_parts[0] if code_parts else ""
                        message = code_parts[1] if len(code_parts) > 1 else code_and_msg

                        lint_err = LintError(
                            line=int(parts[1]) if parts[1].isdigit() else 0,
                            column=int(parts[2]) if parts[2].isdigit() else 0,
                            code=code,
                            message=message,
                            severity="warning" if code.startswith("W") else "error"
                        )
                        if code.startswith("W"):
                            warnings.append(lint_err)
                        else:
                            errors.append(lint_err)
        except Exception as e:
            logger.warning(f"[LINT] Failed to parse flake8 output: {e}")
            errors.append(LintError(0, 0, "PARSE_ERROR", f"Failed to parse linter output: {e}"))

        return errors, warnings

    def _parse_tsc_output(self, output: str, file_path: str) -> Tuple[List[LintError], List[LintError]]:
        """Parse TypeScript compiler output."""
        errors = []
        warnings = []

        if not output.strip():
            return errors, warnings

        # TypeScript output format: file.ts(10,5): error TS2322: Type 'string' is not assignable to type 'number'.
        for line in output.strip().split('\n'):
            if '(' in line and '): error' in line:
                try:
                    # Extract file(line,col): error TSxxxx: message
                    match_start = line.index('(')
                    match_end = line.index(')')
                    location = line[match_start+1:match_end]
                    parts = location.split(',')

                    error_part = line[match_end+3:]  # Skip "): "
                    code_end = error_part.index(':')
                    code = error_part[:code_end].strip()
                    message = error_part[code_end+1:].strip()

                    errors.append(LintError(
                        line=int(parts[0]) if parts[0].isdigit() else 0,
                        column=int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 0,
                        code=code,
                        message=message
                    ))
                except (ValueError, IndexError):
                    continue

        return errors, warnings

    def _parse_eslint_output(self, output: str, file_path: str) -> Tuple[List[LintError], List[LintError]]:
        """Parse ESLint JSON output."""
        errors = []
        warnings = []

        if not output.strip():
            return errors, warnings

        try:
            data = json.loads(output)
            for file_result in data:
                for msg in file_result.get("messages", []):
                    lint_err = LintError(
                        line=msg.get("line", 0),
                        column=msg.get("column", 0),
                        code=msg.get("ruleId", "") or "",
                        message=msg.get("message", ""),
                        severity="error" if msg.get("severity") == 2 else "warning"
                    )
                    if msg.get("severity") == 2:
                        errors.append(lint_err)
                    else:
                        warnings.append(lint_err)
        except json.JSONDecodeError:
            logger.warning("[LINT] Failed to parse ESLint JSON output")

        return errors, warnings

    def _parse_yamllint_output(self, output: str, file_path: str) -> Tuple[List[LintError], List[LintError]]:
        """Parse yamllint parsable output."""
        errors = []
        warnings = []

        if not output.strip():
            return errors, warnings

        # Format: file.yaml:10:5: [error] too many spaces after colon (colons)
        for line in output.strip().split('\n'):
            if ':' in line and '[' in line:
                try:
                    parts = line.split(':', 3)
                    if len(parts) >= 4:
                        severity_start = parts[3].index('[')
                        severity_end = parts[3].index(']')
                        severity = parts[3][severity_start+1:severity_end]
                        message = parts[3][severity_end+2:].strip()

                        lint_err = LintError(
                            line=int(parts[1]) if parts[1].isdigit() else 0,
                            column=int(parts[2]) if parts[2].isdigit() else 0,
                            code="YAML",
                            message=message,
                            severity=severity
                        )

                        if severity == "error":
                            errors.append(lint_err)
                        else:
                            warnings.append(lint_err)
                except (ValueError, IndexError):
                    continue

        return errors, warnings

    async def _lint_json(self, file_path: str) -> LintResult:
        """Validate JSON syntax using Python's built-in parser."""
        try:
            with open(file_path, 'r') as f:
                content = f.read()

            json.loads(content)

            return LintResult(
                status=LintStatus.PASSED,
                errors=[],
                warnings=[],
                summary="Valid JSON syntax",
                linter_used="python-json"
            )
        except json.JSONDecodeError as e:
            return LintResult(
                status=LintStatus.ERROR,
                errors=[LintError(
                    line=e.lineno or 0,
                    column=e.colno or 0,
                    code="JSON_SYNTAX",
                    message=e.msg
                )],
                warnings=[],
                summary=f"Invalid JSON: {e.msg}",
                linter_used="python-json"
            )
        except Exception as e:
            return LintResult(
                status=LintStatus.ERROR,
                errors=[LintError(0, 0, "FILE_ERROR", str(e))],
                warnings=[],
                summary=f"Failed to read file: {str(e)}",
                linter_used="python-json"
            )

    def _get_install_command(self, linter: str) -> str:
        """Get the installation command for a linter."""
        commands = {
            "flake8": "pip install flake8",
            "tsc": "npm install -g typescript",
            "eslint": "npm install -g eslint",
            "yamllint": "pip install yamllint"
        }
        return commands.get(linter, f"Install {linter}")


# Singleton instance
_lint_middleware: Optional[LintMiddleware] = None


def get_lint_middleware() -> LintMiddleware:
    """Get or create the lint middleware singleton."""
    global _lint_middleware
    if _lint_middleware is None:
        _lint_middleware = LintMiddleware()
    return _lint_middleware


async def lint_after_write(file_path: str) -> Dict[str, Any]:
    """
    Convenience function to lint a file after writing.

    Args:
        file_path: Path to the file that was just written

    Returns:
        Dictionary with lint results to merge into tool response
    """
    middleware = get_lint_middleware()
    result = await middleware.lint_file(file_path)
    return result.to_dict()
