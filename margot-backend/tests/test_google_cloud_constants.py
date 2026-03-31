from app.services.google_cloud import constants


def test_normalize_email_oauth_slot_strips_and_lowercases():
    assert constants.normalize_email_oauth_slot(" Work ") == "work"
    assert constants.normalize_email_oauth_slot("PERSONAL") == "personal"


def test_email_slot_mapping_preserves_expected_connection_types():
    assert constants.EMAIL_SLOT_OAUTH_CONFIG["work"]["connection_type"] == "marketing"
    assert (
        constants.EMAIL_SLOT_OAUTH_CONFIG["personal"]["connection_type"]
        == "productivity"
    )
    assert constants.EMAIL_SLOT_OAUTH_CONFIG["work"]["use_secondary_client"] is False
    assert constants.EMAIL_SLOT_OAUTH_CONFIG["personal"]["use_secondary_client"] is True


def test_resolve_client_secret_path_prefers_productivity_secondary_client(monkeypatch):
    monkeypatch.setattr(
        constants.settings, "google_client_secret_path", "/tmp/primary.json"
    )
    monkeypatch.setattr(
        constants.settings, "google_client_secret_path_2", "/tmp/secondary.json"
    )

    assert constants.resolve_client_secret_path("marketing") == "/tmp/primary.json"
    assert constants.resolve_client_secret_path("productivity") == "/tmp/secondary.json"
    assert (
        constants.resolve_client_secret_path("custom", use_secondary_client=True)
        == "/tmp/secondary.json"
    )
