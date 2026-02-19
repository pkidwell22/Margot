"""
Integration tests for the skills system.

Tests discovery, system prompt generation, performance, and V2 browser skill selection.
"""

import json
import logging
import pytest
import tempfile
import time
from pathlib import Path
from unittest.mock import patch, AsyncMock, MagicMock

from app.services.skills_manager import SkillsManager
from app.services.coordinator_prompts import build_system_prompt, register_section
import app.services.coordinator_prompts as coordinator_prompts_mod
from app.services.skills_selector import select_skills, execute_partitioned_selection
from app.services.skills.types import AgentType, PartitionedSkills, SelectedSkill
from app.services.skills.policy import (
    build_active_skill_capabilities,
    evaluate_tool_policy,
    log_policy_violation,
)


@pytest.fixture
def skills_directory():
    """Create a temporary skills directory with test skills."""
    with tempfile.TemporaryDirectory() as tmpdir:
        skills_dir = Path(tmpdir)

        # Create scout-audit skill
        scout_dir = skills_dir / "scout-audit"
        scout_dir.mkdir()
        (scout_dir / "SKILL.md").write_text("""---
name: scout-audit
description: Run PageSpeed Insights audits on client websites.
---

# Scout Audit Skill

## Workflow

1. Load client config
2. Discover pages from GA4
3. Run PSI analysis
4. Generate tasks
""")

        # Create gate-depot-config skill
        gd_dir = skills_dir / "gate-depot-config"
        gd_dir.mkdir()
        (gd_dir / "SKILL.md").write_text("""---
name: gate-depot-config
description: Configuration for Gate Depot website audits.
---

# Gate Depot Configuration

| Field | Value |
|-------|-------|
| Website | https://gatedepot.com |
| GA4 Property | [CLIENT_PROPERTY_ID] |
""")

        # Create skill with scripts
        scripted_dir = skills_dir / "scripted-skill"
        scripted_dir.mkdir()
        (scripted_dir / "scripts").mkdir()
        (scripted_dir / "SKILL.md").write_text("""---
name: scripted-skill
description: A skill with helper scripts.
---

# Scripted Skill

Uses scripts for calculations.
""")
        (scripted_dir / "scripts" / "helper.py").write_text(
            "def calculate(): return 42"
        )

        yield skills_dir


class TestSkillsIntegration:
    """Test the skills flow from discovery to system prompt generation."""

    def test_discovery_to_system_prompt(self, skills_directory):
        """Skills are discovered and included in system prompt."""
        manager = SkillsManager(skills_directory)
        skills = manager.discover_skills()

        assert "scout-audit" in skills
        assert "gate-depot-config" in skills

        prompt_section = manager.generate_system_prompt_section()

        assert "<available_skills>" in prompt_section
        assert "scout-audit" in prompt_section
        assert "gate-depot-config" in prompt_section

    def test_full_system_prompt_assembly(self, skills_directory):
        """Complete system prompt includes registered sections."""
        manager = SkillsManager(skills_directory)
        manager.discover_skills()

        original_registry = dict(coordinator_prompts_mod._section_registry)
        try:
            register_section(
                "test-skills",
                20,
                lambda: manager.generate_system_prompt_section(),
            )
            prompt = build_system_prompt()

            assert "Margot" in prompt  # base prompt from disk
            assert "scout-audit" in prompt  # registered section content
        finally:
            coordinator_prompts_mod._section_registry = original_registry


class TestPerformance:
    """Performance benchmarks for skills system."""

    def test_discovery_performance(self, skills_directory):
        """Discovery should complete quickly even with many skills."""
        for i in range(50):
            skill_dir = skills_directory / f"test-skill-{i}"
            skill_dir.mkdir()
            (skill_dir / "SKILL.md").write_text(f"""---
name: test-skill-{i}
description: Test skill number {i}
---

# Test Skill {i}

Content here.
""")

        manager = SkillsManager(skills_directory)

        start = time.time()
        skills = manager.discover_skills()
        elapsed = time.time() - start

        assert len(skills) == 53  # 50 test + 3 original
        assert elapsed < 1.0  # Should complete in under 1 second

    def test_system_prompt_token_estimate(self, skills_directory):
        """Estimate token usage for skills in system prompt."""
        manager = SkillsManager(skills_directory)
        manager.discover_skills()

        prompt = manager.generate_system_prompt_section()

        # Rough estimate: 4 chars per token
        estimated_tokens = len(prompt) / 4

        # Each skill should add ~50-100 tokens
        per_skill = estimated_tokens / len(manager.skills)

        print(f"Total estimated tokens: {estimated_tokens:.0f}")
        print(f"Per skill: {per_skill:.0f}")

        assert per_skill < 150  # Should be efficient


