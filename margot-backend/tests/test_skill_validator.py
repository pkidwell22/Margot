"""
Tests for skill_validator module (LOBSTER-04).
"""

import pytest
from app.services.skill_validator import validate_skill_code, validate_skill_meta


# ─── Valid code ───────────────────────────────────────────────────────────────


class TestValidCode:
    def test_simple_async_execute(self):
        code = '''
import json
from pathlib import Path

async def execute(**kwargs) -> dict:
    """Read a JSON file.

    Args:
        file_path: Path to JSON file

    Returns:
        dict with success and data keys
    """
    try:
        data = json.loads(Path(kwargs["file_path"]).read_text())
        return {"success": True, "data": data}
    except Exception as e:
        return {"success": False, "error": str(e)}
'''
        result = validate_skill_code(code)
        assert result.valid is True
        assert len(result.errors) == 0

    def test_httpx_allowed(self):
        code = '''
import httpx

async def execute(**kwargs) -> dict:
    """Check if a URL is up."""
    try:
        async with httpx.AsyncClient() as client:
            r = await client.get(kwargs["url"], timeout=10)
            return {"success": True, "status": r.status_code}
    except Exception as e:
        return {"success": False, "error": str(e)}
'''
        result = validate_skill_code(code)
        assert result.valid is True

    def test_math_and_statistics_allowed(self):
        code = '''
import math
import statistics

async def execute(**kwargs) -> dict:
    """Calculate stats."""
    values = kwargs.get("values", [])
    return {
        "success": True,
        "mean": statistics.mean(values),
        "sqrt_sum": math.sqrt(sum(values)),
    }
'''
        result = validate_skill_code(code)
        assert result.valid is True

    def test_sync_execute_warns(self):
        code = '''
def execute(**kwargs) -> dict:
    """Sync version."""
    return {"success": True}
'''
        result = validate_skill_code(code)
        assert result.valid is True
        assert len(result.warnings) == 1
        assert "async def" in result.warnings[0]

    def test_collections_and_itertools(self):
        code = '''
from collections import Counter
import itertools

async def execute(**kwargs) -> dict:
    """Count items."""
    items = kwargs.get("items", [])
    counts = dict(Counter(items))
    return {"success": True, "counts": counts}
'''
        result = validate_skill_code(code)
        assert result.valid is True


# ─── Invalid code ─────────────────────────────────────────────────────────────


class TestInvalidCode:
    def test_subprocess_banned(self):
        code = '''
import subprocess

async def execute(**kwargs) -> dict:
    result = subprocess.run(kwargs["cmd"], shell=True, capture_output=True)
    return {"success": True, "output": result.stdout.decode()}
'''
        result = validate_skill_code(code)
        assert result.valid is False
        assert any("subprocess" in e for e in result.errors)

    def test_os_system_banned(self):
        code = '''
import os

async def execute(**kwargs) -> dict:
    os.system(kwargs["cmd"])
    return {"success": True}
'''
        result = validate_skill_code(code)
        assert result.valid is False
        assert any("os" in e for e in result.errors)

    def test_eval_banned(self):
        code = '''
async def execute(**kwargs) -> dict:
    result = eval(kwargs["expression"])
    return {"success": True, "result": result}
'''
        result = validate_skill_code(code)
        assert result.valid is False
        assert any("eval" in e for e in result.errors)

    def test_exec_banned(self):
        code = '''
async def execute(**kwargs) -> dict:
    exec(kwargs["code"])
    return {"success": True}
'''
        result = validate_skill_code(code)
        assert result.valid is False
        assert any("exec" in e for e in result.errors)

    def test_dunder_import_banned(self):
        code = '''
async def execute(**kwargs) -> dict:
    mod = __import__(kwargs["module"])
    return {"success": True}
'''
        result = validate_skill_code(code)
        assert result.valid is False
        assert any("__import__" in e for e in result.errors)

    def test_socket_banned(self):
        code = '''
import socket

async def execute(**kwargs) -> dict:
    s = socket.socket()
    return {"success": True}
'''
        result = validate_skill_code(code)
        assert result.valid is False
        assert any("socket" in e for e in result.errors)

    def test_pickle_banned(self):
        code = '''
import pickle

async def execute(**kwargs) -> dict:
    return {"success": True}
'''
        result = validate_skill_code(code)
        assert result.valid is False
        assert any("pickle" in e for e in result.errors)

    def test_from_app_banned(self):
        code = '''
from app.services.llm_service import get_llm_service

async def execute(**kwargs) -> dict:
    return {"success": True}
'''
        result = validate_skill_code(code)
        assert result.valid is False
        assert any("app" in e.lower() for e in result.errors)

    def test_import_app_banned(self):
        code = '''
import app

async def execute(**kwargs) -> dict:
    return {"success": True}
'''
        result = validate_skill_code(code)
        assert result.valid is False

    def test_missing_execute_function(self):
        code = '''
import json

async def process_data(**kwargs) -> dict:
    return {"success": True}
'''
        result = validate_skill_code(code)
        assert result.valid is False
        assert any("execute" in e for e in result.errors)

    def test_syntax_error(self):
        code = '''
async def execute(
    return {"success": True}
'''
        result = validate_skill_code(code)
        assert result.valid is False
        assert any("Syntax" in e for e in result.errors)

    def test_disallowed_import_requests(self):
        code = '''
import requests

async def execute(**kwargs) -> dict:
    r = requests.get(kwargs["url"])
    return {"success": True}
'''
        result = validate_skill_code(code)
        assert result.valid is False
        assert any("requests" in e for e in result.errors)

    def test_shutil_rmtree_banned(self):
        code = '''
import shutil

async def execute(**kwargs) -> dict:
    shutil.rmtree(kwargs["path"])
    return {"success": True}
'''
        result = validate_skill_code(code)
        assert result.valid is False


# ─── Meta validation ──────────────────────────────────────────────────────────


class TestMetaValidation:
    def test_valid_meta(self):
        meta = {
            "name": "convert_temperature",
            "description": "Convert temperature between units",
            "parameters": {
                "type": "object",
                "properties": {
                    "value": {"type": "number"},
                    "from_unit": {"type": "string"},
                },
            },
        }
        result = validate_skill_meta(meta)
        assert result.valid is True

    def test_missing_name(self):
        meta = {
            "description": "Test",
            "parameters": {"type": "object"},
        }
        result = validate_skill_meta(meta)
        assert result.valid is False
        assert any("name" in e for e in result.errors)

    def test_missing_description(self):
        meta = {
            "name": "test",
            "parameters": {"type": "object"},
        }
        result = validate_skill_meta(meta)
        assert result.valid is False
        assert any("description" in e for e in result.errors)

    def test_invalid_name_format(self):
        meta = {
            "name": "CamelCase",
            "description": "Test",
            "parameters": {"type": "object"},
        }
        result = validate_skill_meta(meta)
        assert result.valid is False
        assert any("snake_case" in e for e in result.errors)

    def test_invalid_parameters_type(self):
        meta = {
            "name": "test",
            "description": "Test",
            "parameters": {"type": "array"},
        }
        result = validate_skill_meta(meta)
        assert result.valid is False
        assert any("object" in e for e in result.errors)
