"""
Basic tests for memory system.

These tests verify the core memory architecture is properly set up.
Full integration tests will require database setup.

Run with: pytest tests/test_memory_basic.py
"""
import pytest


def test_memory_imports():
    """Test that all memory modules can be imported."""
    from app.services.memory import (
        MemoryManager,
        ShortTermMemory,
        SemanticMemory,
        EpisodicMemory,
        ProceduralMemory,
        generate_embedding,
        generate_embeddings,
    )

    assert MemoryManager is not None
    assert ShortTermMemory is not None
    assert SemanticMemory is not None
    assert EpisodicMemory is not None
    assert ProceduralMemory is not None
    assert generate_embedding is not None
    assert generate_embeddings is not None


def test_memory_manager_initialization():
    """Test MemoryManager can be initialized."""
    from app.services.memory import MemoryManager

    manager = MemoryManager(user_id="test_user")

    assert manager.user_id == "test_user"
    assert manager.short_term is not None
    assert manager.semantic is not None
    assert manager.episodic is not None
    assert manager.procedural is not None


def test_database_models():
    """Test that database models can be imported."""
    from app.models.memory import (
        Conversation,
        Message,
        SemanticMemory,
        EpisodicMemory,
        ProceduralMemory,
        MemoryOperation,
    )

    assert Conversation is not None
    assert Message is not None
    assert SemanticMemory is not None
    assert EpisodicMemory is not None
    assert ProceduralMemory is not None
    assert MemoryOperation is not None


def test_database_connection_module():
    """Test database module can be imported."""
    from app.database import (
        get_database_url,
        get_engine,
        get_session_maker,
        get_db,
        get_db_session,
    )

    assert get_database_url is not None
    assert get_engine is not None
    assert get_session_maker is not None
    assert get_db is not None
    assert get_db_session is not None


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
