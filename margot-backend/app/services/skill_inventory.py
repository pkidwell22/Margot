"""
Unified Skill Inventory — canonical adapter merging all skill sources.

LOBSTER2-001: Provides a single source of truth for skill discovery by
merging static skills (SkillsManager), generated skills (skill_registry),
and browser legacy aliases behind the `enable_unified_skill_runtime` flag.

Deterministic versioning and SHA-256 hashing support downstream autonomy
features and drift detection.
"""

import copy
import hashlib
import json
import logging
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from app.config import settings

logger = logging.getLogger(__name__)

# ── State ────────────────────────────────────────────────────────────────────

_inventory: List[dict] = []
_inventory_version: int = 0
_inventory_hash: str = ""
_initialized: bool = False
_lock = threading.RLock()

# Volatile fields excluded from hash computation
VOLATILE_FIELDS = {"inventory_version", "inventory_hash"}

# Artifact persistence paths — anchored to backend root, not CWD
_BACKEND_ROOT = Path(__file__).parent.parent.parent
_ARTIFACTS_DIR = (_BACKEND_ROOT / settings.lobster2_artifacts_dir).resolve()
_STATE_FILE = _ARTIFACTS_DIR / "inventory_state.json"

# Legacy browser alias mapping: old_name → canonical static skill name
_LEGACY_ALIASES: Dict[str, str] = {
    "linkedin_jobs": "linkedin-jobs",
    "linkedin_apply": "linkedin-apply",
    "google_sheets": "google-drive-sheets",
}


# ── Persistence ──────────────────────────────────────────────────────────────

def _load_persisted_state() -> dict:
    """Load version/hash from artifact file. Returns defaults if missing/corrupt."""
    try:
        if _STATE_FILE.exists():
            data = json.loads(_STATE_FILE.read_text())
            return {
                "inventory_version": data.get("inventory_version", 0),
                "inventory_hash": data.get("inventory_hash", ""),
            }
    except (json.JSONDecodeError, IOError, KeyError) as e:
        logger.warning("[SKILL_INV] Failed to load persisted state: %s", e)
    return {"inventory_version": 0, "inventory_hash": ""}


def _save_persisted_state(version: int, hash_val: str) -> None:
    """Write version/hash to artifact file. Creates directory on first write."""
    try:
        _ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
        _STATE_FILE.write_text(json.dumps({
            "inventory_version": version,
            "inventory_hash": hash_val,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }, indent=2))
    except IOError as e:
        logger.warning("[SKILL_INV] Failed to persist state: %s", e)


# ── Source Collectors ────────────────────────────────────────────────────────

def _collect_static_skills() -> List[dict]:
    """Collect canonical entries from the global SkillsManager."""
    from app.services.skills_manager import get_skills_manager

    manager = get_skills_manager()
    entries = []

    for name, meta in manager.skills.items():
        entries.append({
            "name": name,
            "description": meta.description,
            "source": "static_skill",
            "source_type": "static",
            "source_path": str(meta.path) if meta.path else "",
            "resolved_via": "skills_manager",
            "agent_types": meta.agent_types if meta.agent_types is not None else [],
            "allowed_tools": meta.allowed_tools if meta.allowed_tools is not None else [],
            "tags": meta.tags if meta.tags is not None else [],
            "domains": meta.domains if meta.domains is not None else [],
            "url_patterns": meta.url_patterns if meta.url_patterns is not None else [],
            "max_context_tokens": meta.max_context_tokens if meta.max_context_tokens is not None else 0,
        })

    return entries


def _collect_generated_skills() -> List[dict]:
    """Collect canonical entries from the generated skill registry."""
    from app.services.skill_registry import list_generated_canonical_skills
    return list_generated_canonical_skills()


def _collect_legacy_aliases() -> List[dict]:
    """Build canonical alias entries for browser legacy skill names."""
    entries = []

    for alias_name, target_name in _LEGACY_ALIASES.items():
        entries.append({
            "name": alias_name,
            "description": f"Legacy alias for {target_name}",
            "source": "browser_legacy_alias",
            "source_type": "legacy_alias",
            "source_path": "",
            "resolved_via": "browser_registry_alias",
            "agent_types": ["browser"],
            "allowed_tools": [],
            "tags": [],
            "domains": [],
            "url_patterns": [],
            "max_context_tokens": 0,
            "alias_target": target_name,
        })

    return entries


