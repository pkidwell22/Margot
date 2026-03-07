from app.routers import uploads
from app.routers.chat import resolve_attachment_content


def test_resolve_attachment_content_formats_metadata_and_body(monkeypatch):
    monkeypatch.setattr(
        uploads,
        "_file_storage",
        {
            "file_123": {
                "user_id": "user-1",
                "text_content": "Quarterly notes",
                "response": {
                    "filename": "notes.txt",
                    "mime_type": "text/plain",
                },
            }
        },
    )

    content = resolve_attachment_content(["file_123"], user_id="user-1")

    assert "Attached File: notes.txt" in content
    assert "MIME Type: text/plain" in content
    assert "Attachment content:" in content
    assert "Quarterly notes" in content


def test_resolve_attachment_content_skips_missing_or_other_user_files(monkeypatch):
    monkeypatch.setattr(
        uploads,
        "_file_storage",
        {
            "file_123": {
                "user_id": "user-2",
                "text_content": "Secret",
                "response": {
                    "filename": "secret.txt",
                    "mime_type": "text/plain",
                },
            }
        },
    )

    content = resolve_attachment_content(["missing", "file_123"], user_id="user-1")

    assert content == ""
