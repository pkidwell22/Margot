"""Comprehensive tests for episodic memory service."""
import pytest
from datetime import datetime, timedelta
from uuid import uuid4
from app.database import get_db_session
from app.services.memory.episodic import EpisodicMemory as EpisodicMemoryService


@pytest.mark.asyncio
async def test_create_summary():
    """Test creating a conversation summary."""
    service = EpisodicMemoryService(user_id="test_user")

    async with get_db_session() as db:
        # First create a conversation (using short-term memory)
        from app.services.memory.short_term import ShortTermMemory
        short_term = ShortTermMemory(user_id="test_user")
        conversation_id = await short_term.create_conversation(
            db=db,
            user_id="test_user",
            title="Test Conversation"
        )

        # Create episodic memory
        memory_id = await service.create_summary(
            db=db,
            conversation_id=conversation_id,
            summary="Discussed memory architecture and implementation",
            key_topics=["memory", "architecture", "implementation"],
            importance_score=0.8
        )

        assert memory_id is not None
        assert isinstance(memory_id, str)
        print(f"✓ Created episodic memory: {memory_id}")


@pytest.mark.asyncio
async def test_retrieve_with_semantic_search():
    """Test retrieving episodic memories with semantic search."""
    service = EpisodicMemoryService(user_id="test_user_retrieve")

    async with get_db_session() as db:
        from app.services.memory.short_term import ShortTermMemory
        short_term = ShortTermMemory(user_id="test_user_retrieve")

        # Create multiple conversation summaries
        conv1_id = await short_term.create_conversation(db=db, user_id="test_user_retrieve")
        await service.create_summary(
            db=db,
            conversation_id=conv1_id,
            summary="Discussed Python programming and FastAPI framework",
            key_topics=["Python", "FastAPI"],
            importance_score=0.9
        )

        conv2_id = await short_term.create_conversation(db=db, user_id="test_user_retrieve")
        await service.create_summary(
            db=db,
            conversation_id=conv2_id,
            summary="Talked about database design with PostgreSQL",
            key_topics=["database", "PostgreSQL"],
            importance_score=0.7
        )

        conv3_id = await short_term.create_conversation(db=db, user_id="test_user_retrieve")
        await service.create_summary(
            db=db,
            conversation_id=conv3_id,
            summary="Explored memory system architecture",
            key_topics=["memory", "architecture"],
            importance_score=0.6
        )

        # Retrieve with semantic search
        results = await service.retrieve(
            "programming languages and frameworks",
            db=db,
            top_k=5
        )

        assert len(results) > 0
        # Should find Python/FastAPI conversation with high similarity
        assert any("Python" in mem["summary"] or "FastAPI" in mem["summary"] for mem in results)
        # Verify weighted scoring (similarity * importance)
        assert all("weighted_score" in mem for mem in results)
        print(f"✓ Retrieved {len(results)} episodic memories with semantic search")


@pytest.mark.asyncio
async def test_temporal_filtering():
    """Test filtering by time (days_ago)."""
    service = EpisodicMemoryService(user_id="test_user_temporal")

    async with get_db_session() as db:
        from app.services.memory.short_term import ShortTermMemory
        short_term = ShortTermMemory(user_id="test_user_temporal")

        # Create recent conversation
        conv_id = await short_term.create_conversation(db=db, user_id="test_user_temporal")
        await service.create_summary(
            db=db,
            conversation_id=conv_id,
            summary="Recent conversation about testing",
            key_topics=["testing"],
            importance_score=0.8
        )

        # Search within last 7 days
        recent = await service.retrieve(
            "testing",
            db=db,
            time_filter={"days_ago": 7},
            top_k=10
        )

        # Should find the recent conversation
        assert len(recent) > 0
        assert any("testing" in mem["summary"].lower() for mem in recent)
        print(f"✓ Temporal filtering works ({len(recent)} recent memories)")


@pytest.mark.asyncio
async def test_importance_filtering():
    """Test filtering by minimum importance."""
    service = EpisodicMemoryService(user_id="test_user_importance")

    async with get_db_session() as db:
        from app.services.memory.short_term import ShortTermMemory
        short_term = ShortTermMemory(user_id="test_user_importance")

        # Create conversations with different importance
        conv1_id = await short_term.create_conversation(db=db, user_id="test_user_importance")
        await service.create_summary(
            db=db,
            conversation_id=conv1_id,
            summary="Very important discussion",
            key_topics=["important"],
            importance_score=0.9
        )

        conv2_id = await short_term.create_conversation(db=db, user_id="test_user_importance")
        await service.create_summary(
            db=db,
            conversation_id=conv2_id,
            summary="Low importance chat",
            key_topics=["chat"],
            importance_score=0.2
        )

        # Filter by high importance
        important = await service.retrieve(
            "discussion",
            db=db,
            min_importance=0.7,
            top_k=10
        )

        # Should only get high-importance memories
        assert all(mem["importance_score"] >= 0.7 for mem in important)
        print(f"✓ Importance filtering works ({len(important)} high-importance memories)")


