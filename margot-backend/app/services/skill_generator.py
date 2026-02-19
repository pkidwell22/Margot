"""
Skill generation pipeline.
Generates, validates, tests, and persists executable Python skills.

LOBSTER-04: Full pipeline from natural language description to runnable skill.
"""

import asyncio
import hashlib
import json
import logging
import os
import shutil
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

try:
    import fcntl
except ImportError:  # pragma: no cover - non-POSIX platforms
    fcntl = None

from app.services.skill_validator import (
    ALLOWED_STDLIB,
    ALLOWED_THIRDPARTY,
    validate_skill_code,
    validate_skill_meta,
)

logger = logging.getLogger(__name__)

GENERATED_SKILLS_DIR = Path(__file__).parent.parent.parent / "generated_skills"
REGISTRY_FILE = GENERATED_SKILLS_DIR / "registry.json"
CANDIDATES_DIR = GENERATED_SKILLS_DIR / ".candidates"
CANDIDATE_INDEX_FILE = CANDIDATES_DIR / "index.json"


@contextmanager
def _candidate_index_lock():
    """Acquire an exclusive file lock for candidate index writes."""
    lock_path = CANDIDATE_INDEX_FILE.with_suffix(".lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)

    if fcntl is None:
        yield
        return

    with lock_path.open("w") as lock_file:
        fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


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


# LLM prompt for candidate skill generation from trace context
CANDIDATE_SKILL_PROMPT = """You are a Python skill generator for an AI assistant called Margot.

A browser automation task has failed. Generate a recovery skill based on this trace context:

- Domain: {domain}
- Failure code: {failure_code}
- Failure message: {failure_message}
- Checkpoint sequence: {checkpoint_sequence}
- Fallback selectors: {fallback_selectors}
- Task hash: {task_hash}

Generate a Python skill that could handle this failure scenario.

You must produce a JSON response with exactly these keys:

1. "skill_name": snake_case name prefixed with "candidate_" (e.g., "candidate_handle_linkedin_ui_not_found")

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
   - "name": same as skill_name (must start with "candidate_")
   - "description": One clear sentence describing the recovery action
   - "parameters": JSON Schema object defining the function's parameters
   - "tags": list including "candidate" and the domain (e.g., ["candidate", "linkedin.com"])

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
            logger.warning(
                f"[SKILL-GEN] Meta validation failed: {meta_validation.errors}"
            )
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
            text = text.split("\n", 1)[1]  # Remove first line
            text = text.rsplit("```", 1)[0]  # Remove last fence

        return json.loads(text)

    async def _run_tests(self, skill_dir: Path, timeout: int = 30) -> dict:
        """Run tests in a subprocess with timeout."""
        proc = None
        try:
            proc = await asyncio.create_subprocess_exec(
                "python3",
                "-m",
                "pytest",
                str(skill_dir / "test_skill.py"),
                "-v",
                "--tb=short",
                "--no-header",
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
            if proc is not None:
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

    # ── LOBSTER2-006: Candidate Skill Builder from Trace ─────────────────

    async def create_candidate_from_trace(
        self, trace_id: str, model: str = "openai/gpt-4o-mini"
    ) -> dict:
        """
        Generate a quarantined candidate skill from a failure trace.

        Orchestrates: load → extract → generate → validate → persist → index → emit.
        Returns a result dict with success status and candidate details.
        """
        # 1. Load trace
        trace = self._load_trace(trace_id)
        if trace is None:
            # Distinguish missing vs corrupt by checking file existence
            from app.config import settings as _settings

            trace_path = (
                Path(_settings.lobster2_artifacts_dir) / "traces" / f"{trace_id}.json"
            )
            if not trace_path.exists():
                return {"success": False, "error": f"Trace '{trace_id}' not found"}
            return {"success": False, "error": f"Trace '{trace_id}' is corrupt"}

        # 2. Extract trace context
        context = self._extract_trace_context(trace)
        if context is None:
            raw_code = trace.get("failure", {}).get("code", "")
            return {
                "success": False,
                "error": (
                    f"Trace failure code '{raw_code}' is not a canonical "
                    f"FailureCode from 004"
                ),
            }

        # 3. Compute identifiers
        selector_signature = self._compute_selector_signature(
            context["fallback_selectors"]
        )
        candidate_id = self._compute_candidate_id(
            trace_id, context["failure_code"], context["domain"], selector_signature
        )

        # 4. Generate code via LLM
        try:
            generated = await self._generate_candidate_code(context, model)
        except Exception as e:
            logger.error(f"[SKILL-CANDIDATE] Code generation failed: {e}")
            return {"success": False, "error": f"Code generation failed: {str(e)}"}

        generated_name = generated.get("skill_name")
        if not isinstance(generated_name, str) or not generated_name.startswith(
            "candidate_"
        ):
            return {
                "success": False,
                "error": (
                    "Generated candidate skill_name must start with 'candidate_'"
                ),
            }

        generated_meta = generated.get("skill_meta")
        generated_meta_name = (
            generated_meta.get("name") if isinstance(generated_meta, dict) else None
        )
        if (
            not isinstance(generated_meta_name, str)
            or not generated_meta_name.startswith("candidate_")
            or generated_meta_name != generated_name
        ):
            return {
                "success": False,
                "error": (
                    "Generated candidate skill_meta.name must match skill_name "
                    "and start with 'candidate_'"
                ),
            }

        # 5. Validate code
        code_validation = validate_skill_code(generated["skill_py"])
        if not code_validation.valid:
            return {
                "success": False,
                "error": (
                    f"Code validation failed: {'; '.join(code_validation.errors)}"
                ),
            }

        meta_validation = validate_skill_meta(generated["skill_meta"])
        if not meta_validation.valid:
            return {
                "success": False,
                "error": (
                    f"Schema validation failed: {'; '.join(meta_validation.errors)}"
                ),
            }

        # 6. Build failure fingerprint
        failure_fingerprint = {
            "domain": context["domain"],
            "checkpoint": context["checkpoint"],
            "failure_code": context["failure_code"],
            "selector_signature": selector_signature,
        }

        # 7. Persist candidate files
        try:
            self._persist_candidate(
                candidate_id,
                generated,
                trace_id,
                context,
                selector_signature,
                failure_fingerprint,
            )
        except Exception as e:
            # Clean up partial writes
            candidate_dir = CANDIDATES_DIR / candidate_id
            if candidate_dir.exists():
                shutil.rmtree(candidate_dir, ignore_errors=True)
            return {
                "success": False,
                "error": f"Failed to write candidate: {str(e)}",
            }

        # 8. Update candidate index
        self._update_candidate_index(candidate_id, trace_id, failure_fingerprint)

        # 9. Emit event
        self._emit_candidate_event(
            candidate_id, trace_id, context["failure_code"], context["domain"]
        )

        return {
            "success": True,
            "candidate_id": candidate_id,
            "trace_id": trace_id,
            "failure_code": context["failure_code"],
            "domain": context["domain"],
            "checkpoint_sequence": context["checkpoint_sequence"],
            "fallback_selectors": context["fallback_selectors"],
            "message": (
                f"Candidate '{generated['skill_name']}' generated and quarantined."
            ),
        }

    def _load_trace(self, trace_id: str) -> Optional[dict]:
        """Load a trace JSON file by its run_id."""
        from app.config import settings as _settings

        trace_path = (
            Path(_settings.lobster2_artifacts_dir) / "traces" / f"{trace_id}.json"
        )
        if not trace_path.exists():
            return None
        try:
            return json.loads(trace_path.read_text())
        except (json.JSONDecodeError, IOError):
            return None

    @staticmethod
    def _extract_trace_context(trace: dict) -> Optional[dict]:
        """
        Extract structured context from a trace document.

        Returns None if the failure code is not a canonical FailureCode.
        """
        from app.services.browser_control.failure_taxonomy import FailureCode

        valid_codes = {fc.value for fc in FailureCode}

        failure = trace.get("failure")
        if not isinstance(failure, dict):
            return None

        raw_code = failure.get("code", "")
        if raw_code not in valid_codes:
            return None

        failure_message = failure.get("message", "")

        # Domain derivation: most frequent netloc from steps
        steps = trace.get("steps")
        if not isinstance(steps, list):
            steps = []

        domain_counts: Counter = Counter()
        for step in steps:
            url = step.get("url", "") if isinstance(step, dict) else ""
            if url:
                netloc = urlparse(url).netloc
                if netloc.startswith("www."):
                    netloc = netloc[4:]
                if netloc:
                    domain_counts[netloc] += 1
        domain = domain_counts.most_common(1)[0][0] if domain_counts else "unknown"

        # Checkpoint derivation (single value for fingerprint)
        checkpoint_obj = trace.get("checkpoint")
        if isinstance(checkpoint_obj, dict) and checkpoint_obj.get("checkpoint_id"):
            checkpoint = checkpoint_obj["checkpoint_id"]
        else:
            # Derive from last verification entry
            verifications = trace.get("verification")
            if isinstance(verifications, list) and verifications:
                last_v = verifications[-1]
                ln = (
                    last_v.get("loop_name", "unknown")
                    if isinstance(last_v, dict)
                    else "unknown"
                )
                ct = (
                    last_v.get("check_type", "unknown")
                    if isinstance(last_v, dict)
                    else "unknown"
                )
                checkpoint = f"{ln}:{ct}"
            else:
                checkpoint = "runtime:finalize"

        # Checkpoint sequence (ordered list)
        verifications = trace.get("verification")
        if not isinstance(verifications, list):
            verifications = []
        checkpoint_sequence = []
        for v in verifications:
            if not isinstance(v, dict):
                continue
            ln = v.get("loop_name", "unknown")
            ct = v.get("check_type", "unknown")
            checkpoint_sequence.append(f"{ln}:{ct}")

        # Fallback selectors
        fallback_selectors = []
        seen: set = set()
        for step in steps:
            if not isinstance(step, dict):
                continue
            params = step.get("params")
            if not isinstance(params, dict):
                continue

            selector = params.get("selector")
            if isinstance(selector, dict):
                # Recorded flow selector dict → key=value|key=value
                parts = []
                for k in sorted(selector.keys()):
                    val = selector[k]
                    if isinstance(val, str) and val:
                        parts.append(f"{k}={val}")
                if parts:
                    canonical = "|".join(parts)
                    if canonical not in seen:
                        seen.add(canonical)
                        fallback_selectors.append(canonical)
                continue

            element = params.get("element")
            if isinstance(element, str) and element:
                if element not in seen:
                    seen.add(element)
                    fallback_selectors.append(element)
                continue

            ref = params.get("ref")
            if isinstance(ref, str) and ref:
                if ref not in seen:
                    seen.add(ref)
                    fallback_selectors.append(ref)

        return {
            "failure_code": raw_code,
            "failure_message": failure_message,
            "domain": domain,
            "checkpoint": checkpoint,
            "checkpoint_sequence": checkpoint_sequence,
            "fallback_selectors": fallback_selectors,
            "task_hash": trace.get("task_hash", ""),
        }

    @staticmethod
    def _compute_candidate_id(
        trace_id: str, failure_code: str, domain: str, selector_signature: str
    ) -> str:
        """Compute a deterministic 16-char hex candidate ID."""
        raw = f"{trace_id}:{failure_code}:{domain}:{selector_signature}"
        return hashlib.sha256(raw.encode()).hexdigest()[:16]

    @staticmethod
    def _compute_selector_signature(fallback_selectors: list) -> str:
        """Compute a deterministic signature from fallback selectors."""
        if not fallback_selectors:
            return ""
        sorted_selectors = sorted(fallback_selectors)
        joined = "|".join(sorted_selectors)
        return hashlib.sha256(joined.encode()).hexdigest()[:16]

    async def _generate_candidate_code(self, trace_context: dict, model: str) -> dict:
        """Use LLM to generate candidate skill code from trace context."""
        from app.services.llm_service import get_llm_service

        prompt = CANDIDATE_SKILL_PROMPT.format(
            domain=trace_context["domain"],
            failure_code=trace_context["failure_code"],
            failure_message=trace_context["failure_message"],
            checkpoint_sequence=json.dumps(trace_context["checkpoint_sequence"]),
            fallback_selectors=json.dumps(trace_context["fallback_selectors"]),
            task_hash=trace_context.get("task_hash", ""),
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
            text = text.split("\n", 1)[1]
            text = text.rsplit("```", 1)[0]

        return json.loads(text)

    def _persist_candidate(
        self,
        candidate_id: str,
        generated: dict,
        trace_id: str,
        trace_context: dict,
        selector_signature: str,
        failure_fingerprint: dict,
    ) -> Path:
        """Write candidate files to .candidates/{candidate_id}/."""
        candidate_dir = CANDIDATES_DIR / candidate_id
        candidate_dir.mkdir(parents=True, exist_ok=True)

        # skill.py
        (candidate_dir / "skill.py").write_text(generated["skill_py"])

        # skill_meta.json — enriched with trace context
        meta = generated["skill_meta"].copy()
        meta["source_trace_id"] = trace_id
        meta["failure_code"] = trace_context["failure_code"]
        meta["domain"] = trace_context["domain"]
        meta["checkpoint_sequence"] = trace_context["checkpoint_sequence"]
        meta["fallback_selectors"] = trace_context["fallback_selectors"]
        (candidate_dir / "skill_meta.json").write_text(json.dumps(meta, indent=2))

        # test_skill.py
        (candidate_dir / "test_skill.py").write_text(generated["test_py"])

        # candidate_record.json
        record = {
            "candidate_id": candidate_id,
            "trace_id": trace_id,
            "status": "quarantined",
            "source_trace_id": trace_id,
            "failure_code": trace_context["failure_code"],
            "domain": trace_context["domain"],
            "checkpoint_sequence": trace_context["checkpoint_sequence"],
            "fallback_selectors": trace_context["fallback_selectors"],
            "failure_fingerprint": failure_fingerprint,
            "skill_name": generated["skill_name"],
            "generated_by": "lobster2_006",
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        (candidate_dir / "candidate_record.json").write_text(
            json.dumps(record, indent=2)
        )

        return candidate_dir

    def _update_candidate_index(
        self, candidate_id: str, trace_id: str, failure_fingerprint: dict
    ) -> None:
        """Upsert into .candidates/index.json."""
        CANDIDATES_DIR.mkdir(parents=True, exist_ok=True)

        with _candidate_index_lock():
            if CANDIDATE_INDEX_FILE.exists():
                try:
                    index = json.loads(CANDIDATE_INDEX_FILE.read_text())
                except (json.JSONDecodeError, IOError):
                    index = {"candidates": {}, "version": 1}
            else:
                index = {"candidates": {}, "version": 1}

            index["candidates"][candidate_id] = {
                "trace_id": trace_id,
                "status": "quarantined",
                "failure_fingerprint": failure_fingerprint,
                "created_at": datetime.now(timezone.utc).isoformat(),
            }

            CANDIDATE_INDEX_FILE.write_text(json.dumps(index, indent=2))

    @staticmethod
    def _emit_candidate_event(
        candidate_id: str, trace_id: str, failure_code: str, domain: str
    ) -> None:
        """Emit a skill.candidate.generated structured log event."""
        event = {
            "event": "skill.candidate.generated",
            "candidate_id": candidate_id,
            "trace_id": trace_id,
            "failure_code": failure_code,
            "domain": domain,
            "status": "quarantined",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        logger.info("[SKILL_CANDIDATE] %s", json.dumps(event))