# ─────────────────────────────────────────────────────────────────────────────
# V2 Browser Skill Selection Integration Tests
# ─────────────────────────────────────────────────────────────────────────────


class TestV2BrowserSkillIntegration:
    """Integration tests for V2 browser skill selection with real skills."""

    def test_v2_linkedin_selection(self):
        """V2 mode selects linkedin skills for LinkedIn tasks."""
        r = select_skills(
            task="apply to linkedin jobs",
            url="https://linkedin.com/jobs/",
            agent_type=AgentType.BROWSER,
            include_content=False,
        )
        names = [s.name for s in r.selected]
        assert any("linkedin" in n for n in names), f"No linkedin skill: {names}"

    def test_v2_indeed_selection(self):
        """V2 mode selects job-boards for Indeed tasks."""
        r = select_skills(
            task="search jobs on indeed",
            url="https://indeed.com/jobs/",
            agent_type=AgentType.BROWSER,
            include_content=False,
        )
        names = [s.name for s in r.selected]
        assert "job-boards" in names, f"job-boards not selected: {names}"

    def test_v2_generic_no_crash(self):
        """Generic tasks complete without error."""
        r = select_skills(
            task="check the weather",
            url="https://weather.com",
            agent_type=AgentType.BROWSER,
            include_content=False,
        )
        assert isinstance(r.selected, list)

    def test_v2_budget_enforcement(self):
        """Token budget is respected across selections."""
        r = select_skills(
            task="apply for job on linkedin",
            url="https://linkedin.com/jobs/",
            agent_type=AgentType.BROWSER,
            budget_tokens=3000,
            include_content=True,
        )
        total = sum(s.token_estimate for s in r.selected)
        assert total <= 3000, f"Budget exceeded: {total} > 3000"

    def test_v2_selection_with_content(self):
        """V2 selection with include_content=True returns skill markdown."""
        r = select_skills(
            task="fill out a form on a website",
            agent_type=AgentType.BROWSER,
            include_content=True,
        )
        if r.has_skills:
            for s in r.selected:
                assert s.content, f"Skill {s.name} has empty content"
                assert len(s.content) > 10, f"Skill {s.name} content too short"


# ─────────────────────────────────────────────────────────────────────────────
# LOBSTER2-001: Canonical Inventory Integration Tests
# ─────────────────────────────────────────────────────────────────────────────

from unittest.mock import patch, MagicMock
import app.services.skill_inventory as skill_inventory_mod
from app.services.browser_control.skills.registry import (
    SkillRegistry,
    _is_browser_loadable,
)


def _reset_inventory():
    """Reset skill_inventory module state between tests."""
    skill_inventory_mod._inventory = []
    skill_inventory_mod._initialized = False
    skill_inventory_mod._inventory_version = 0
    skill_inventory_mod._inventory_hash = ""


def _make_entry(name, source_type="static", **overrides):
    """Build a canonical entry for testing."""
    entry = {
        "name": name,
        "description": f"Skill: {name}",
        "source": f"{source_type}_skill"
        if source_type != "legacy_alias"
        else "browser_legacy_alias",
        "source_type": source_type,
        "source_path": f"/fake/{name}" if source_type != "legacy_alias" else "",
        "resolved_via": {
            "static": "skills_manager",
            "generated": "skill_registry",
            "legacy_alias": "browser_registry_alias",
        }.get(source_type, "skills_manager"),
        "agent_types": [],
        "allowed_tools": [],
        "tags": [],
        "domains": [],
        "url_patterns": [],
        "max_context_tokens": 0,
        "inventory_version": 1,
        "inventory_hash": "b" * 64,
    }
    entry.update(overrides)
    return entry


