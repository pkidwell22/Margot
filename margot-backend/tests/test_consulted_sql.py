"""Tests for consulted-procedure SQL syntax — ensures CAST() form is used."""

import pytest


def _get_chat_source() -> str:
    """Read chat.py source as a plain string."""
    import pathlib
    return (pathlib.Path(__file__).resolve().parent.parent / "app" / "routers" / "chat.py").read_text()


def test_no_bind_param_double_colon_jsonb():
    """The SQL must not use :new_meta::jsonb (SQLAlchemy interprets as :jsonb bind)."""
    source = _get_chat_source()
    assert ":new_meta::jsonb" not in source, (
        "Found :new_meta::jsonb — SQLAlchemy will treat ::jsonb as a bind parameter"
    )


def test_uses_cast_function():
    """The bind parameter :new_meta must use CAST(... AS jsonb)."""
    source = _get_chat_source()
    assert "CAST(:new_meta AS jsonb)" in source, (
        "Expected CAST(:new_meta AS jsonb) in chat.py"
    )


def test_coalesce_literal_cast_is_ok():
    """The literal '{}'::jsonb (no bind param) is fine — only bind params conflict."""
    source = _get_chat_source()
    assert "'{}'::jsonb" in source, (
        "Expected COALESCE to keep literal '{}'::jsonb"
    )
