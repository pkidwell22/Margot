"""Learning quality-gate configuration (LOBSTER3-006).

Centralises all thresholds, rate limits, and toggle flags for the
learning pipeline.  Every value is overridable via an environment
variable named ``LEARNING_<FIELD_UPPER>`` (e.g.
``LEARNING_MIN_DIAGNOSIS_CONFIDENCE=0.8``).
"""

import os
from dataclasses import dataclass
from enum import Enum


# ── Canonical enums ─────────────────────────────────────────────────────


class AuditAction(str, Enum):
    """Canonical action values for learning_audit_log.action column."""

    CREATED_PROCEDURE = "created_procedure"
    UPDATED_PROCEDURE = "updated_procedure"
    CREATED_SKILL = "created_skill"
    SKILL_FAILED = "skill_failed"
    FLAGGED_FOR_REVIEW = "flagged_for_review"
    SKIPPED = "skipped"
    ERROR = "error"


class GateName(str, Enum):
    """Canonical gate names for gate_that_stopped fields."""

    UNKNOWN_STRATEGY = "unknown_strategy"
    CONFIDENCE = "confidence"
    NOISE_FILTER = "noise_filter"
    RATE_LIMIT = "rate_limit"
    DEDUP = "dedup"
    TEMPLATE_VALIDATION = "template_validation"


# ── Configuration dataclass ─────────────────────────────────────────────


@dataclass
class LearningConfig:
    """Centralised knobs for the learning quality-gate pipeline."""

    # G1: Confidence thresholds
    min_diagnosis_confidence: float = 0.6
    min_confidence_new_procedure: float = 0.6
    min_confidence_update_procedure: float = 0.5
    min_confidence_new_skill: float = 0.7

    # G2: Noise filtering
    min_failures_before_learning: int = 2
    transient_error_cooldown_hours: int = 24
    transient_categories: tuple = ("api_error", "auth_failure", "data_not_found")

    # G3: Rate limiting
    max_procedures_per_day: int = 10
    max_skills_per_day: int = 3
    max_adaptations_per_conversation: int = 2

    # G4: Dedup
    procedure_similarity_threshold: float = 0.85
    skill_similarity_threshold: float = 0.80

    # G5: Template validation
    max_workflow_steps: int = 20

    # Skill cap (from 005, centralised here)
    max_auto_skills_total: int = 18

    # Audit
    audit_log_enabled: bool = True

    def __post_init__(self):
        """Override from env vars if present."""
        for f in self.__dataclass_fields__:
            env_key = f"LEARNING_{f.upper()}"
            env_val = os.environ.get(env_key)
            if env_val is not None:
                field_type = type(getattr(self, f))
                if field_type == bool:
                    setattr(self, f, env_val.lower() in ("1", "true", "yes"))
                elif field_type == tuple:
                    setattr(self, f, tuple(env_val.split(",")))
                else:
                    setattr(self, f, field_type(env_val))


LEARNING_CONFIG = LearningConfig()