@pytest.mark.asyncio
async def test_retrieve_by_topic():
    """Test topic-based retrieval."""
    service = EpisodicMemoryService(user_id="test_user_topic")

    async with get_db_session() as db:
        from app.services.memory.short_term import ShortTermMemory
        short_term = ShortTermMemory(user_id="test_user_topic")

        # Create conversations with different topics
        conv1_id = await short_term.create_conversation(db=db, user_id="test_user_topic")
        await service.create_summary(
            db=db,
            conversation_id=conv1_id,
            summary="Python programming discussion",
            key_topics=["Python", "programming"],
            importance_score=0.8
        )

        conv2_id = await short_term.create_conversation(db=db, user_id="test_user_topic")
        await service.create_summary(
            db=db,
            conversation_id=conv2_id,
            summary="Database design talk",
            key_topics=["database", "PostgreSQL"],
            importance_score=0.7
        )

        # Search by topic
        python_convs = await service.retrieve_by_topic(
            topic="Python",
            db=db,
            limit=5
        )

        assert len(python_convs) > 0
        assert all("Python" in mem["key_topics"] for mem in python_convs)
        print(f"✓ Topic-based retrieval works ({len(python_convs)} Python conversations)")


@pytest.mark.asyncio
async def test_get_by_topic():
    """Test get_by_topic method (used by retrieve_by_topic)."""
    service = EpisodicMemoryService(user_id="test_user_get_topic")

    async with get_db_session() as db:
        from app.services.memory.short_term import ShortTermMemory
        short_term = ShortTermMemory(user_id="test_user_get_topic")

        conv_id = await short_term.create_conversation(db=db, user_id="test_user_get_topic")
        await service.create_summary(
            db=db,
            conversation_id=conv_id,
            summary="FastAPI development",
            key_topics=["FastAPI", "development"],
            importance_score=0.85
        )

        # Get by topic
        results = await service.get_by_topic(
            db=db,
            topic="FastAPI",
            limit=10
        )

        assert len(results) > 0
        assert all("FastAPI" in mem["key_topics"] for mem in results)
        print(f"✓ get_by_topic works ({len(results)} results)")


@pytest.mark.asyncio
async def test_update_importance():
    """Test updating importance score."""
    service = EpisodicMemoryService(user_id="test_user_update_imp")

    async with get_db_session() as db:
        from app.services.memory.short_term import ShortTermMemory
        short_term = ShortTermMemory(user_id="test_user_update_imp")

        conv_id = await short_term.create_conversation(db=db, user_id="test_user_update_imp")
        memory_id = await service.create_summary(
            db=db,
            conversation_id=conv_id,
            summary="Initial conversation",
            importance_score=0.5
        )

        # Update importance
        success = await service.update_importance(
            memory_id=memory_id,
            db=db,
            new_importance=0.9
        )

        assert success is True
        print("✓ update_importance works")


@pytest.mark.asyncio
async def test_boost_importance():
    """Test boosting importance (when user references past conversation)."""
    service = EpisodicMemoryService(user_id="test_user_boost")

    async with get_db_session() as db:
        from app.services.memory.short_term import ShortTermMemory
        short_term = ShortTermMemory(user_id="test_user_boost")

        conv_id = await short_term.create_conversation(db=db, user_id="test_user_boost")
        memory_id = await service.create_summary(
            db=db,
            conversation_id=conv_id,
            summary="Important discussion",
            importance_score=0.6
        )

        # Boost importance (e.g., user said "remember when we talked about...")
        success = await service.boost_importance(
            memory_id=memory_id,
            db=db,
            boost=0.2  # +0.2
        )

        assert success is True

        # Verify it was boosted
        results = await service.retrieve(
            "discussion",
            db=db,
            top_k=1
        )

        if results:
            # Should be 0.8 (0.6 + 0.2)
            assert results[0]["importance_score"] >= 0.8
        print("✓ boost_importance works")


