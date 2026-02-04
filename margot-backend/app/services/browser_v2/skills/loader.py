"""
Browser skills loader for Browser Agent v2.

Reuses Skills V2 frontmatter in margot-backend/skills.
Browser-specific fields must live under a `browser:` namespace.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

from app.services.skills_manager import get_skills_manager
from app.services.skills import AgentType
from app.services.skills_selector import select_skills


@dataclass
class BrowserSkillMatch:
    name: str
    score: float
    content: str
    metadata: dict
    browser: Optional[dict] = None


class BrowserSkillLoader:
    """Selects browser skills using Skills V2 metadata."""

    def __init__(self, skills_dir: Optional[Path] = None):
        self.skills_manager = get_skills_manager()
        if skills_dir:
            # Override skills directory if needed
            self.skills_manager.skills_dir = skills_dir
            self.skills_manager.reload()

    def match(self, task: str, domain: Optional[str] = None) -> List[BrowserSkillMatch]:
        """Return matched browser skills sorted by score."""
        url = None
        if domain:
            url = f"https://{domain}"

        selection = select_skills(
            task=task,
            url=url,
            agent_type=AgentType.BROWSER,
            skills_manager=self.skills_manager,
            max_skills=3,
            include_content=True,
        )

        matches: List[BrowserSkillMatch] = []
        for selected in selection.selected:
            metadata = self.skills_manager.skills.get(selected.name)
            if not metadata:
                continue
            matches.append(
                BrowserSkillMatch(
                    name=metadata.name,
                    score=selected.score,
                    content=selected.content,
                    metadata={
                        "name": metadata.name,
                        "description": metadata.description,
                        "domains": metadata.domains,
                        "triggers": metadata.triggers,
                        "required_context": metadata.required_context,
                        "allowed_tools": metadata.allowed_tools,
                        "success_criteria": metadata.success_criteria,
                    },
                    browser=metadata.browser,
                )
            )

        return matches

    def best_match(self, task: str, domain: Optional[str] = None) -> Optional[BrowserSkillMatch]:
        matches = self.match(task, domain)
        return matches[0] if matches else None
