"""
Model routing policy for Browser Agent v2.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional

from app.config import settings


@dataclass
class ModelRoles:
    planner: str
    executor: str
    verifier: str
    vision: str


@dataclass
class ModelRoutingConfig:
    default_roles: ModelRoles
    per_domain_roles: Dict[str, ModelRoles]
    max_escalations_per_step: int = 1
    max_escalations_per_run: int = 3
    soft_cost_cap: float = 1.0  # Placeholder budget unit


class ModelRouter:
    """Selects models for planner/executor/verifier/vision roles."""

    def __init__(self, config: ModelRoutingConfig):
        self.config = config
        self.escalations_used = 0

    def resolve(self, role: str, domain: Optional[str] = None) -> str:
        if domain and domain in self.config.per_domain_roles:
            roles = self.config.per_domain_roles[domain]
        else:
            roles = self.config.default_roles

        return getattr(roles, role)

    def can_escalate(self) -> bool:
        return self.escalations_used < self.config.max_escalations_per_run

    def record_escalation(self) -> None:
        self.escalations_used += 1


DEFAULT_MODEL_ROLES = ModelRoles(
    planner=settings.browser_model,
    executor=settings.browser_model,
    verifier=settings.browser_model,
    vision=settings.browser_vision_model,
)


DEFAULT_ROUTING_CONFIG = ModelRoutingConfig(
    default_roles=DEFAULT_MODEL_ROLES,
    per_domain_roles={
        "linkedin.com": ModelRoles(
            planner=settings.browser_model,
            executor=settings.browser_model,
            verifier=settings.browser_model,
            vision=settings.browser_vision_model,
        ),
        "drive.google.com": ModelRoles(
            planner=settings.browser_model,
            executor=settings.browser_model,
            verifier=settings.browser_model,
            vision=settings.browser_vision_model,
        ),
    },
    max_escalations_per_step=1,
    max_escalations_per_run=3,
    soft_cost_cap=2.0,
)
