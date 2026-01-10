# Freya Harness Phase 1: Lint-on-Save Middleware

## Overview

**Ticket ID**: freya-harness-001
**Priority**: HIGH
**Effort**: 4-6 hours
**Dependencies**: Existing Freya implementation (coding-subagent-001 through 006)

## Problem Statement

Currently, when Freya writes code:
1. File is saved to disk
2. Tool returns "File written successfully"
3. Freya has NO idea if the code has syntax errors
4. User discovers the error when they try to run it
5. User tells Freya "it's broken"
6. Freya has to re-read the file to understand what went wrong

**This wastes tokens, time, and creates a poor user experience.**

## Solution

Implement a **Lint-on-Save Middleware** that:
1. Intercepts `write_file` tool calls
2. After saving, runs the appropriate linter based on file extension
3. If linter finds errors, returns them in the tool response
4. Freya immediately sees errors and can self-correct

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                    Freya (MiniMax-M2)                            │
│                                                                  │
│  "Write this Python function to file.py"                        │
└──────────────────────────┬───────────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────────┐
│                    write_file Tool                               │
│                                                                  │
│  1. Validate sandbox path                                        │
│  2. Write content to file                                        │
│  3. ──► LINT MIDDLEWARE ◄──                                     │
│     a. Detect file extension (.py, .ts, .js, etc.)              │
│     b. Run appropriate linter                                    │
│     c. Parse linter output                                       │
│  4. Return result + lint feedback                                │
└──────────────────────────┬───────────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────────┐
│  Tool Response (if lint errors):                                 │
│                                                                  │
│  {                                                               │
│    "success": true,                                              │
│    "file_path": "/path/to/file.py",                             │
│    "bytes_written": 1234,                                        │
│    "lint_status": "ERROR",                                       │
│    "lint_errors": [                                              │
│      {                                                           │
│        "line": 12,                                               │
│        "column": 5,                                              │
│        "code": "E302",                                           │
│        "message": "expected 2 blank lines, found 1"              │
│      }                                                           │
│    ],                                                            │
│    "lint_summary": "3 errors found. Fix before proceeding."     │
│  }                                                               │
└─────────────────────────────────────────────────────────────────┘
```

## Supported Linters

| Extension | Linter | Command | Install |
|-----------|--------|---------|---------|
| `.py` | flake8 | `flake8 --format=json {file}` | `pip install flake8` |
| `.py` | mypy (optional) | `mypy --output json {file}` | `pip install mypy` |
| `.ts`, `.tsx` | TypeScript | `tsc --noEmit {file}` | `npm install -g typescript` |
| `.js`, `.jsx` | ESLint | `eslint --format json {file}` | `npm install -g eslint` |
| `.json` | jq (syntax only) | `jq '.' {file}` | `brew install jq` |
| `.yaml`, `.yml` | yamllint | `yamllint -f parsable {file}` | `pip install yamllint` |

## Implementation

### File: `app/services/coding_agent/lint_middleware.py`

```python
"""
Lint-on-Save Middleware for Freya Coding Agent

Intercepts write_file operations and automatically validates code quality.
"""

