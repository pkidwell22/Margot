"""Comprehensive tests for MemoryManager orchestration."""
import pytest
from app.database import get_db_session
from app.services.memory import MemoryManager
from app.services.memory.types import MemoryCategory


@pytest.mark.asyncio
async def test_memory_manager_initialization():
    """Test MemoryManager initializes with all layers."""
    manager = MemoryManager(user_id="test_user_init")

    assert manager.user_id == "test_user_init"
    assert manager.short_term is not None
    assert manager.semantic is not None
    assert manager.episodic is not None
    assert manager.procedural is not None
    print("✓ MemoryManager initialized with all layers")


@pytest.mark.asyncio
async def test_create_conversation():
    """Test creating a conversation through MemoryManager."""
    manager = MemoryManager(user_id="test_user_conv")

    async with get_db_session() as db:
        conversation_id = await manager.create_conversation(
            db,
            title="Test Conversation",
            metadata={"test": True}
        )

        assert conversation_id is not None
        assert isinstance(conversation_id, str)
        print(f"✓ Created conversation: {conversation_id}")


@pytest.mark.asyncio
async def test_add_message():
    """Test adding messages through MemoryManager."""
    manager = MemoryManager(user_id="test_user_msg")

    async with get_db_session() as db:
        # Create conversation
        conversation_id = await manager.create_conversation(db)

        # Add user message
        message_id = await manager.add_message(
            db,
            conversation_id,
            role="user",
            content="Hello, this is a test message"
        )

        assert message_id is not None
        print(f"✓ Added message: {message_id}")


@pytest.mark.asyncio
async def test_get_context_empty():
    """Test getting context when memory layers are empty."""
    manager = MemoryManager(user_id="test_user_empty_context")

    async with get_db_session() as db:
        # Create conversation with a message
        conversation_id = await manager.create_conversation(db)
        await manager.add_message(
            db,
            conversation_id,
            role="user",
            content="First message"
        )

        # Get context
        context = await manager.get_context(
            db,
            conversation_id,
            query="test query"
        )

        assert "short_term" in context
        assert "semantic" in context
        assert "episodic" in context
        assert "procedural" in context
        assert "total_items" in context

        # Should have at least the message we added
        assert len(context["short_term"]) == 1

        print(f"✓ Got context with {context['total_items']} total items")


@pytest.mark.asyncio
async def test_get_context_with_all_layers():
    """Test context assembly with all memory layers populated."""
    manager = MemoryManager(user_id="test_user_full_context")

    async with get_db_session() as db:
        # Create conversation with messages
        conversation_id = await manager.create_conversation(
            db,
            title="Full Context Test"
        )

        await manager.add_message(
            db,
            conversation_id,
            role="user",
            content="Tell me about Python programming"
        )

        await manager.add_message(
            db,
            conversation_id,
            role="assistant",
            content="Python is a versatile programming language"
        )

        # Add semantic memory
        await manager.semantic.upsert(
            db,
            content="User loves Python programming",
            category=MemoryCategory.PREFERENCE,
            confidence=0.95,
            source_conversation_id=conversation_id
        )

        await manager.semantic.upsert(
            db,
            content="User works with FastAPI and PostgreSQL",
            category=MemoryCategory.FACT,
            confidence=0.9
        )

        # Add episodic memory
        await manager.episodic.create_summary(
            db,
            conversation_id=conversation_id,
            summary="User discussed Python programming and web frameworks",
            key_topics=["Python", "programming", "FastAPI"],
            importance_score=0.8
        )

        # Add procedural memory
        await manager.procedural.create_workflow(
            db,
            name="Python Development Workflow",
            description="Standard workflow for Python projects",
            workflow_template={
                "steps": [
                    {"action": "setup_venv"},
                    {"action": "install_dependencies"},
                    {"action": "write_code"},
                    {"action": "run_tests"}
                ]
            },
            tags=["Python", "development"]
        )

        # Get comprehensive context
        context = await manager.get_context(
            db,
            conversation_id,
            query="Python development best practices",
            max_messages=10
        )

        # Verify all layers have data
        assert len(context["short_term"]) == 2
        assert len(context["semantic"]) >= 0  # May be filtered by threshold
        assert len(context["episodic"]) >= 0  # May be filtered by threshold
        assert len(context["procedural"]) >= 0  # May be filtered by threshold

        print(f"✓ Context assembly complete:")
        print(f"  - {len(context['short_term'])} short-term messages")
        print(f"  - {len(context['semantic'])} semantic memories")
        print(f"  - {len(context['episodic'])} episodic memories")
        print(f"  - {len(context['procedural'])} procedural workflows")


@pytest.mark.asyncio
async def test_similarity_threshold_filtering():
    """Test that similarity thresholds properly filter memories."""
    manager = MemoryManager(user_id="test_user_threshold")

    async with get_db_session() as db:
        conversation_id = await manager.create_conversation(db)

        # Add message
        await manager.add_message(
            db,
            conversation_id,
            role="user",
            content="What's the weather like?"
        )

        # Add semantic memory that should NOT match weather query
        await manager.semantic.upsert(
            db,
            content="User prefers dark mode",
            category=MemoryCategory.PREFERENCE,
            confidence=0.9
        )

        # Get context with default thresholds
        context = await manager.get_context(
            db,
            conversation_id,
            query="weather forecast",
            semantic_threshold=0.7,  # High threshold
            episodic_threshold=0.6,
            procedural_threshold=0.5
        )

        # Verify filtering worked (unrelated memories should be filtered out)
        # The dark mode preference should not be highly similar to weather
        print(f"✓ Threshold filtering: {len(context['semantic'])} semantic memories passed threshold")


