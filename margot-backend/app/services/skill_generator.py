"""
Skill generation pipeline.
Generates, validates, tests, and persists executable Python skills.

LOBSTER-04: Full pipeline from natural language description to runnable skill.
"""

import asyncio
import json
import logging
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from app.services.skill_validator import (
    ALLOWED_STDLIB,
    ALLOWED_THIRDPARTY,
    validate_skill_code,
    validate_skill_meta,
)

logger = logging.getLogger(__name__)

GENERATED_SKILLS_DIR = Path(__file__).parent.parent.parent / "generated_skills"
REGISTRY_FILE = GENERATED_SKILLS_DIR / "registry.json"

# LLM prompt for skill generation
SKILL_GEN_PROMPT = """You are a Python skill generator for an AI assistant called Margot.

Generate a Python skill for the following task:

{description}

You must produce a JSON response with exactly these keys:

1. "skill_name": snake_case name (e.g., "check_ssl_expiry", "convert_csv_to_json")

2. "skill_py": A Python module string containing an async function with this EXACT signature:

   async def execute(**kwargs) -> dict:

   Rules:
   - Must return a dict with at least a "success" key (bool)
   - Must handle ALL errors internally (try/except, return error dict, never raise)
   - Must include a docstring with Args and Returns
   - Only these stdlib imports: {allowed_stdlib}
   - Only these third-party imports: {allowed_thirdparty}
   - NEVER use: os.system, subprocess, eval, exec, __import__, open() for writing
   - For HTTP requests, use httpx (async): `import httpx; async with httpx.AsyncClient() as client: ...`
   - For file reading, use pathlib: `from pathlib import Path; content = Path(path).read_text()`

3. "skill_meta": A JSON object with:
   - "name": same as skill_name
   - "description": One clear sentence
   - "parameters": JSON Schema object defining the function's parameters
   - "tags": list of category strings

4. "test_py": A pytest module string with at least 2 tests:
   - One happy-path test
   - One error-handling test
   - Use pytest.mark.asyncio for async tests
   - Import from skill: `from skill import execute`

Respond with ONLY valid JSON. No markdown, no backticks, no explanation."""