import asyncio
import json
import subprocess
import os
from pathlib import Path
from typing import Optional, Dict, Any, List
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
            "command": ["flake8", "--format=json", "--max-line-length=120"],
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
    
    def _parse_flake8_output(self, output: str, file_path: str) -> tuple[List[LintError], List[LintError]]:
        """Parse flake8 JSON output."""
        errors = []
        warnings = []
        
        if not output.strip():
            return errors, warnings
        
        try:
            # flake8 --format=json outputs one JSON object per line
            for line in output.strip().split('\n'):
                if not line.strip():
                    continue
                try:
                    # Parse as JSON if possible
                    data = json.loads(line)
                    # Handle dict format
                    if isinstance(data, dict):
                        for file_errors in data.values():
                            for err in file_errors:
                                lint_err = LintError(
                                    line=err.get("line_number", 0),
                                    column=err.get("column_number", 0),
                                    code=err.get("code", ""),
                                    message=err.get("text", "")
                                )
                                if err.get("code", "").startswith("W"):
                                    warnings.append(lint_err)
                                else:
                                    errors.append(lint_err)
                except json.JSONDecodeError:
                    # Fallback: parse standard flake8 output format
                    # file.py:10:5: E302 expected 2 blank lines, found 1
                    if ':' in line:
                        parts = line.split(':', 3)
                        if len(parts) >= 4:
                            lint_err = LintError(
                                line=int(parts[1]) if parts[1].isdigit() else 0,
                                column=int(parts[2]) if parts[2].isdigit() else 0,
                                code=parts[3].split()[0] if parts[3].strip() else "",
                                message=parts[3].strip()
                            )
                            if lint_err.code.startswith("W"):
                                warnings.append(lint_err)
                            else:
                                errors.append(lint_err)
        except Exception as e:
            logger.warning(f"[LINT] Failed to parse flake8 output: {e}")
            errors.append(LintError(0, 0, "PARSE_ERROR", f"Failed to parse linter output: {e}"))
        
        return errors, warnings
    
    def _parse_tsc_output(self, output: str, file_path: str) -> tuple[List[LintError], List[LintError]]:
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
    
    def _parse_eslint_output(self, output: str, file_path: str) -> tuple[List[LintError], List[LintError]]:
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
                        code=msg.get("ruleId", ""),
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
    
    def _parse_yamllint_output(self, output: str, file_path: str) -> tuple[List[LintError], List[LintError]]:
        """Parse yamllint parsable output."""
        errors = []
        warnings = []
        
        # Format: file.yaml:10:5: [error] too many spaces after colon (colons)
        for line in output.strip().split('\n'):
            if ':' in line and '[' in line:
                try:
                    parts = line.split(':', 3)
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
```

### Integration Point: `app/mcp/tools/coding_tools.py`

Modify the `write_file` implementation to include linting:

```python
# In the write_file tool handler

async def write_file(path: str, content: str) -> Dict[str, Any]:
    """Write content to file with automatic linting."""
    from app.services.coding_agent.lint_middleware import lint_after_write
    
    # Existing sandbox validation
    validated_path = validate_sandbox_path(path)
    
    # Write the file
    with open(validated_path, 'w') as f:
        f.write(content)
    
    bytes_written = len(content.encode('utf-8'))
    
    # Run lint middleware
    lint_result = await lint_after_write(validated_path)
    
    # Combine results
    response = {
        "success": True,
        "file_path": validated_path,
        "bytes_written": bytes_written,
        **lint_result  # Merge lint status, errors, summary
    }
    
    # Log for debugging
    if lint_result["lint_status"] == "ERROR":
        logger.warning(f"[FREYA] File written with lint errors: {validated_path}")
    
    return response
```

### System Prompt Update

Add to Freya's system prompt (`prompts/freya_coding.txt`):

```
## Automatic Code Linting

When you write files, the harness automatically runs linters and reports results.

**Lint Status Values:**
- PASSED: No issues found. Code looks good!
- ERROR: Critical errors found. You MUST fix these before proceeding.
- WARNING: Non-critical issues. Consider fixing for cleaner code.
- SKIPPED: No linter available for this file type.

**When you see lint errors:**
1. Read the error messages carefully (line, column, code, message)
2. Fix ALL errors before telling the user you're done
3. Re-write the file with corrections
4. The linter will run again automatically

**Example lint error response:**
```json
{
  "success": true,
  "file_path": "/path/to/file.py",
  "lint_status": "ERROR",
  "lint_errors": [
    {"line": 12, "column": 5, "code": "E302", "message": "expected 2 blank lines, found 1"}
  ],
  "lint_summary": "1 error(s) found. Fix before proceeding."
}
```