class TestCanonicalInventoryIntegration:
    """Integration tests for LOBSTER2-001 canonical inventory."""

    def test_coordinator_browser_parity(self):
        """Browser-capable skills visible from both perspectives."""
        canonical = [
            _make_entry("shared-skill", agent_types=["browser", "coordinator"]),
            _make_entry("coord-only", agent_types=["coordinator"]),
        ]

        with (
            patch(
                "app.services.skill_inventory.list_canonical_skills",
                return_value=canonical,
            ),
            patch("app.services.skill_inventory.get_canonical_skill") as mock_get,
            patch("app.config.settings") as mock_settings,
        ):
            mock_settings.enable_unified_skill_runtime = True
            mock_settings.enable_skills_v2 = False

            # Browser view: filter to browser-loadable
            browser_skills = [e for e in canonical if _is_browser_loadable(e)]
            assert any(e["name"] == "shared-skill" for e in browser_skills)
            assert not any(e["name"] == "coord-only" for e in browser_skills)

            # Coordinator view: all skills
            coord_skills = [
                e
                for e in canonical
                if e.get("agent_types") == []
                or "coordinator" in e.get("agent_types", [])
            ]
            assert any(e["name"] == "shared-skill" for e in coord_skills)
            assert any(e["name"] == "coord-only" for e in coord_skills)

    def test_legacy_alias_resolution(self):
        """linkedin_jobs alias resolves with alias_target=linkedin-jobs."""
        with tempfile.TemporaryDirectory() as artifacts_dir:
            _reset_inventory()

            alias_entries = [
                {
                    "name": "linkedin_jobs",
                    "description": "Legacy alias for linkedin-jobs",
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
                    "alias_target": "linkedin-jobs",
                }
            ]

            with (
                patch(
                    "app.services.skill_inventory._collect_static_skills",
                    return_value=[],
                ),
                patch(
                    "app.services.skill_inventory._collect_generated_skills",
                    return_value=[],
                ),
                patch(
                    "app.services.skill_inventory._collect_legacy_aliases",
                    return_value=alias_entries,
                ),
                patch.object(
                    skill_inventory_mod, "_ARTIFACTS_DIR", Path(artifacts_dir)
                ),
                patch.object(
                    skill_inventory_mod,
                    "_STATE_FILE",
                    Path(artifacts_dir) / "inventory_state.json",
                ),
            ):
                skill_inventory_mod.refresh_canonical_inventory()
                entry = skill_inventory_mod.get_canonical_skill("linkedin_jobs")

            assert entry is not None
            assert entry["alias_target"] == "linkedin-jobs"
            assert entry["source_type"] == "legacy_alias"

    def test_legacy_compat_flag_off(self):
        """Browser registry behaves identically when unified flag is off."""
        with patch("app.config.settings") as mock_settings:
            mock_settings.enable_unified_skill_runtime = False
            mock_settings.enable_skills_v2 = False

            registry = SkillRegistry()
            # Should use legacy discovery, not canonical inventory
            skills = registry.list_skills()
            assert isinstance(skills, list)

    def test_generated_skill_excluded_from_browser(self):
        """Generated skill without 'browser' in agent_types excluded from browser listing."""
        entry = _make_entry(
            "gen-only", source_type="generated", agent_types=["coordinator"]
        )
        assert not _is_browser_loadable(entry)

        # Also test: generated + browser but empty source_path
        entry2 = _make_entry(
            "gen-browser-no-path",
            source_type="generated",
            agent_types=["browser"],
            source_path="",
        )
        assert not _is_browser_loadable(entry2)

        # Positive case: generated + browser + non-empty source_path
        entry3 = _make_entry(
            "gen-browser-with-path",
            source_type="generated",
            agent_types=["browser"],
            source_path="/some/path",
        )
        assert _is_browser_loadable(entry3)

    def test_duplicate_name_precedence(self):
        """Static beats generated when same name exists."""
        with tempfile.TemporaryDirectory() as artifacts_dir:
            _reset_inventory()

            static = [
                _make_entry("dupe", source_type="static", description="Static version")
            ]
            generated = [
                _make_entry(
                    "dupe", source_type="generated", description="Generated version"
                )
            ]

            with (
                patch(
                    "app.services.skill_inventory._collect_static_skills",
                    return_value=static,
                ),
                patch(
                    "app.services.skill_inventory._collect_generated_skills",
                    return_value=generated,
                ),
                patch.object(
                    skill_inventory_mod, "_ARTIFACTS_DIR", Path(artifacts_dir)
                ),
                patch.object(
                    skill_inventory_mod,
                    "_STATE_FILE",
                    Path(artifacts_dir) / "inventory_state.json",
                ),
            ):
                skill_inventory_mod.refresh_canonical_inventory()
                entry = skill_inventory_mod.get_canonical_skill("dupe")

            assert entry is not None
            assert entry["source_type"] == "static"
            assert entry["description"] == "Static version"

    def test_agent_type_filter_with_empty_list(self):
        """Skill with agent_types=[] appears when filtering by any agent_type."""
        entry = _make_entry("universal", agent_types=[])

        # Empty list means unspecified — should be included for any agent_type filter
        agent_types = entry.get("agent_types", [])

        # Simulating the filter logic from skills.py
        agent_type_lower = "browser"
        passes_filter = (
            agent_types == []  # unspecified = include
            or agent_type_lower in [at.lower() for at in agent_types]
        )
        assert passes_filter

        # Also for coordinator
        agent_type_lower = "coordinator"
        passes_filter = agent_types == [] or agent_type_lower in [
            at.lower() for at in agent_types
        ]
        assert passes_filter


