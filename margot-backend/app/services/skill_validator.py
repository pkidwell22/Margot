"""
Skill code validation — static analysis for generated skills.

LOBSTER-04: Validates generated Python code for safety and contract compliance.
"""

import ast
import re
from dataclasses import dataclass, field
from typing import List


@dataclass
class ValidationResult:
    valid: bool = True
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


# Allowed standard library modules
ALLOWED_STDLIB = {
    "json", "csv", "re", "datetime", "math", "statistics",
    "pathlib", "collections", "itertools", "functools",
    "urllib", "base64", "hashlib", "textwrap", "html",
    "xml", "typing", "dataclasses", "enum", "string",
    "decimal", "fractions", "operator", "copy",
}

# Allowed third-party packages
ALLOWED_THIRDPARTY = {
    "httpx", "aiohttp", "bs4", "pydantic", "PIL",
}

# Banned patterns (regex on raw code)
BANNED_PATTERNS = [
    r"\bos\.system\b",
    r"\bsubprocess\b",
    r"\beval\s*\(",
    r"\bexec\s*\(",
    r"\b__import__\b",
    r"\bopen\s*\([^)]*['\"]w['\"]",  # open() for writing
    r"\bopen\s*\([^)]*['\"]a['\"]",  # open() for appending
    r"\bopen\s*\([^)]*,\s*['\"][wa]",  # open(path, 'w'/'a')
    r"\bshutil\.rmtree\b",
    r"\bos\.remove\b",
    r"\bos\.unlink\b",
    r"\bos\.rmdir\b",
    r"\bsocket\b",
    r"\bctypes\b",
    r"\bpickle\b",
    r"\bshelve\b",
    r"\bfrom\s+app\b",   # Block access to Margot internals
    r"\bimport\s+app\b", # Block access to Margot internals
]


def validate_skill_code(code: str) -> ValidationResult:
    """
    Validate generated skill code for safety and contract compliance.

    Checks:
    1. Syntax is valid Python
    2. Has async def execute(**kwargs) -> dict function
    3. No banned imports or patterns
    4. Only allowed modules imported
    """
    result = ValidationResult(valid=True)

    # Check 1: Valid Python syntax
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        result.valid = False
        result.errors.append(f"Syntax error: {e}")
        return result

    # Check 2: Has execute function with correct signature
    has_execute = False
    for node in ast.walk(tree):
        if isinstance(node, ast.AsyncFunctionDef) and node.name == "execute":
            has_execute = True
            break
        if isinstance(node, ast.FunctionDef) and node.name == "execute":
            result.warnings.append(
                "execute() should be 'async def', not 'def'. Will still work but may block."
            )
            has_execute = True
            break

    if not has_execute:
        result.valid = False
        result.errors.append("Missing required function: async def execute(**kwargs) -> dict")
        return result

    # Check 3: Banned patterns (regex on raw code)
    for pattern in BANNED_PATTERNS:
        matches = re.findall(pattern, code)
        if matches:
            result.valid = False
            result.errors.append(f"Banned pattern found: {pattern} (matches: {matches[:3]})")

    # Check 4: Import validation (AST-based)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                module_root = alias.name.split(".")[0]
                if module_root not in ALLOWED_STDLIB and module_root not in ALLOWED_THIRDPARTY:
                    result.valid = False
                    result.errors.append(f"Disallowed import: {alias.name}")

        if isinstance(node, ast.ImportFrom):
            if node.module:
                module_root = node.module.split(".")[0]
                if module_root not in ALLOWED_STDLIB and module_root not in ALLOWED_THIRDPARTY:
                    result.valid = False
                    result.errors.append(f"Disallowed import: from {node.module}")

    return result


def validate_skill_meta(meta: dict) -> ValidationResult:
    """Validate skill metadata schema."""
    result = ValidationResult(valid=True)

    required_fields = ["name", "description", "parameters"]
    for f in required_fields:
        if f not in meta:
            result.valid = False
            result.errors.append(f"Missing required field: {f}")

    if "name" in meta:
        if not re.match(r"^[a-z][a-z0-9_]*$", meta["name"]):
            result.valid = False
            result.errors.append(
                f"Invalid skill name: {meta['name']}. Must be snake_case."
            )

    if "parameters" in meta:
        params = meta["parameters"]
        if not isinstance(params, dict) or params.get("type") != "object":
            result.valid = False
            result.errors.append(
                "parameters must be a JSON Schema object with type: 'object'"
            )

    return result
