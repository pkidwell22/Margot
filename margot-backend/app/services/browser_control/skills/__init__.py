"""
Browser Skills Framework

BROWSER-006: Agent-Driven Skill Discovery

Skills are markdown files with site-specific knowledge for browser automation.
The agent decides when to load skills - no programmatic keyword matching.
"""

from .registry import SkillRegistry, get_skill_registry

__all__ = ["SkillRegistry", "get_skill_registry"]