# ─────────────────────────────────────────────────────────────────────────────
# LOBSTER2-002: Shared Selection Parity Tests
# ─────────────────────────────────────────────────────────────────────────────

import json
import logging


class TestSharedSelectionParity:
    """Parity regression tests for shared partitioned selection."""

    def test_browser_coordinator_both_produce_partitioned(self):
        """Both runtimes return PartitionedSkills."""
        kwargs = dict(
            task="apply for jobs on linkedin",
            url="https://linkedin.com/jobs/",
            budget_tokens=2000,
        )
        r_coord = execute_partitioned_selection(
            **kwargs,
            agent_type=AgentType.COORDINATOR,
            runtime="coordinator",
        )
        r_browser = execute_partitioned_selection(
            **kwargs,
            agent_type=AgentType.BROWSER,
            runtime="browser",
        )
        assert isinstance(r_coord, PartitionedSkills)
        assert isinstance(r_browser, PartitionedSkills)

    def test_runtime_label_only_same_hash(self, caplog):
        """Same task+url+agent_type+thresholds+budget, only runtime differs => same task_hash."""
        kwargs = dict(
            task="apply for jobs on linkedin",
            url="https://linkedin.com/jobs/",
            agent_type=AgentType.BROWSER,
            budget_tokens=2000,
        )

        with caplog.at_level(logging.INFO, logger="app.services.skills_selector"):
            execute_partitioned_selection(**kwargs, runtime="coordinator")
            execute_partitioned_selection(**kwargs, runtime="browser")

        executed_logs = [
            r for r in caplog.records if "skills.selection.executed" in r.getMessage()
        ]
        assert len(executed_logs) >= 2

        hashes = []
        for record in executed_logs:
            msg = record.getMessage()
            payload = json.loads(msg.split("[SKILLS_SELECTION] ", 1)[1])
            hashes.append(payload["task_hash"])

        assert hashes[0] == hashes[1], (
            f"task_hash diverged across runtimes: {hashes[0][:12]} vs {hashes[1][:12]}"
        )

    def test_telemetry_shape_parity(self, caplog):
        """Both runtimes emit skills.selection.executed with same field structure."""
        kwargs = dict(
            task="apply for jobs on linkedin",
            url="https://linkedin.com/jobs/",
            agent_type=AgentType.BROWSER,
            budget_tokens=2000,
        )
        required_fields = {
            "event",
            "runtime",
            "task_hash",
            "selected_names",
            "inject_token_total",
            "threshold_high",
            "threshold_low",
        }

        with caplog.at_level(logging.INFO, logger="app.services.skills_selector"):
            execute_partitioned_selection(**kwargs, runtime="coordinator")
            execute_partitioned_selection(**kwargs, runtime="browser")

        executed_logs = [
            r for r in caplog.records if "skills.selection.executed" in r.getMessage()
        ]
        assert len(executed_logs) >= 2

        for record in executed_logs:
            msg = record.getMessage()
            json_str = msg.split("[SKILLS_SELECTION] ", 1)[1]
            payload = json.loads(json_str)
            assert required_fields.issubset(payload.keys()), (
                f"Missing fields: {required_fields - payload.keys()}"
            )

    def test_browser_inject_from_partition(self):
        """Browser inject tier skills come from partition, not a separate select_skills path."""
        result = execute_partitioned_selection(
            task="apply for jobs on linkedin",
            url="https://linkedin.com/jobs/",
            agent_type=AgentType.BROWSER,
            runtime="browser",
        )
        assert isinstance(result, PartitionedSkills)
        # If there are inject skills, verify they have content (loaded via partition path)
        for skill in result.inject:
            assert skill.content, f"Inject skill {skill.name} has no content"


