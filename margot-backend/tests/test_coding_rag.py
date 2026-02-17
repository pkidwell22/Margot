"""Comprehensive tests for coding practices RAG system."""
import pytest
from uuid import UUID, uuid4
from app.database import get_db_session
from app.services.coding_rag import CodingRAGSystem
from app.models.coding_practice import (
    PracticeCategory,
    CodingPracticeCreate,
    CodingPracticeUpdate,
    PracticeSearchRequest
)


@pytest.mark.asyncio
async def test_create_coding_practice():
    """Test creating a new coding practice with embedding."""
    rag = CodingRAGSystem()

    async with get_db_session() as db:
        practice = CodingPracticeCreate(
            category=PracticeCategory.REACT_PATTERNS,
            title="Use Custom Hooks for Logic Separation",
            content="Extract complex logic into custom hooks for better reusability and testing. Custom hooks should start with 'use' prefix and can call other hooks.",
            language="typescript",
            framework="react"
        )

        practice_id = await rag.upsert_practice(db, practice)

        assert practice_id is not None
        assert isinstance(practice_id, UUID)
        print(f"Created coding practice: {practice_id}")


@pytest.mark.asyncio
async def test_get_practice_by_id():
    """Test retrieving a practice by ID."""
    rag = CodingRAGSystem()

    async with get_db_session() as db:
        # Create practice
        practice = CodingPracticeCreate(
            category=PracticeCategory.FASTAPI_PATTERNS,
            title="Async Database Operations",
            content="Always use async database operations with SQLAlchemy's AsyncSession for non-blocking I/O. This improves concurrency and performance.",
            language="python",
            framework="fastapi"
        )

        practice_id = await rag.upsert_practice(db, practice)

        # Retrieve it
        result = await rag.get_practice(db, practice_id)

        assert result is not None
        assert result.id == practice_id
        assert result.title == practice.title
        assert result.category == PracticeCategory.FASTAPI_PATTERNS
        assert result.language == "python"
        assert result.framework == "fastapi"
        print(f"Retrieved practice: {result.title}")


@pytest.mark.asyncio
async def test_semantic_search():
    """Test vector similarity search for practices."""
    rag = CodingRAGSystem()

    async with get_db_session() as db:
        # Create test practices
        practices = [
            CodingPracticeCreate(
                category=PracticeCategory.REACT_PATTERNS,
                title="State Management with Zustand",
                content="Use Zustand for lightweight state management in React. It's simpler than Redux and doesn't require boilerplate.",
                language="typescript",
                framework="react"
            ),
            CodingPracticeCreate(
                category=PracticeCategory.FASTAPI_PATTERNS,
                title="Async Database Operations",
                content="Always use async database operations with asyncpg for better performance in FastAPI applications.",
                language="python",
                framework="fastapi"
            ),
            CodingPracticeCreate(
                category=PracticeCategory.TESTING,
                title="Test Isolation",
                content="Each test should be isolated and not depend on the state of other tests. Use fixtures for setup and teardown.",
                language="python"
            )
        ]

        for p in practices:
            await rag.upsert_practice(db, p)

        # Search for React patterns
        request = PracticeSearchRequest(
            query="state management in React applications",
            language="typescript",
            top_k=5
        )

        response = await rag.retrieve(db, request)

        assert len(response.practices) > 0
        # First result should be about React state management
        assert "zustand" in response.practices[0].content.lower() or "state" in response.practices[0].title.lower()
        # Verify similarity scores
        assert all(p.similarity is not None for p in response.practices)
        print(f"Retrieved {len(response.practices)} practices with similarity scores")


@pytest.mark.asyncio
async def test_deduplication():
    """Test that similar practices get deduplicated."""
    rag = CodingRAGSystem()

    async with get_db_session() as db:
        practice1 = CodingPracticeCreate(
            category=PracticeCategory.TESTING,
            title="Unit Testing Best Practices",
            content="Always write unit tests for business logic. Tests should be fast, isolated, and repeatable.",
            language="python"
        )

        # Insert first time
        id1 = await rag.upsert_practice(db, practice1)

        # Try to insert very similar practice (should update, not create new)
        practice2 = CodingPracticeCreate(
            category=PracticeCategory.TESTING,
            title="Unit Testing Best Practices",
            content="Always write unit tests for your business logic. Tests should be fast, isolated, and repeatable for reliability.",
            language="python"
        )

        id2 = await rag.upsert_practice(db, practice2)

        # Should return same ID (updated existing)
        assert id1 == id2
        print("Deduplication works (similar practice updated existing)")


