"""
Google Cloud OAuth constants and helpers shared across modules.
"""

from app.config import settings


EMAIL_SLOT_OAUTH_CONFIG = {
    "work": {
        "connection_name": "Margot Work Gmail",
        "connection_type": "marketing",
        "description": "Work Gmail connection",
        "use_secondary_client": False,
    },
    "personal": {
        "connection_name": "Margot Personal Gmail",
        "connection_type": "productivity",
        "description": "Personal Gmail connection",
        "use_secondary_client": True,
    },
}

VALID_EMAIL_OAUTH_SLOTS = frozenset(EMAIL_SLOT_OAUTH_CONFIG.keys())


def normalize_email_oauth_slot(slot: str) -> str:
    """Normalize UI slot labels to canonical keys used by backend routing."""
    return slot.strip().lower()


def resolve_client_secret_path(
    connection_type: str, use_secondary_client: bool = False
) -> str:
    """Resolve OAuth client secret path for a given connection type."""
    # productivity -> Mountain Meadow Systems client
    # marketing/custom -> default client unless secondary explicitly requested
    if connection_type == "productivity" and settings.google_client_secret_path_2:
        return settings.google_client_secret_path_2
    if use_secondary_client and settings.google_client_secret_path_2:
        return settings.google_client_secret_path_2
    return settings.google_client_secret_path