class SkillGenerator:
    """Generates, validates, tests, and persists executable skills."""

    def __init__(self):
        GENERATED_SKILLS_DIR.mkdir(exist_ok=True)
        if not REGISTRY_FILE.exists():
            REGISTRY_FILE.write_text(json.dumps({"skills": {}, "version": 1}))

    async def create_skill(
        self,
        description: str,
        model: str = "openai/gpt-4o-mini",
        test_timeout: int = 30,
    ) -> dict:
        """
        Full pipeline: generate -> validate -> test -> persist.

        Returns dict with success status and details.
        """
        logger.info(f"[SKILL-GEN] Creating skill: {description[:100]}...")

        # Step 1: Generate code via LLM
        try:
            generated = await self._generate_code(description, model)
        except Exception as e:
            logger.error(f"[SKILL-GEN] Code generation failed: {e}")
            return {"success": False, "error": f"Code generation failed: {str(e)}"}

        skill_name = generated["skill_name"]
        logger.info(f"[SKILL-GEN] Generated skill: {skill_name}")

        # Step 2: Validate code (static analysis)
        code_validation = validate_skill_code(generated["skill_py"])
        if not code_validation.valid:
            logger.warning(f"[SKILL-GEN] Validation failed: {code_validation.errors}")
            return {
                "success": False,
                "error": f"Code validation failed: {'; '.join(code_validation.errors)}",
                "skill_name": skill_name,
            }

        meta_validation = validate_skill_meta(generated["skill_meta"])
        if not meta_validation.valid:
            logger.warning(f"[SKILL-GEN] Meta validation failed: {meta_validation.errors}")
            return {
                "success": False,
                "error": f"Schema validation failed: {'; '.join(meta_validation.errors)}",
                "skill_name": skill_name,
            }

        # Step 3: Write to temp directory
        temp_dir = GENERATED_SKILLS_DIR / f".tmp_{skill_name}"
        temp_dir.mkdir(exist_ok=True)
        try:
            (temp_dir / "skill.py").write_text(generated["skill_py"])
            (temp_dir / "skill_meta.json").write_text(
                json.dumps(generated["skill_meta"], indent=2)
            )
            (temp_dir / "test_skill.py").write_text(generated["test_py"])
        except Exception as e:
            shutil.rmtree(temp_dir, ignore_errors=True)
            return {"success": False, "error": f"Failed to write files: {str(e)}"}

        # Step 4: Run tests in subprocess
        test_result = await self._run_tests(temp_dir, timeout=test_timeout)
        if not test_result["passed"]:
            logger.warning(
                f"[SKILL-GEN] Tests failed for {skill_name}: {test_result['output']}"
            )
            shutil.rmtree(temp_dir, ignore_errors=True)
            return {
                "success": False,
                "error": f"Tests failed: {test_result['output'][:500]}",
                "skill_name": skill_name,
            }

        # Step 5: Move to permanent location
        final_dir = GENERATED_SKILLS_DIR / skill_name
        if final_dir.exists():
            shutil.rmtree(final_dir)
        temp_dir.rename(final_dir)

        # Step 6: Update registry
        meta = generated["skill_meta"]
        meta["test_status"] = "passed"
        meta["created_at"] = datetime.now(timezone.utc).isoformat()
        meta["usage_count"] = 0
        meta["last_used"] = None
        self._update_registry(skill_name, meta)

        logger.info(f"[SKILL-GEN] Skill '{skill_name}' created and persisted")

        return {
            "success": True,
            "skill_name": skill_name,
            "description": meta["description"],
            "parameters": meta["parameters"],
            "test_status": "passed",
            "message": f"Skill '{skill_name}' created successfully. Available as tool 'skill_{skill_name}'.",
        }

    async def _generate_code(self, description: str, model: str) -> dict:
        """Use LLM to generate skill code."""
        from app.services.llm_service import get_llm_service

        prompt = SKILL_GEN_PROMPT.format(
            description=description,
            allowed_stdlib=", ".join(sorted(ALLOWED_STDLIB)),
            allowed_thirdparty=", ".join(sorted(ALLOWED_THIRDPARTY)),
        )

        llm = get_llm_service()
        response = await llm.get_completion(
            messages=[{"role": "user", "content": prompt}],
            model=model,
            temperature=0.2,
            max_tokens=4096,
        )

        text = response["content"].strip()

        # Handle markdown fencing
        if text.startswith("```"):
            text = text.split("\n", 1)[1]   # Remove first line
            text = text.rsplit("```", 1)[0]  # Remove last fence

        return json.loads(text)

    async def _run_tests(self, skill_dir: Path, timeout: int = 30) -> dict:
        """Run tests in a subprocess with timeout."""
        try:
            proc = await asyncio.create_subprocess_exec(
                "python3", "-m", "pytest",
                str(skill_dir / "test_skill.py"),
                "-v", "--tb=short", "--no-header",
                cwd=str(skill_dir),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env={
                    **os.environ,
                    "PYTHONPATH": str(skill_dir),
                },
            )

            stdout, stderr = await asyncio.wait_for(
                proc.communicate(),
                timeout=timeout,
            )

            output = stdout.decode() + stderr.decode()
            passed = proc.returncode == 0

            return {"passed": passed, "output": output, "returncode": proc.returncode}

        except asyncio.TimeoutError:
            proc.kill()
            return {
                "passed": False,
                "output": f"Tests timed out after {timeout}s",
                "returncode": -1,
            }
        except Exception as e:
            return {"passed": False, "output": str(e), "returncode": -1}

    def _update_registry(self, skill_name: str, meta: dict):
        """Update the registry.json file."""
        registry = self._load_registry()
        registry["skills"][skill_name] = meta
        REGISTRY_FILE.write_text(json.dumps(registry, indent=2, default=str))

    def _load_registry(self) -> dict:
        """Load the registry from disk."""
        if REGISTRY_FILE.exists():
            return json.loads(REGISTRY_FILE.read_text())
        return {"skills": {}, "version": 1}

    def get_all_skills(self) -> dict:
        """Return all registered skills."""
        return self._load_registry()["skills"]

    def delete_skill(self, skill_name: str) -> bool:
        """Delete a skill from disk and registry."""
        skill_dir = GENERATED_SKILLS_DIR / skill_name
        if skill_dir.exists():
            shutil.rmtree(skill_dir)

        registry = self._load_registry()
        if skill_name in registry["skills"]:
            del registry["skills"][skill_name]
            REGISTRY_FILE.write_text(json.dumps(registry, indent=2))
            return True
        return False

    def list_skills(self) -> list:
        """Return a list of skill summaries."""
        skills = self.get_all_skills()
        return [
            {
                "name": name,
                "description": meta.get("description", ""),
                "created_at": meta.get("created_at"),
                "usage_count": meta.get("usage_count", 0),
            }
            for name, meta in skills.items()
        ]