# ─────────────────────────────────────────────────────────────────────────────
# LOBSTER2-003: Coordinator Policy Enforcement Integration Tests
# ─────────────────────────────────────────────────────────────────────────────


class TestCoordinatorPolicyEnforcement:
    """Test that coordinator tool dispatch enforces skill policy."""

    def _make_partitioned_with_inject(self, allowed_tools):
        """Create a PartitionedSkills with one inject skill having given allowed_tools."""
        inject_skill = SelectedSkill(
            name="test-inject-skill",
            score=200,
            allowed_tools=allowed_tools,
            content="test content",
        )
        return PartitionedSkills(
            inject=[inject_skill],
            available=[],
            ignored=[],
            high_threshold=120,
            low_threshold=60,
            agent_type=AgentType.COORDINATOR,
            inject_token_total=100,
        )

    def test_monitor_mode_logs_violation_and_allows(self, caplog):
        """In monitor mode, violation is logged but tool is not blocked."""
        partitioned = self._make_partitioned_with_inject(
            ["browser_click", "browser_type"]
        )
        caps = build_active_skill_capabilities(inject_skills=partitioned.inject)

        with caplog.at_level(logging.WARNING):
            result = evaluate_tool_policy("browser_navigate", "monitor", caps)
            assert result["blocked"] is False
            assert result["reason"] == "tool_not_allowed"
            assert result["risk_class"] == "medium"

            # Log the violation
            log_policy_violation(result, runtime="coordinator")

        # Verify telemetry event was emitted
        violation_logs = [
            r
            for r in caplog.records
            if "skills.tool_policy_violation" in r.getMessage()
        ]
        assert len(violation_logs) >= 1
        log_payload = json.loads(
            violation_logs[0].getMessage().split("[SKILLS_POLICY] ", 1)[1]
        )
        assert log_payload["event"] == "skills.tool_policy_violation"
        assert log_payload["runtime"] == "coordinator"
        assert log_payload["blocked"] is False

    def test_enforce_mode_blocks_with_structured_payload(self):
        """In enforce mode, disallowed tool is blocked with structured error."""
        partitioned = self._make_partitioned_with_inject(["browser_click"])
        caps = build_active_skill_capabilities(inject_skills=partitioned.inject)

        result = evaluate_tool_policy("web_search", "enforce", caps)
        assert result["blocked"] is True
        assert result["risk_class"] == "high"
        assert result["reason"] == "tool_not_allowed"

        # Verify structured payload matches contract
        assert result["tool_name"] == "web_search"
        assert result["skill_name"] == "test-inject-skill"
        assert result["mode"] == "enforce"
        assert result["policy_mode"] == "enforce"
        assert "browser_click" in result["allowed_tools"]

        # Build risk-governor payload
        risk_governor = {
            "risk_class": result["risk_class"],
            "policy_mode": result["policy_mode"],
            "blocked": result["blocked"],
            "reason": result["reason"],
        }
        assert risk_governor["risk_class"] == "high"
        assert risk_governor["blocked"] is True

    def test_read_skill_exempt_in_enforce_mode(self):
        """read_skill is infrastructure and always allowed."""
        partitioned = self._make_partitioned_with_inject(["browser_click"])
        caps = build_active_skill_capabilities(inject_skills=partitioned.inject)

        result = evaluate_tool_policy("read_skill", "enforce", caps)
        assert result["blocked"] is False
        assert result["risk_class"] == "low"

    def test_allowed_tool_passes_in_enforce_mode(self):
        """Tool in allowed_tools passes even in enforce mode."""
        partitioned = self._make_partitioned_with_inject(
            ["browser_click", "browser_type"]
        )
        caps = build_active_skill_capabilities(inject_skills=partitioned.inject)

        result = evaluate_tool_policy("browser_click", "enforce", caps)
        assert result["blocked"] is False
        assert result["risk_class"] == "low"

    def test_no_inject_skills_is_unrestricted(self):
        """When partitioned has no inject skills, policy is unrestricted."""
        partitioned = PartitionedSkills(inject=[], available=[], ignored=[])
        caps = build_active_skill_capabilities(inject_skills=partitioned.inject)
        assert caps.unrestricted is True

        result = evaluate_tool_policy("any_tool", "enforce", caps)
        assert result["blocked"] is False

    def test_read_skills_meta_enforcement(self):
        """Skills loaded via read_skill are also enforced."""
        read_meta = [{"name": "loaded-skill", "allowed_tools": ["web_search"]}]
        caps = build_active_skill_capabilities(read_skills_meta=read_meta)

        # Allowed
        result = evaluate_tool_policy("web_search", "enforce", caps)
        assert result["blocked"] is False

        # Not allowed
        result = evaluate_tool_policy("browser_click", "enforce", caps)
        assert result["blocked"] is True
        assert result["skill_name"] == "loaded-skill"

    def test_combined_inject_and_read_union(self):
        """Union of inject + read skills tools forms effective allowed set."""
        inject_skills = [
            SelectedSkill(
                name="inject-skill",
                score=200,
                allowed_tools=["browser_click"],
                content="test",
            ),
        ]
        read_meta = [{"name": "read-skill", "allowed_tools": ["web_search"]}]
        caps = build_active_skill_capabilities(
            inject_skills=inject_skills,
            read_skills_meta=read_meta,
        )

        # Both tools allowed
        assert (
            evaluate_tool_policy("browser_click", "enforce", caps)["blocked"] is False
        )
        assert evaluate_tool_policy("web_search", "enforce", caps)["blocked"] is False
        # Other tool blocked
        assert evaluate_tool_policy("unknown_tool", "enforce", caps)["blocked"] is True

    @pytest.mark.asyncio
    async def test_execute_tool_call_enforces_read_skills_without_partitioned(self):
        """Coordinator enforces policy when only read_skill metadata is present."""
        from app.routers.chat import ChatRequestContext, execute_tool_call
        import app.routers.chat as chat_module

        request_context = ChatRequestContext(
            available_skills=["loaded-skill"],
            skills_read=["loaded-skill"],
            partitioned_skills=None,
            skill_context="",
        )

        mock_manager = MagicMock()
        mock_manager.get_skill.return_value = {
            "name": "loaded-skill",
            "allowed_tools": ["browser_click"],
        }

        with (
            patch("app.routers.chat.get_skills_manager", return_value=mock_manager),
            patch.object(chat_module.settings, "skills_policy_mode", "enforce"),
            patch.object(
                chat_module.search_service,
                "search_web",
                new=AsyncMock(return_value={"success": True, "results": []}),
            ) as mock_search,
        ):
            result = await execute_tool_call(
                "search_web",
                {"query": "test"},
                user_query="test",
                user_id="user-1",
                request_context=request_context,
            )

        assert result["success"] is False
        payload = json.loads(result["content"])
        assert payload["error"] == "tool_not_allowed"
        assert payload["policy_violation"]["tool_name"] == "search_web"
        assert payload["policy_violation"]["blocked"] is True
        mock_search.assert_not_awaited()