@pytest.mark.asyncio
async def test_different_practices_not_deduplicated():
    """Test that different practices create separate entries."""
    rag = CodingRAGSystem()

    async with get_db_session() as db:
        practice1 = CodingPracticeCreate(
            category=PracticeCategory.REACT_PATTERNS,
            title="React Custom Hooks",
            content="Use custom hooks to extract and reuse stateful logic between components.",
            language="typescript",
            framework="react"
        )

        practice2 = CodingPracticeCreate(
            category=PracticeCategory.DATABASE_PATTERNS,
            title="Database Connection Pooling",
            content="Always use connection pooling for database connections to improve performance.",
            language="python"
        )

        id1 = await rag.upsert_practice(db, practice1)
        id2 = await rag.upsert_practice(db, practice2)

        # Should be different IDs
        assert id1 != id2
        print("Different practices create separate entries")


@pytest.mark.asyncio
async def test_practice_metrics_update():
    """Test usage tracking and success rate."""
    rag = CodingRAGSystem()
    unique = uuid4().hex[:8]

    async with get_db_session() as db:
        practice = CodingPracticeCreate(
            category=PracticeCategory.ERROR_HANDLING,
            title=f"Graceful Error Handling {unique}",
            content=f"Always use try-except with specific exceptions. Never use bare except clauses. [{unique}]",
            language="python",
            user_id=f"test-user-metrics-{unique}"
        )

        practice_id = await rag.upsert_practice(db, practice)

        # Record successful uses
        await rag.update_practice_metrics(db, practice_id, success=True)
        await rag.update_practice_metrics(db, practice_id, success=True)
        await rag.update_practice_metrics(db, practice_id, success=False)

        # Check metrics
        result = await rag.get_practice(db, practice_id)
        assert result.usage_count == 3
        # Success rate should be approximately 2/3 = 0.667
        assert abs(result.success_rate - 0.667) < 0.01

        # Cleanup
        await rag.delete_practice(db, practice_id)
        print(f"Usage count: {result.usage_count}, Success rate: {result.success_rate:.3f}")


@pytest.mark.asyncio
async def test_category_filtering():
    """Test filtering practices by category."""
    rag = CodingRAGSystem()

    async with get_db_session() as db:
        # Create practices in different categories
        await rag.upsert_practice(db, CodingPracticeCreate(
            category=PracticeCategory.REACT_PATTERNS,
            title="React Memo Usage",
            content="Use React.memo for expensive components that render with same props.",
            language="typescript",
            framework="react"
        ))

        await rag.upsert_practice(db, CodingPracticeCreate(
            category=PracticeCategory.FASTAPI_PATTERNS,
            title="FastAPI Dependencies",
            content="Use Depends() for dependency injection in FastAPI routes.",
            language="python",
            framework="fastapi"
        ))

        # Search with category filter
        request = PracticeSearchRequest(
            query="component optimization",
            category=PracticeCategory.REACT_PATTERNS,
            top_k=10
        )

        response = await rag.retrieve(db, request)

        # All results should be React patterns
        assert all(p.category == PracticeCategory.REACT_PATTERNS for p in response.practices)
        print(f"Category filter works ({len(response.practices)} React patterns found)")


@pytest.mark.asyncio
async def test_language_filtering():
    """Test filtering practices by language."""
    rag = CodingRAGSystem()

    async with get_db_session() as db:
        await rag.upsert_practice(db, CodingPracticeCreate(
            category=PracticeCategory.TESTING,
            title="Python Pytest Fixtures",
            content="Use pytest fixtures for test setup and teardown.",
            language="python"
        ))

        await rag.upsert_practice(db, CodingPracticeCreate(
            category=PracticeCategory.TESTING,
            title="TypeScript Jest Testing",
            content="Use Jest for TypeScript testing with ts-jest preset.",
            language="typescript"
        ))

        # Search for Python only
        request = PracticeSearchRequest(
            query="testing setup",
            language="python",
            top_k=10
        )

        response = await rag.retrieve(db, request)

        # All results should be Python
        assert all(p.language == "python" for p in response.practices)
        print(f"Language filter works ({len(response.practices)} Python practices found)")