# ── Hash Computation ─────────────────────────────────────────────────────────

def _compute_hash(entries: List[dict]) -> str:
    """Compute deterministic SHA-256 hash over sorted canonical entries."""
    sorted_entries = sorted(entries, key=lambda e: (e.get("source_type", ""), e.get("name", "")))
    lines = []
    for entry in sorted_entries:
        stable = {k: v for k, v in entry.items() if k not in VOLATILE_FIELDS}
        lines.append(json.dumps(stable, sort_keys=True, default=str))
    payload = "\n".join(lines)
    return hashlib.sha256(payload.encode()).hexdigest()


# ── Core API ─────────────────────────────────────────────────────────────────

def _ensure_initialized() -> None:
    """Lazy-init: load persisted state and perform first refresh if needed."""
    global _initialized, _inventory_version, _inventory_hash
    if _initialized:
        return

    with _lock:
        if _initialized:
            return

        persisted = _load_persisted_state()
        _inventory_version = persisted["inventory_version"]
        _inventory_hash = persisted["inventory_hash"]

        refresh_canonical_inventory()


def refresh_canonical_inventory() -> dict:
    """
    Rebuild the canonical inventory from all sources.

    Thread-safe via _lock. Increments version, recomputes hash, persists state.

    Returns:
        Summary dict with version, hash, and counts.
    """
    global _inventory, _inventory_version, _inventory_hash, _initialized

    with _lock:
        seen_names: Dict[str, str] = {}  # name → source_type that claimed it
        merged: List[dict] = []

        # Collect in precedence order: static > generated > legacy_alias
        sources = [
            ("static", _collect_static_skills),
            ("generated", _collect_generated_skills),
            ("legacy_alias", _collect_legacy_aliases),
        ]

        counts = {"static": 0, "generated": 0, "legacy_alias": 0}

        for source_label, collector in sources:
            try:
                entries = collector()
            except Exception as e:
                logger.warning("[SKILL_INV] Collector %s failed: %s", source_label, e)
                entries = []

            for entry in entries:
                name = entry["name"]
                if name in seen_names:
                    logger.warning(
                        "[SKILL_INV] Duplicate skill name=%s kept_source_type=%s dropped_source_type=%s",
                        name,
                        seen_names[name],
                        entry.get("source_type", source_label),
                    )
                    continue
                seen_names[name] = entry.get("source_type", source_label)
                counts[source_label] = counts.get(source_label, 0) + 1
                merged.append(entry)

        # Compute hash and increment version
        new_hash = _compute_hash(merged)
        _inventory_version += 1
        _inventory_hash = new_hash

        # Stamp every entry with version/hash
        for entry in merged:
            entry["inventory_version"] = _inventory_version
            entry["inventory_hash"] = _inventory_hash

        _inventory = merged
        _initialized = True

        # Persist state
        _save_persisted_state(_inventory_version, _inventory_hash)

        logger.info(
            "event=skills.inventory.refreshed version=%d hash=%s total=%d static=%d generated=%d legacy_alias=%d",
            _inventory_version,
            _inventory_hash[:12],
            len(merged),
            counts["static"],
            counts["generated"],
            counts["legacy_alias"],
        )

        return {
            "inventory_version": _inventory_version,
            "inventory_hash": _inventory_hash,
            "total": len(merged),
            "static": counts["static"],
            "generated": counts["generated"],
            "legacy_alias": counts["legacy_alias"],
        }


def list_canonical_skills(include_legacy_aliases: bool = True) -> List[dict]:
    """
    Return deep copies of all canonical inventory entries.

    Args:
        include_legacy_aliases: If False, exclude browser_legacy_alias entries.

    Returns:
        List of canonical entry dicts (deep copies, safe to mutate).
    """
    _ensure_initialized()

    with _lock:
        if include_legacy_aliases:
            return copy.deepcopy(_inventory)

        return copy.deepcopy([
            e for e in _inventory if e.get("source_type") != "legacy_alias"
        ])


def get_canonical_skill(name: str) -> Optional[dict]:
    """
    Return a deep copy of a single canonical entry by name, or None.

    Args:
        name: Skill name to look up.

    Returns:
        Canonical entry dict (deep copy) or None if not found.
    """
    _ensure_initialized()

    with _lock:
        for entry in _inventory:
            if entry["name"] == name:
                return copy.deepcopy(entry)
    return None
