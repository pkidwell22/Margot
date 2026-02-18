"""Comprehensive tests for semantic memory service."""
import pytest
from uuid import uuid4
from app.database import get_db_session
from app.services.memory.semantic import SemanticMemory as SemanticMemoryService
from app.services.memory.types import MemoryCategory


@pytest.mark.asyncio
async def test_create_semantic_memory():
    """Test creating a new semantic memory with embedding."""
    service = SemanticMemoryService(user_id="test_user")

    async with get_db_session() as db:
        memory_id = await service.upsert(
            db=db,
            content="User prefers dark mode",
            category=MemoryCategory.PREFERENCE,
            confidence=0.95
        )

        assert memory_id is not None
        assert isinstance(memory_id, str)
        print(f"✓ Created semantic memory: {memory_id}")


@pytest.mark.asyncio
async def test_semantic_memory_with_metadata():
    """Test creating memory with metadata tracking."""
    service = SemanticMemoryService(user_id=f"test_user_meta_{uuid4().hex[:8]}")

    async with get_db_session() as db:
        memory_id = await service.upsert(
            db=db,
            content="User works as a software engineer",
            category=MemoryCategory.FACT,
            confidence=1.0,
            metadata={"verified": True}
        )

        # Retrieve to verify metadata
        results = await service.retrieve(
            "software engineer",
            db=db,
            top_k=1
        )

        assert len(results) > 0
        memory = results[0]
        assert "metadata" in memory
        assert memory["metadata"]["verified"] is True
        assert "extracted_at" in memory["metadata"]
        assert "last_seen" in memory["metadata"]
        print("✓ Metadata tracking works correctly")


@pytest.mark.asyncio
async def test_retrieve_semantic_memories():
    """Test retrieving memories with semantic search."""
    service = SemanticMemoryService(user_id="test_user_retrieve")

    async with get_db_session() as db:
        # Create multiple memories
        await service.upsert(
            db=db,
            content="User loves Python programming",
            category=MemoryCategory.PREFERENCE
        )

        await service.upsert(
            db=db,
            content="User works with FastAPI",
            category=MemoryCategory.FACT
        )

        await service.upsert(
            db=db,
            content="User lives in Boston",
            category=MemoryCategory.FACT
        )

        # Retrieve with semantic search
        results = await service.retrieve(
            "programming languages",
            db=db,
            top_k=5
        )

        assert len(results) > 0
        # Should find Python-related memory with high similarity
        assert any("Python" in mem["content"] for mem in results)
        # Verify similarity scores are present
        assert all("similarity" in mem for mem in results)
        print(f"✓ Retrieved {len(results)} memories with similarity scores")


@pytest.mark.asyncio
async def test_deduplication_high_similarity():
    """Test that similar facts update existing memory instead of creating duplicates."""
    service = SemanticMemoryService(user_id=f"test_user_dedup_{uuid4().hex[:8]}")

    async with get_db_session() as db:
        # Create first memory
        id1 = await service.upsert(
            db=db,
            content="User prefers TypeScript for frontend development projects",
            category=MemoryCategory.PREFERENCE,
            confidence=0.9
        )

        # Try to add nearly identical fact (should update, not create)
        id2 = await service.upsert(
            db=db,
            content="User prefers TypeScript for frontend development projects.",
            category=MemoryCategory.PREFERENCE,
            confidence=0.95
        )

        # Should return same ID (updated existing memory)
        assert id1 == id2
        print("✓ Deduplication works (similar fact updated existing memory)")


@pytest.mark.asyncio
async def test_deduplication_different_facts():
    """Test that different facts create separate memories."""
    service = SemanticMemoryService(user_id="test_user_diff")

    async with get_db_session() as db:
        # Create first memory
        id1 = await service.upsert(
            db=db,
            content="User loves coffee",
            category=MemoryCategory.PREFERENCE
        )

        # Add completely different fact (should create new)
        id2 = await service.upsert(
            db=db,
            content="User works in Boston",
            category=MemoryCategory.FACT
        )

        # Should be different IDs
        assert id1 != id2
        print("✓ Different facts create separate memories")


@pytest.mark.asyncio
async def test_category_filtering():
    """Test filtering memories by category."""
    service = SemanticMemoryService(user_id="test_user_category")

    async with get_db_session() as db:
        # Create memories in different categories
        await service.upsert(
            db=db,
            content="User prefers dark mode",
            category=MemoryCategory.PREFERENCE
        )

        await service.upsert(
            db=db,
            content="User is a software developer",
            category=MemoryCategory.FACT
        )

        await service.upsert(
            db=db,
            content="Working on Margot project",
            category=MemoryCategory.CONTEXT
        )

        # Filter by PREFERENCE only
        prefs = await service.retrieve(
            "user preferences",
            db=db,
            category_filter=MemoryCategory.PREFERENCE,
            top_k=10
        )

        # Should only get preferences
        assert all(mem["category"] == "preference" for mem in prefs)
        print(f"✓ Category filtering works ({len(prefs)} preferences found)")