@pytest.mark.asyncio
async def test_confidence_filtering():
    """Test filtering by minimum confidence."""
    rag = CodingRAGSystem()

    async with get_db_session() as db:
        await rag.upsert_practice(db, CodingPracticeCreate(
            category=PracticeCategory.PERFORMANCE,
            title="High Confidence Tip",
            content="Always profile before optimizing for performance.",
            confidence=0.95
        ))

        await rag.upsert_practice(db, CodingPracticeCreate(
            category=PracticeCategory.PERFORMANCE,
            title="Low Confidence Tip",
            content="Consider using web workers for heavy computation.",
            confidence=0.4
        ))

        # Search with high confidence filter
        request = PracticeSearchRequest(
            query="performance optimization",
            min_confidence=0.7,
            top_k=10
        )

        response = await rag.retrieve(db, request)

        # All results should have high confidence
        assert all(p.confidence >= 0.7 for p in response.practices)
        print(f"Confidence filter works ({len(response.practices)} high-confidence practices)")


@pytest.mark.asyncio
async def test_update_practice():
    """Test updating a coding practice."""
    rag = CodingRAGSystem()

    async with get_db_session() as db:
        # Create practice
        practice = CodingPracticeCreate(
            category=PracticeCategory.SECURITY,
            title="SQL Injection Prevention",
            content="Use parameterized queries to prevent SQL injection.",
            language="python"
        )

        practice_id = await rag.upsert_practice(db, practice)

        # Update content
        updates = CodingPracticeUpdate(
            content="Use parameterized queries and ORM to prevent SQL injection attacks. Never concatenate user input into SQL strings."
        )

        success = await rag.update_practice(db, practice_id, updates)
        assert success is True

        # Verify update
        result = await rag.get_practice(db, practice_id)
        assert "ORM" in result.content
        print("Practice update works")


@pytest.mark.asyncio
async def test_delete_practice():
    """Test deleting a coding practice."""
    rag = CodingRAGSystem()

    async with get_db_session() as db:
        # Create practice
        practice = CodingPracticeCreate(
            category=PracticeCategory.GIT_WORKFLOW,
            title="Temporary Practice",
            content="This practice will be deleted.",
        )

        practice_id = await rag.upsert_practice(db, practice)

        # Delete it
        success = await rag.delete_practice(db, practice_id)
        assert success is True

        # Try to get it (should be None)
        result = await rag.get_practice(db, practice_id)
        assert result is None

        # Try to delete again (should fail)
        success = await rag.delete_practice(db, practice_id)
        assert success is False
        print("Practice deletion works")


@pytest.mark.asyncio
async def test_global_vs_user_practices():
    """Test global practices vs user-specific practices."""
    rag = CodingRAGSystem()

    async with get_db_session() as db:
        # Create global practice
        await rag.upsert_practice(db, CodingPracticeCreate(
            user_id=None,  # Global
            category=PracticeCategory.SOFTWARE_ENGINEERING,
            title="Global Best Practice",
            content="This is a global best practice available to all users.",
        ))

        # Create user-specific practice
        await rag.upsert_practice(db, CodingPracticeCreate(
            user_id="user_123",
            category=PracticeCategory.SOFTWARE_ENGINEERING,
            title="User Specific Practice",
            content="This is a user-specific best practice.",
        ))

        # User should see both when include_global=True
        request = PracticeSearchRequest(
            query="best practice",
            user_id="user_123",
            include_global=True,
            top_k=10
        )

        response = await rag.retrieve(db, request)
        assert len(response.practices) >= 2
        print(f"User sees both global and personal practices ({len(response.practices)} total)")

        # User should see only their own when include_global=False
        request_no_global = PracticeSearchRequest(
            query="best practice",
            user_id="user_123",
            include_global=False,
            top_k=10
        )

        response_no_global = await rag.retrieve(db, request_no_global)
        assert all(p.user_id == "user_123" for p in response_no_global.practices)
        print("User can filter out global practices")


