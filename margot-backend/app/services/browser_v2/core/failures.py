"""
Failure taxonomy for Browser Agent v2.
"""

from enum import Enum


class FailureReason(str, Enum):
    LOGIN_REQUIRED = "login_required"
    BLOCKED_MODAL = "blocked_modal"
    ELEMENT_NOT_FOUND = "element_not_found"
    NO_STATE_CHANGE = "no_state_change"
    RATE_LIMITED = "rate_limited"
    PERMISSION_DENIED = "permission_denied"
    CAPTCHA = "captcha"
    VERIFICATION_FAILED = "verification_failed"
    UNKNOWN = "unknown"