@pytest.mark.asyncio
async def test_confidence_filtering():
    """Test filtering by minimum confidence."""
    service = SemanticMemoryService(user_id="test_user_confidence")

    async with get_db_session() as db:
        # Create memories with different confidence scores
        await service.upsert(
            db=db,
            content="User definitely loves Python",
            category=MemoryCategory.PREFERENCE,
            confidence=1.0
        )

        await service.upsert(
            db=db,
            content="User might like JavaScript",
            category=MemoryCategory.PREFERENCE,
            confidence=0.4
        )

        await service.upsert(
            db=db,
            content="User probably likes Go",
            category=MemoryCategory.PREFERENCE,
            confidence=0.7
        )

        # Filter by confidence >= 0.7
        high_conf = await service.retrieve(
            "programming preferences",
            db=db,
            min_confidence=0.7,
            top_k=10
        )

        # Should only get high-confidence memories
        assert all(mem["confidence"] >= 0.7 for mem in high_conf)
        assert len(high_conf) == 2  # Should exclude the 0.4 one
        print(f"✓ Confidence filtering works ({len(high_conf)} high-confidence memories)")


@pytest.mark.asyncio
async def test_get_by_category():
    """Test getting all memories of a specific category."""
    service = SemanticMemoryService(user_id="test_user_get_cat")

    async with get_db_session() as db:
        # Create entities
        await service.upsert(
            db=db,
            content="Patrick Kidwell",
            category=MemoryCategory.ENTITY
        )

        await service.upsert(
            db=db,
            content="Margot AI Assistant",
            category=MemoryCategory.ENTITY
        )

        await service.upsert(
            db=db,
            content="User prefers concise responses",
            category=MemoryCategory.PREFERENCE
        )

        # Get all entities
        entities = await service.get_by_category(
            db=db,
            category=MemoryCategory.ENTITY,
            limit=50
        )

        assert len(entities) == 2
        assert all(mem["category"] == "entity" for mem in entities)
        print(f"✓ get_by_category works ({len(entities)} entities found)")


@pytest.mark.asyncio
async def test_update_memory():
    """Test updating a semantic memory."""
    service = SemanticMemoryService(user_id="test_user_update")

    async with get_db_session() as db:
        # Create memory
        memory_id = await service.upsert(
            db=db,
            content="User likes Python",
            category=MemoryCategory.PREFERENCE
        )

        # Update content (should regenerate embedding)
        success = await service.update(
            memory_id=memory_id,
            db=db,
            content="User loves Python and TypeScript"
        )

        assert success is True

        # Verify update
        results = await service.retrieve(
            "TypeScript",
            db=db,
            top_k=1
        )

        assert len(results) > 0
        assert "TypeScript" in results[0]["content"]
        print("✓ Memory update works (content and embedding regenerated)")


@pytest.mark.asyncio
async def test_update_confidence_only():
    """Test updating just confidence without regenerating embedding."""
    service = SemanticMemoryService(user_id="test_user_update_conf")

    async with get_db_session() as db:
        # Create memory
        memory_id = await service.upsert(
            db=db,
            content="User prefers tabs over spaces",
            category=MemoryCategory.PREFERENCE,
            confidence=0.8
        )

        # Update just confidence
        success = await service.update(
            memory_id=memory_id,
            db=db,
            confidence=0.95
        )

        assert success is True
        print("✓ Confidence-only update works")