@pytest.mark.asyncio
async def test_get_all_practices():
    """Test getting all practices with pagination."""
    rag = CodingRAGSystem()

    async with get_db_session() as db:
        # Create multiple practices
        for i in range(5):
            await rag.upsert_practice(db, CodingPracticeCreate(
                category=PracticeCategory.DESIGN_PATTERNS,
                title=f"Design Pattern {i}",
                content=f"Description of design pattern number {i}.",
            ))

        # Get with limit
        practices = await rag.get_all_practices(
            db,
            category=PracticeCategory.DESIGN_PATTERNS,
            limit=3
        )

        assert len(practices) == 3
        print(f"Pagination works ({len(practices)} practices returned with limit=3)")


@pytest.mark.asyncio
async def test_authorization_update():
    """Test that users can only update their own practices."""
    rag = CodingRAGSystem()

    async with get_db_session() as db:
        # Create user-specific practice
        practice = CodingPracticeCreate(
            user_id="user_owner",
            category=PracticeCategory.ARCHITECTURE,
            title="Owner's Practice",
            content="This belongs to user_owner.",
        )

        practice_id = await rag.upsert_practice(db, practice)

        # Owner can update
        success = await rag.update_practice(
            db, practice_id,
            CodingPracticeUpdate(title="Updated by Owner"),
            user_id="user_owner"
        )
        assert success is True

        # Different user cannot update
        success = await rag.update_practice(
            db, practice_id,
            CodingPracticeUpdate(title="Updated by Other"),
            user_id="user_other"
        )
        assert success is False
        print("Authorization check works for updates")


@pytest.mark.asyncio
async def test_combined_filters():
    """Test using multiple filters together."""
    rag = CodingRAGSystem()

    async with get_db_session() as db:
        # Create diverse practices
        await rag.upsert_practice(db, CodingPracticeCreate(
            category=PracticeCategory.REACT_PATTERNS,
            title="React TypeScript Pattern",
            content="Use TypeScript with React for type safety.",
            language="typescript",
            framework="react",
            confidence=0.95
        ))

        await rag.upsert_practice(db, CodingPracticeCreate(
            category=PracticeCategory.REACT_PATTERNS,
            title="Low Confidence React Pattern",
            content="Experimental React pattern.",
            language="typescript",
            framework="react",
            confidence=0.3
        ))

        await rag.upsert_practice(db, CodingPracticeCreate(
            category=PracticeCategory.FASTAPI_PATTERNS,
            title="FastAPI TypeScript Client",
            content="Generate TypeScript clients for FastAPI.",
            language="typescript",
            framework="fastapi",
            confidence=0.9
        ))

        # Search with multiple filters
        request = PracticeSearchRequest(
            query="TypeScript patterns",
            category=PracticeCategory.REACT_PATTERNS,
            language="typescript",
            framework="react",
            min_confidence=0.7,
            top_k=10
        )

        response = await rag.retrieve(db, request)

        # Should only get high-confidence React TypeScript patterns
        for p in response.practices:
            assert p.category == PracticeCategory.REACT_PATTERNS
            assert p.language == "typescript"
            assert p.framework == "react"
            assert p.confidence >= 0.7

        print(f"Combined filters work ({len(response.practices)} matches)")


@pytest.mark.asyncio
async def test_empty_search_results():
    """Test behavior when no practices match."""
    rag = CodingRAGSystem()

    async with get_db_session() as db:
        # Search for non-existent category combination
        request = PracticeSearchRequest(
            query="quantum computing patterns",
            category=PracticeCategory.CI_CD,
            language="cobol",
            min_confidence=0.99,
            top_k=5
        )

        response = await rag.retrieve(db, request)

        # Should return empty list, not error
        assert response.practices == [] or len(response.practices) == 0
        assert response.total_count >= 0
        print("Empty search results handled gracefully")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