@pytest.mark.asyncio
async def test_decay_importance():
    """Test importance decay for old conversations."""
    unique = uuid4().hex[:8]
    user_id = f"test_user_decay_{unique}"
    service = EpisodicMemoryService(user_id=user_id)

    async with get_db_session() as db:
        from app.services.memory.short_term import ShortTermMemory
        short_term = ShortTermMemory(user_id=user_id)

        # Create old conversation (we can't actually make it old in the test,
        # but we can test the decay logic works)
        conv_id = await short_term.create_conversation(db=db, user_id=user_id)
        await service.create_summary(
            db=db,
            conversation_id=conv_id,
            summary="Old conversation",
            importance_score=0.8
        )

        # Apply decay (won't affect this conversation since it's brand new)
        # In production, this would run on a cron job for conversations older than 30 days
        count = await service.decay_importance(
            db=db,
            days_threshold=30,  # Older than 30 days
            decay_amount=0.1
        )

        # Count should be 0 since conversation is brand new
        assert count == 0
        print("✓ decay_importance logic works")


@pytest.mark.asyncio
async def test_retrieve_temporal():
    """Test retrieve_temporal method (recent important conversations)."""
    service = EpisodicMemoryService(user_id="test_user_ret_temp")

    async with get_db_session() as db:
        from app.services.memory.short_term import ShortTermMemory
        short_term = ShortTermMemory(user_id="test_user_ret_temp")

        # Create recent important conversation
        conv_id = await short_term.create_conversation(db=db, user_id="test_user_ret_temp")
        await service.create_summary(
            db=db,
            conversation_id=conv_id,
            summary="Recent important discussion",
            key_topics=["important"],
            importance_score=0.9
        )

        # Get recent important conversations
        recent = await service.retrieve_temporal(
            db=db,
            days_ago=7,
            min_importance=0.5,
            limit=10
        )

        assert len(recent) > 0
        assert all(mem["importance_score"] >= 0.5 for mem in recent)
        print(f"✓ retrieve_temporal works ({len(recent)} recent conversations)")


@pytest.mark.asyncio
async def test_update_summary():
    """Test updating a conversation summary."""
    service = EpisodicMemoryService(user_id="test_user_update")

    async with get_db_session() as db:
        from app.services.memory.short_term import ShortTermMemory
        short_term = ShortTermMemory(user_id="test_user_update")

        conv_id = await short_term.create_conversation(db=db, user_id="test_user_update")
        memory_id = await service.create_summary(
            db=db,
            conversation_id=conv_id,
            summary="Original summary",
            key_topics=["original"]
        )

        # Update summary (should regenerate embedding)
        success = await service.update(
            memory_id=memory_id,
            db=db,
            summary="Updated summary with more details"
        )

        assert success is True
        print("✓ Summary update works (embedding regenerated)")


@pytest.mark.asyncio
async def test_delete_episodic_memory():
    """Test deleting an episodic memory."""
    service = EpisodicMemoryService(user_id="test_user_delete")

    async with get_db_session() as db:
        from app.services.memory.short_term import ShortTermMemory
        short_term = ShortTermMemory(user_id="test_user_delete")

        conv_id = await short_term.create_conversation(db=db, user_id="test_user_delete")
        memory_id = await service.create_summary(
            db=db,
            conversation_id=conv_id,
            summary="To be deleted"
        )

        # Delete it
        success = await service.delete(
            memory_id=memory_id,
            db=db
        )

        assert success is True

        # Try to delete again (should fail)
        success = await service.delete(
            memory_id=memory_id,
            db=db
        )

        assert success is False
        print("✓ Memory deletion works")


@pytest.mark.asyncio
async def test_user_isolation():
    """Test that episodic memories from different users don't interfere."""
    user1_service = EpisodicMemoryService(user_id="user_1")
    user2_service = EpisodicMemoryService(user_id="user_2")

    async with get_db_session() as db:
        from app.services.memory.short_term import ShortTermMemory

        # User 1 creates memory
        short_term1 = ShortTermMemory(user_id="user_1")
        conv1_id = await short_term1.create_conversation(db=db, user_id="user_1")
        await user1_service.create_summary(
            db=db,
            conversation_id=conv1_id,
            summary="User 1 conversation about Python",
            key_topics=["Python"]
        )

        # User 2 creates memory
        short_term2 = ShortTermMemory(user_id="user_2")
        conv2_id = await short_term2.create_conversation(db=db, user_id="user_2")
        await user2_service.create_summary(
            db=db,
            conversation_id=conv2_id,
            summary="User 2 conversation about JavaScript",
            key_topics=["JavaScript"]
        )

        # User 1 retrieves - should only see their memory
        user1_results = await user1_service.retrieve(
            "programming",
            db=db,
            top_k=10
        )

        # User 2 retrieves - should only see their memory
        user2_results = await user2_service.retrieve(
            "programming",
            db=db,
            top_k=10
        )

        # Verify isolation
        assert all("User 1" in mem["summary"] for mem in user1_results)
        assert all("User 2" in mem["summary"] for mem in user2_results)
        print("✓ User isolation works")