@pytest.mark.asyncio
async def test_delete_memory():
    """Test deleting a semantic memory."""
    service = SemanticMemoryService(user_id="test_user_delete")

    async with get_db_session() as db:
        # Create memory
        memory_id = await service.upsert(
            db=db,
            content="Temporary fact to delete",
            category=MemoryCategory.FACT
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
async def test_batch_upsert():
    """Test batch upsert for performance."""
    service = SemanticMemoryService(user_id="test_user_batch")

    async with get_db_session() as db:
        # Prepare batch of memories
        memories = [
            {
                "content": "User prefers dark mode",
                "category": MemoryCategory.PREFERENCE,
                "confidence": 0.95
            },
            {
                "content": "User is a software engineer",
                "category": MemoryCategory.FACT,
                "confidence": 1.0
            },
            {
                "content": "User works with Python and FastAPI",
                "category": MemoryCategory.CONTEXT,
                "confidence": 0.9
            }
        ]

        # Batch upsert
        memory_ids = await service.upsert_batch(db, memories)

        assert len(memory_ids) == 3
        assert all(isinstance(mid, str) for mid in memory_ids)
        print(f"✓ Batch upsert works ({len(memory_ids)} memories created)")


@pytest.mark.asyncio
async def test_extract_from_messages_placeholder():
    """Test extract_from_messages placeholder (should return empty for now)."""
    service = SemanticMemoryService(user_id="test_user_extract")

    async with get_db_session() as db:
        messages = [
            {"role": "user", "content": "I love dark mode and prefer Python"},
            {"role": "assistant", "content": "Got it! I'll remember that."}
        ]

        # Call extraction (currently a placeholder)
        memory_ids = await service.extract_from_messages(
            db=db,
            messages=messages,
            conversation_id="test_conv_123"
        )

        # Should return empty list (placeholder implementation)
        assert memory_ids == []
        print("✓ extract_from_messages placeholder works (returns empty)")


@pytest.mark.asyncio
async def test_user_isolation():
    """Test that memories from different users don't interfere."""
    user1_service = SemanticMemoryService(user_id="user_1")
    user2_service = SemanticMemoryService(user_id="user_2")

    async with get_db_session() as db:
        # User 1 creates memory
        await user1_service.upsert(
            db=db,
            content="User 1 loves Python",
            category=MemoryCategory.PREFERENCE
        )

        # User 2 creates memory
        await user2_service.upsert(
            db=db,
            content="User 2 loves JavaScript",
            category=MemoryCategory.PREFERENCE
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
        assert all("User 1" in mem["content"] for mem in user1_results)
        assert all("User 2" in mem["content"] for mem in user2_results)
        print("✓ User isolation works (memories don't leak between users)")


@pytest.mark.asyncio
async def test_empty_query_handling():
    """Test handling of empty query."""
    service = SemanticMemoryService(user_id="test_user_empty")

    async with get_db_session() as db:
        # Create a memory
        await service.upsert(
            db=db,
            content="Test fact",
            category=MemoryCategory.FACT
        )

        # Retrieve with empty query (returns early with empty list)
        results = await service.retrieve(
            "",
            db=db,
            top_k=5
        )

        # Should return empty list without crashing
        assert isinstance(results, list)
        assert len(results) == 0
        print("✓ Empty query handled gracefully")


@pytest.mark.asyncio
async def test_very_low_similarity_threshold():
    """Test behavior with very low similarity threshold."""
    service = SemanticMemoryService(user_id="test_user_threshold")

    async with get_db_session() as db:
        # Create memory
        await service.upsert(
            db=db,
            content="User likes apples",
            category=MemoryCategory.PREFERENCE
        )

        # Search for completely unrelated topic
        results = await service.retrieve(
            "quantum physics",
            db=db,
            top_k=5
        )

        # Should still return results, but with low similarity
        if results:
            assert all(mem["similarity"] < 0.9 for mem in results)
        print("✓ Low similarity queries handled correctly")


@pytest.mark.asyncio
async def test_retrieve_with_top_k_limit():
    """Test that top_k limits results correctly."""
    service = SemanticMemoryService(user_id="test_user_topk")

    async with get_db_session() as db:
        # Create 10 memories
        for i in range(10):
            await service.upsert(
                db=db,
                content=f"Fact number {i}",
                category=MemoryCategory.FACT
            )

        # Retrieve with top_k=3
        results = await service.retrieve(
            "facts",
            db=db,
            top_k=3
        )

        # Should only get 3 results
        assert len(results) <= 3
        print(f"✓ top_k limit works ({len(results)} results returned)")


@pytest.mark.asyncio
async def test_combined_filters():
    """Test using category filter and confidence filter together."""
    service = SemanticMemoryService(user_id="test_user_combined")

    async with get_db_session() as db:
        # Create memories with various categories and confidences
        await service.upsert(
            db=db,
            content="High confidence preference",
            category=MemoryCategory.PREFERENCE,
            confidence=0.95
        )

        await service.upsert(
            db=db,
            content="Low confidence preference",
            category=MemoryCategory.PREFERENCE,
            confidence=0.4
        )

        await service.upsert(
            db=db,
            content="High confidence fact",
            category=MemoryCategory.FACT,
            confidence=0.9
        )

        # Retrieve with both filters
        results = await service.retrieve(
            "user info",
            db=db,
            category_filter=MemoryCategory.PREFERENCE,
            min_confidence=0.7,
            top_k=10
        )

        # Should only get high-confidence preferences
        assert all(mem["category"] == "preference" for mem in results)
        assert all(mem["confidence"] >= 0.7 for mem in results)
        assert len(results) == 1  # Only the high-confidence preference
        print("✓ Combined filters work correctly")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
