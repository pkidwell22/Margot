"""JSON extraction scorer for C007-C009 (AGNOSTIC-401)."""

from __future__ import annotations

import json
from typing import Any

from ..types import CertResult, CertTestCase, SimulationResult

_VALID_CATEGORIES = {"preference", "fact", "context", "entity"}


def _extract_json(content: str) -> dict | None:
    """Extract the first JSON object from content."""
    start = content.find("{")
    end = content.rfind("}") + 1
    if start >= 0 and end > start:
        try:
            return json.loads(content[start:end])
        except json.JSONDecodeError:
            return None
    return None


def score_semantic(test_case: CertTestCase, sim: SimulationResult) -> CertResult:
    """Score C007: Semantic memory extraction JSON validity."""
    details: dict[str, Any] = {}
    content = sim.final_content

    parsed = _extract_json(content)
    if parsed is None:
        return CertResult(
            test_id=test_case.id,
            test_name=test_case.name,
            passed=False,
            score=0.0,
            details={"error": "No valid JSON found in response"},
        )

    details["parsed_json"] = True

    # Check top-level key
    memories = parsed.get("semantic_memories")
    if memories is None:
        return CertResult(
            test_id=test_case.id,
            test_name=test_case.name,
            passed=False,
            score=0.3,
            details={"error": "Missing 'semantic_memories' key", "keys": list(parsed.keys())},
        )

    if not isinstance(memories, list):
        return CertResult(
            test_id=test_case.id,
            test_name=test_case.name,
            passed=False,
            score=0.3,
            details={"error": "'semantic_memories' is not a list"},
        )

    details["memory_count"] = len(memories)

    # Validate each memory entry
    valid_entries = 0
    issues = []
    for i, mem in enumerate(memories):
        entry_issues = []
        if not isinstance(mem, dict):
            entry_issues.append(f"entry {i}: not a dict")
            continue

        if "content" not in mem or not isinstance(mem["content"], str):
            entry_issues.append(f"entry {i}: missing/invalid 'content'")
        if "category" not in mem:
            entry_issues.append(f"entry {i}: missing 'category'")
        elif mem["category"] not in _VALID_CATEGORIES:
            entry_issues.append(f"entry {i}: invalid category '{mem['category']}'")
        if "confidence" not in mem:
            entry_issues.append(f"entry {i}: missing 'confidence'")
        elif not isinstance(mem["confidence"], (int, float)):
            entry_issues.append(f"entry {i}: confidence not numeric")
        elif not (0.0 <= mem["confidence"] <= 1.0):
            entry_issues.append(f"entry {i}: confidence {mem['confidence']} out of range")

        if entry_issues:
            issues.extend(entry_issues)
        else:
            valid_entries += 1

    details["valid_entries"] = valid_entries
    if issues:
        details["issues"] = issues

    score_val = valid_entries / max(len(memories), 1) if memories else 0.0
    passed = len(memories) > 0 and valid_entries == len(memories)

    return CertResult(
        test_id=test_case.id,
        test_name=test_case.name,
        passed=passed,
        score=score_val,
        details=details,
    )


def score_episodic(test_case: CertTestCase, sim: SimulationResult) -> CertResult:
    """Score C008: Episodic summary extraction stability."""
    details: dict[str, Any] = {}
    content = sim.final_content

    parsed = _extract_json(content)
    if parsed is None:
        return CertResult(
            test_id=test_case.id,
            test_name=test_case.name,
            passed=False,
            score=0.0,
            details={"error": "No valid JSON found in response"},
        )

    details["parsed_json"] = True
    issues = []

    # Check required fields
    summary = parsed.get("summary")
    if not summary or not isinstance(summary, str):
        issues.append("missing or invalid 'summary'")

    key_topics = parsed.get("key_topics")
    if not isinstance(key_topics, list):
        issues.append("missing or invalid 'key_topics'")
    elif not all(isinstance(t, str) for t in key_topics):
        issues.append("'key_topics' contains non-string elements")

    importance = parsed.get("importance")
    if importance is None:
        issues.append("missing 'importance'")
    elif not isinstance(importance, (int, float)):
        issues.append(f"'importance' is not numeric: {type(importance)}")
    elif not (0.1 <= importance <= 1.0):
        issues.append(f"'importance' {importance} out of range [0.1, 1.0]")

    if issues:
        details["issues"] = issues

    passed = len(issues) == 0
    score_val = 1.0 - (len(issues) / 3.0) if issues else 1.0

    return CertResult(
        test_id=test_case.id,
        test_name=test_case.name,
        passed=passed,
        score=max(0.0, score_val),
        details=details,
    )


def score_procedural(test_case: CertTestCase, sim: SimulationResult) -> CertResult:
    """Score C009: Procedural workflow pattern detection."""
    details: dict[str, Any] = {}
    content = sim.final_content

    parsed = _extract_json(content)
    if parsed is None:
        return CertResult(
            test_id=test_case.id,
            test_name=test_case.name,
            passed=False,
            score=0.0,
            details={"error": "No valid JSON found in response"},
        )

    details["parsed_json"] = True

    # Either a workflow object or {"workflow": null}
    if parsed.get("workflow") is None and "workflow" in parsed:
        # Valid null response
        details["workflow_found"] = False
        return CertResult(
            test_id=test_case.id,
            test_name=test_case.name,
            passed=True,
            score=1.0,
            details=details,
        )

    # Validate workflow structure
    issues = []
    if "name" not in parsed:
        issues.append("missing 'name'")
    if "workflow_template" not in parsed:
        issues.append("missing 'workflow_template'")
    else:
        template = parsed["workflow_template"]
        if not isinstance(template, dict):
            issues.append("'workflow_template' is not a dict")
        elif "steps" not in template:
            issues.append("'workflow_template' missing 'steps'")
        elif not isinstance(template["steps"], list):
            issues.append("'steps' is not a list")
        elif len(template["steps"]) < 2:
            issues.append(f"only {len(template['steps'])} steps (need >=2)")

    if "tags" not in parsed:
        issues.append("missing 'tags'")

    if issues:
        details["issues"] = issues

    passed = len(issues) == 0
    score_val = 1.0 - (len(issues) / 4.0) if issues else 1.0

    return CertResult(
        test_id=test_case.id,
        test_name=test_case.name,
        passed=passed,
        score=max(0.0, score_val),
        details=details,
    )


def score(test_case: CertTestCase, sim: SimulationResult) -> CertResult:
    """Route to the appropriate extraction scorer based on custom_scorer."""
    scorer_name = test_case.validation.custom_scorer

    if scorer_name == "semantic_extraction":
        return score_semantic(test_case, sim)
    elif scorer_name == "episodic_extraction":
        return score_episodic(test_case, sim)
    elif scorer_name == "procedural_extraction":
        return score_procedural(test_case, sim)

    return CertResult(
        test_id=test_case.id,
        test_name=test_case.name,
        passed=False,
        score=0.0,
        error=f"Unknown extraction scorer: {scorer_name}",
    )