**Your response when errors exist:**
"I've written the file but the linter found issues. Let me fix them..."
[Then immediately re-write with corrections]
```

## Testing

### Unit Tests: `tests/test_lint_middleware.py`

```python
import pytest
from app.services.coding_agent.lint_middleware import (
    LintMiddleware,
    LintStatus,
    lint_after_write
)
import tempfile
import os


@pytest.fixture
def middleware():
    return LintMiddleware()


class TestLintMiddleware:
    
    @pytest.mark.asyncio
    async def test_valid_python_file(self, middleware):
        """Valid Python should pass linting."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False) as f:
            f.write("def hello():\n    return 'world'\n")
            f.flush()
            
            result = await middleware.lint_file(f.name)
            
            assert result.status == LintStatus.PASSED
            assert len(result.errors) == 0
            os.unlink(f.name)
    
    @pytest.mark.asyncio
    async def test_invalid_python_file(self, middleware):
        """Python with syntax errors should fail."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False) as f:
            f.write("def hello(\n    return 'world'\n")  # Missing closing paren
            f.flush()
            
            result = await middleware.lint_file(f.name)
            
            assert result.status == LintStatus.ERROR
            assert len(result.errors) > 0
            os.unlink(f.name)
    
    @pytest.mark.asyncio
    async def test_valid_json_file(self, middleware):
        """Valid JSON should pass."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            f.write('{"key": "value"}')
            f.flush()
            
            result = await middleware.lint_file(f.name)
            
            assert result.status == LintStatus.PASSED
            os.unlink(f.name)
    
    @pytest.mark.asyncio
    async def test_invalid_json_file(self, middleware):
        """Invalid JSON should fail."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            f.write('{"key": }')  # Invalid JSON
            f.flush()
            
            result = await middleware.lint_file(f.name)
            
            assert result.status == LintStatus.ERROR
            assert "JSON" in result.errors[0].code
            os.unlink(f.name)
    
    @pytest.mark.asyncio
    async def test_unsupported_extension(self, middleware):
        """Unsupported file types should be skipped."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.xyz', delete=False) as f:
            f.write("random content")
            f.flush()
            
            result = await middleware.lint_file(f.name)
            
            assert result.status == LintStatus.SKIPPED
            os.unlink(f.name)
    
    @pytest.mark.asyncio
    async def test_lint_after_write_integration(self):
        """Integration test for lint_after_write function."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False) as f:
            f.write("x = 1\n")
            f.flush()
            
            result = await lint_after_write(f.name)
            
            assert "lint_status" in result
            assert "lint_summary" in result
            os.unlink(f.name)
```

## Success Criteria

1. ✅ `LintMiddleware` class created with support for Python, TypeScript, JavaScript, JSON, YAML
2. ✅ Linter availability detection on startup
3. ✅ Async linter execution with timeout protection
4. ✅ Structured error output with line/column/code/message
5. ✅ Integration with `write_file` tool
6. ✅ System prompt updated with linting instructions
7. ✅ Unit tests passing (6+ test cases)
8. ✅ Freya self-corrects when lint errors found

## Rollback Plan

If issues arise:
1. Comment out the `lint_after_write()` call in `write_file` tool
2. Remove lint fields from response
3. Tool returns to previous behavior

## Dependencies

Ensure these are installed:
```bash
# Python linters
pip install flake8 yamllint

# TypeScript/JavaScript (optional)
npm install -g typescript eslint
```

## Files to Create/Modify

| File | Action |
|------|--------|
| `app/services/coding_agent/lint_middleware.py` | CREATE |
| `app/services/coding_agent/__init__.py` | UPDATE (add export) |
| `app/mcp/tools/coding_tools.py` | UPDATE (integrate lint) |
| `prompts/freya_coding.txt` | UPDATE (add lint docs) |
| `tests/test_lint_middleware.py` | CREATE |

## Estimated Time

- Implementation: 2-3 hours
- Testing: 1-2 hours
- Documentation: 30 minutes
- **Total: 4-6 hours**