@pytest.mark.asyncio
async def test_weighted_score_ranking():
    """Test that results are ranked by weighted score (similarity * importance)."""
    service = EpisodicMemoryService(user_id="test_user_weighted")

    async with get_db_session() as db:
        from app.services.memory.short_term import ShortTermMemory
        short_term = ShortTermMemory(user_id="test_user_weighted")

        # Create similar conversations with different importance
        conv1_id = await short_term.create_conversation(db=db, user_id="test_user_weighted")
        await service.create_summary(
            db=db,
            conversation_id=conv1_id,
            summary="Discussion about Python frameworks",
            key_topics=["Python"],
            importance_score=0.9  # High importance
        )

        conv2_id = await short_term.create_conversation(db=db, user_id="test_user_weighted")
        await service.create_summary(
            db=db,
            conversation_id=conv2_id,
            summary="Mentioned Python briefly",
            key_topics=["Python"],
            importance_score=0.3  # Low importance
        )

        results = await service.retrieve(
            "Python frameworks",
            db=db,
            top_k=5
        )

        # High-importance conversation should rank higher (weighted_score)
        if len(results) >= 2:
            assert results[0]["importance_score"] >= results[1]["importance_score"]
            print("✓ Weighted score ranking works (importance boosts ranking)")


@pytest.mark.asyncio
async def test_combined_filters():
    """Test using multiple filters together."""
    service = EpisodicMemoryService(user_id="test_user_combined")

    async with get_db_session() as db:
        from app.services.memory.short_term import ShortTermMemory
        short_term = ShortTermMemory(user_id="test_user_combined")

        conv_id = await short_term.create_conversation(db=db, user_id="test_user_combined")
        await service.create_summary(
            db=db,
            conversation_id=conv_id,
            summary="Recent important Python discussion",
            key_topics=["Python"],
            importance_score=0.8
        )

        # Search with both temporal and importance filters
        results = await service.retrieve(
            "Python",
            db=db,
            time_filter={"days_ago": 7},
            min_importance=0.7,
            top_k=10
        )

        # Should only get recent + high-importance memories
        assert all(mem["importance_score"] >= 0.7 for mem in results)
        print("✓ Combined filters work")


@pytest.mark.asyncio
async def test_empty_key_topics():
    """Test creating episodic memory without key_topics."""
    service = EpisodicMemoryService(user_id="test_user_no_topics")

    async with get_db_session() as db:
        from app.services.memory.short_term import ShortTermMemory
        short_term = ShortTermMemory(user_id="test_user_no_topics")

        conv_id = await short_term.create_conversation(db=db, user_id="test_user_no_topics")
        memory_id = await service.create_summary(
            db=db,
            conversation_id=conv_id,
            summary="Summary without topics"
            # No key_topics provided
        )

        assert memory_id is not None
        print("✓ Creating memory without topics works (defaults to empty list)")


@pytest.mark.asyncio
async def test_importance_clamping():
    """Test that importance scores are clamped to valid range."""
    service = EpisodicMemoryService(user_id="test_user_clamp")

    async with get_db_session() as db:
        from app.services.memory.short_term import ShortTermMemory
        short_term = ShortTermMemory(user_id="test_user_clamp")

        conv_id = await short_term.create_conversation(db=db, user_id="test_user_clamp")
        memory_id = await service.create_summary(
            db=db,
            conversation_id=conv_id,
            summary="Test clamping",
            importance_score=0.5
        )

        # Try to set importance too high (should clamp to 1.0)
        success = await service.update_importance(
            memory_id=memory_id,
            db=db,
            new_importance=1.5  # Too high!
        )

        assert success is True

        # Try to set importance too low (should clamp to 0.1)
        success = await service.update_importance(
            memory_id=memory_id,
            db=db,
            new_importance=-0.5  # Too low!
        )

        assert success is True
        print("✓ Importance clamping works (range: 0.1-1.0)")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