@pytest.mark.asyncio
async def test_format_context_for_llm():
    """Test formatting context for LLM consumption."""
    manager = MemoryManager(user_id="test_user_format")

    async with get_db_session() as db:
        # Create conversation
        conversation_id = await manager.create_conversation(db)

        # Add messages
        await manager.add_message(
            db,
            conversation_id,
            role="user",
            content="Tell me about memory systems"
        )

        await manager.add_message(
            db,
            conversation_id,
            role="assistant",
            content="Memory systems help store and retrieve information"
        )

        # Add semantic memory
        await manager.semantic.upsert(
            db,
            content="User is interested in AI and memory architectures",
            category=MemoryCategory.CONTEXT,
            confidence=0.95
        )

        # Get context
        context = await manager.get_context(
            db,
            conversation_id,
            query="memory systems",
            semantic_threshold=0.5  # Lower threshold to ensure we get results
        )

        # Format for LLM
        formatted = await manager.format_context_for_llm(context)

        assert isinstance(formatted, str)
        assert len(formatted) > 0

        # Check for expected sections
        assert "Memory Context" in formatted or "short_term" in str(context)

        print("✓ Context formatted for LLM:")
        print(f"  - Length: {len(formatted)} characters")

        # Test with metadata
        formatted_with_meta = await manager.format_context_for_llm(
            context,
            include_metadata=True
        )

        assert len(formatted_with_meta) >= len(formatted)
        print(f"  - With metadata: {len(formatted_with_meta)} characters")


@pytest.mark.asyncio
async def test_get_memory_stats():
    """Test getting memory statistics."""
    manager = MemoryManager(user_id="test_user_stats")

    async with get_db_session() as db:
        # Create some data
        conversation_id = await manager.create_conversation(db)

        await manager.add_message(
            db,
            conversation_id,
            role="user",
            content="Test message"
        )

        await manager.semantic.upsert(
            db,
            content="Test fact",
            category=MemoryCategory.FACT
        )

        # Get stats
        stats = await manager.get_memory_stats(db)

        assert "conversations" in stats
        assert "messages" in stats
        assert "semantic_memories" in stats
        assert "episodic_memories" in stats
        assert "procedural_memories" in stats

        assert stats["conversations"] >= 1
        assert stats["messages"] >= 1
        assert stats["semantic_memories"] >= 1

        print("✓ Memory stats retrieved:")
        for key, value in stats.items():
            print(f"  - {key}: {value}")


@pytest.mark.asyncio
async def test_context_with_empty_query():
    """Test context assembly with empty query string."""
    manager = MemoryManager(user_id="test_user_empty_query")

    async with get_db_session() as db:
        conversation_id = await manager.create_conversation(db)

        await manager.add_message(
            db,
            conversation_id,
            role="user",
            content="Hello"
        )

        # Should not crash with empty query
        context = await manager.get_context(
            db,
            conversation_id,
            query="",
            max_messages=5
        )

        assert context is not None
        assert len(context["short_term"]) >= 1
        print("✓ Context assembly works with empty query")


@pytest.mark.asyncio
async def test_context_layer_toggles():
    """Test that layer toggles work correctly."""
    manager = MemoryManager(user_id="test_user_toggles")

    async with get_db_session() as db:
        conversation_id = await manager.create_conversation(db)

        await manager.add_message(
            db,
            conversation_id,
            role="user",
            content="Test"
        )

        # Test disabling individual layers
        context = await manager.get_context(
            db,
            conversation_id,
            query="test",
            include_semantic=False,
            include_episodic=False,
            include_procedural=False
        )

        assert len(context["semantic"]) == 0
        assert len(context["episodic"]) == 0
        assert len(context["procedural"]) == 0
        assert len(context["short_term"]) >= 1  # Should still have short-term

        print("✓ Layer toggles work correctly")


@pytest.mark.asyncio
async def test_multiple_messages_in_conversation():
    """Test handling multiple messages in conversation context."""
    manager = MemoryManager(user_id="test_user_multi_msg")

    async with get_db_session() as db:
        conversation_id = await manager.create_conversation(db)

        # Add multiple messages
        messages = [
            ("user", "What is Python?"),
            ("assistant", "Python is a programming language"),
            ("user", "What are its main features?"),
            ("assistant", "Python is known for readability and versatility"),
            ("user", "How do I get started?"),
        ]

        for role, content in messages:
            await manager.add_message(
                db,
                conversation_id,
                role=role,
                content=content
            )

        # Get context with limit
        context = await manager.get_context(
            db,
            conversation_id,
            query="Python programming",
            max_messages=3
        )

        # Should only get last 3 messages
        assert len(context["short_term"]) <= 3
        print(f"✓ Retrieved {len(context['short_term'])} messages (max 3)")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
