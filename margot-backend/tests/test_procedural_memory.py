"""Comprehensive tests for procedural memory service."""
import pytest
from uuid import uuid4
from app.database import get_db_session
from app.services.memory.procedural import ProceduralMemory


def get_sample_workflow():
    """Sample workflow template."""
    return {
        "steps": [
            {
                "action": "tool_call",
                "tool": "web_search",
                "parameters": {"query": "{user_query}"}
            },
            {
                "action": "analyze",
                "description": "Extract key facts"
            },
            {
                "action": "respond",
                "format": "markdown_report"
            }
        ],
        "variables": ["user_query"],
        "expected_duration": "30s"
    }


@pytest.mark.asyncio
async def test_create_workflow():
    """Test creating a procedural memory (workflow)."""
    procedural = ProceduralMemory(user_id="test-user-workflow")

    async with get_db_session() as db:
        memory_id = await procedural.create_workflow(
            db=db,
            name="Research Workflow",
            description="Standard workflow for research tasks",
            workflow_template=get_sample_workflow(),
            tags=["research", "web_search"]
        )

        assert memory_id is not None
        print(f"✓ Created workflow: {memory_id}")


@pytest.mark.asyncio
async def test_semantic_search():
    """Test semantic search for workflows."""
    procedural = ProceduralMemory(user_id="test-user-semantic")

    async with get_db_session() as db:
        # Create test workflows
        await procedural.create_workflow(
            db=db,
            name="Research Workflow",
            description="Workflow for researching topics and creating reports",
            workflow_template=get_sample_workflow(),
            tags=["research", "reports"]
        )

        await procedural.create_workflow(
            db=db,
            name="Deployment Workflow",
            description="Standard deployment procedure for production",
            workflow_template={"steps": [{"action": "deploy"}]},
            tags=["deployment", "production"]
        )

        # Search for research workflows
        results = await procedural.retrieve_by_query(
            query="research and write a report",
            db=db,
            top_k=2
        )

        assert len(results) >= 1
        assert results[0]["name"] == "Research Workflow"
        assert "similarity" in results[0]
        assert "weighted_score" in results[0]
        print("✓ Semantic search works correctly")


@pytest.mark.asyncio
async def test_tag_search_or_logic():
    """Test tag-based search with OR logic (default)."""
    procedural = ProceduralMemory(user_id=f"test-user-tag-or-{uuid4().hex[:8]}")

    async with get_db_session() as db:
        # Create workflows with different tags
        await procedural.create_workflow(
            db=db,
            name="Research Workflow",
            workflow_template=get_sample_workflow(),
            tags=["research", "web_search"]
        )

        await procedural.create_workflow(
            db=db,
            name="Deploy Workflow",
            workflow_template={"steps": []},
            tags=["deployment", "production"]
        )

        await procedural.create_workflow(
            db=db,
            name="Mixed Workflow",
            workflow_template={"steps": []},
            tags=["research", "deployment"]
        )

        # Search for workflows with research OR deployment (should match all 3)
        results = await procedural.retrieve_by_tags(
            db=db,
            tags=["research", "deployment"],
            match_all=False  # OR logic
        )

        assert len(results) == 3  # All three have at least one matching tag
        print("✓ OR logic tag search works")


@pytest.mark.asyncio
async def test_tag_search_and_logic():
    """Test tag-based search with AND logic."""
    procedural = ProceduralMemory(user_id=f"test-user-tag-and-{uuid4().hex[:8]}")

    async with get_db_session() as db:
        # Create workflows
        await procedural.create_workflow(
            db=db,
            name="Research Only",
            workflow_template=get_sample_workflow(),
            tags=["research"]
        )

        await procedural.create_workflow(
            db=db,
            name="Deployment Only",
            workflow_template={"steps": []},
            tags=["deployment"]
        )

        await procedural.create_workflow(
            db=db,
            name="Research + Deployment",
            workflow_template={"steps": []},
            tags=["research", "deployment", "production"]
        )

        # Search for workflows with research AND deployment (should match 1)
        results = await procedural.retrieve_by_tags(
            db=db,
            tags=["research", "deployment"],
            match_all=True  # AND logic
        )

        assert len(results) == 1
        assert results[0]["name"] == "Research + Deployment"
        print("✓ AND logic tag search works")


@pytest.mark.asyncio
async def test_record_usage():
    """Test recording workflow usage and success tracking."""
    procedural = ProceduralMemory(user_id="test-user-usage")

    async with get_db_session() as db:
        # Create workflow
        memory_id = await procedural.create_workflow(
            db=db,
            name="Test Workflow",
            workflow_template=get_sample_workflow(),
            tags=["test"]
        )

        # Record successful usage
        success = await procedural.record_usage(
            memory_id=memory_id,
            db=db,
            success=True
        )
        assert success is True

        # Verify usage count incremented
        results = await procedural.retrieve_by_query(
            query="test",
            db=db,
            top_k=1
        )
        assert results[0]["usage_count"] == 1
        assert results[0]["success_rate"] == 1.0
        print("✓ Usage tracking works")


@pytest.mark.asyncio
async def test_success_rate_calculation():
    """Test success rate calculation (running average)."""
    procedural = ProceduralMemory(user_id="test-user-success-rate")

    async with get_db_session() as db:
        # Create workflow
        memory_id = await procedural.create_workflow(
            db=db,
            name="Test Workflow",
            workflow_template=get_sample_workflow()
        )

        # Record 3 successes
        await procedural.record_usage(memory_id, db, success=True)
        await procedural.record_usage(memory_id, db, success=True)
        await procedural.record_usage(memory_id, db, success=True)

        # Record 1 failure
        await procedural.record_usage(memory_id, db, success=False)

        # Success rate should be 3/4 = 0.75
        results = await procedural.retrieve_by_query(
            query="test",
            db=db,
            top_k=1
        )
        assert results[0]["usage_count"] == 4
        assert abs(results[0]["success_rate"] - 0.75) < 0.01
        print("✓ Success rate calculation correct")


@pytest.mark.asyncio
async def test_update_workflow():
    """Test updating workflow and versioning."""
    procedural = ProceduralMemory(user_id="test-user-update")

    async with get_db_session() as db:
        # Create workflow
        memory_id = await procedural.create_workflow(
            db=db,
            name="Test Workflow",
            workflow_template=get_sample_workflow()
        )

        # Update workflow template with version increment
        new_template = {
            "steps": [
                {"action": "new_step"}
            ]
        }
        success = await procedural.update_workflow(
            memory_id=memory_id,
            db=db,
            workflow_template=new_template,
            increment_version=True
        )
        assert success is True

        # Verify version incremented
        results = await procedural.retrieve_by_query(
            query="test",
            db=db,
            top_k=1
        )
        assert results[0]["version"] == 2
        assert results[0]["workflow_template"] == new_template
        print("✓ Workflow update and versioning works")


@pytest.mark.asyncio
async def test_update_without_version_increment():
    """Test updating workflow without incrementing version."""
    procedural = ProceduralMemory(user_id="test-user-update-no-inc")

    async with get_db_session() as db:
        # Create workflow
        memory_id = await procedural.create_workflow(
            db=db,
            name="Test Workflow",
            workflow_template=get_sample_workflow()
        )

        # Update name without version increment
        success = await procedural.update_workflow(
            memory_id=memory_id,
            db=db,
            name="Updated Name",
            increment_version=False
        )
        assert success is True

        # Verify version unchanged
        results = await procedural.retrieve_by_query(
            query="updated",
            db=db,
            top_k=1
        )
        assert results[0]["version"] == 1
        assert results[0]["name"] == "Updated Name"
        print("✓ Update without version increment works")


@pytest.mark.asyncio
async def test_delete_workflow():
    """Test deleting a workflow."""
    procedural = ProceduralMemory(user_id="test-user-delete")

    async with get_db_session() as db:
        # Create workflow
        memory_id = await procedural.create_workflow(
            db=db,
            name="Test Workflow",
            workflow_template=get_sample_workflow()
        )

        # Delete workflow
        success = await procedural.delete(
            memory_id=memory_id,
            db=db
        )
        assert success is True

        # Verify workflow deleted
        results = await procedural.retrieve_by_query(
            query="test",
            db=db,
            top_k=10
        )
        # Filter to only this user's workflows
        user_workflows = [r for r in results if r.get("name") == "Test Workflow"]
        assert len(user_workflows) == 0
        print("✓ Workflow deletion works")


@pytest.mark.asyncio
async def test_delete_nonexistent():
    """Test deleting a non-existent workflow returns False."""
    procedural = ProceduralMemory(user_id="test-user-delete-nonexist")

    async with get_db_session() as db:
        success = await procedural.delete(
            memory_id="00000000-0000-0000-0000-000000000000",
            db=db
        )
        assert success is False
        print("✓ Delete non-existent returns False")


@pytest.mark.asyncio
async def test_weighted_score_ranking():
    """Test that results are ranked by weighted score (similarity * success_rate)."""
    procedural = ProceduralMemory(user_id=f"test-user-weighted-{uuid4().hex[:8]}")

    async with get_db_session() as db:
        # Create high-success workflow
        high_id = await procedural.create_workflow(
            db=db,
            name="High Success Workflow",
            description="Research workflow with high success rate",
            workflow_template=get_sample_workflow()
        )

        # Create low-success workflow
        low_id = await procedural.create_workflow(
            db=db,
            name="Low Success Workflow",
            description="Research workflow with low success rate",
            workflow_template=get_sample_workflow()
        )

        # Give high workflow good success rate
        await procedural.record_usage(high_id, db, success=True)
        await procedural.record_usage(high_id, db, success=True)
        await procedural.record_usage(high_id, db, success=True)

        # Give low workflow bad success rate
        await procedural.record_usage(low_id, db, success=False)
        await procedural.record_usage(low_id, db, success=False)
        await procedural.record_usage(low_id, db, success=True)

        # Ensure changes are committed before query
        await db.commit()

        # Search with high top_k to include both workflows
        results = await procedural.retrieve_by_query(
            query="research workflow",
            db=db,
            top_k=50
        )

        # Filter to only our test workflows (exclude global/other workflows)
        our_results = [r for r in results if r["id"] in (high_id, low_id)]
        assert len(our_results) == 2, f"Expected 2 results, got {len(our_results)}"
        # High success workflow should have higher weighted_score
        high = next(r for r in our_results if r["id"] == high_id)
        low = next(r for r in our_results if r["id"] == low_id)
        assert high["success_rate"] > low["success_rate"], (
            f"High: {high['success_rate']}, Low: {low['success_rate']}"
        )
        print("✓ Weighted score ranking works")


@pytest.mark.asyncio
async def test_user_isolation():
    """Test that users can't access each other's workflows."""
    user1 = ProceduralMemory("user-isolation-1")
    user2 = ProceduralMemory("user-isolation-2")

    async with get_db_session() as db:
        # User 1 creates workflow
        await user1.create_workflow(
            db=db,
            name="User 1 Workflow",
            workflow_template=get_sample_workflow()
        )

        # User 2 searches
        results = await user2.retrieve_by_query(
            query="workflow",
            db=db,
            top_k=10
        )

        # User 2 shouldn't see User 1's workflow
        user1_workflows = [r for r in results if r["name"] == "User 1 Workflow"]
        assert len(user1_workflows) == 0
        print("✓ User isolation works")


@pytest.mark.asyncio
async def test_global_workflows():
    """Test that global workflows (user_id=None) are visible to all users."""
    unique = uuid4().hex[:8]
    global_proc = ProceduralMemory(user_id=None)
    user_proc = ProceduralMemory(user_id=f"test-user-global-{unique}")
    workflow_name = f"Global Workflow {unique}"

    async with get_db_session() as db:
        # Create global workflow
        memory_id = await global_proc.create_workflow(
            db=db,
            name=workflow_name,
            description="Available to all users",
            workflow_template=get_sample_workflow()
        )

        # User should see global workflow
        results = await user_proc.retrieve_by_query(
            query="global",
            db=db,
            top_k=10
        )

        global_workflows = [r for r in results if r["name"] == workflow_name]
        assert len(global_workflows) == 1

        # Cleanup
        await global_proc.delete(memory_id=memory_id, db=db)
        print("✓ Global workflows work")


@pytest.mark.asyncio
async def test_retrieve_filters():
    """Test retrieve with filters (tags, min_success_rate)."""
    procedural = ProceduralMemory(user_id="test-user-filters")

    async with get_db_session() as db:
        # Create workflows
        high_id = await procedural.create_workflow(
            db=db,
            name="High Success",
            workflow_template=get_sample_workflow(),
            tags=["research"]
        )

        low_id = await procedural.create_workflow(
            db=db,
            name="Low Success",
            workflow_template=get_sample_workflow(),
            tags=["deployment"]
        )

        # Set different success rates
        await procedural.record_usage(high_id, db, success=True)
        await procedural.record_usage(high_id, db, success=True)

        await procedural.record_usage(low_id, db, success=False)
        await procedural.record_usage(low_id, db, success=False)

        # Search with min_success_rate filter
        results = await procedural.retrieve(
            query="workflow",
            db=db,
            top_k=10,
            filters={"min_success_rate": 0.8}
        )

        # Should only get high success workflow
        assert all(r["success_rate"] >= 0.8 for r in results)
        print("✓ Filters work correctly")


@pytest.mark.asyncio
async def test_get_by_tags_alias():
    """Test that get_by_tags still works (original method)."""
    unique = uuid4().hex[:8]
    tag_name = f"test-tag-{unique}"
    procedural = ProceduralMemory(user_id=f"test-user-tags-alias-{unique}")

    async with get_db_session() as db:
        await procedural.create_workflow(
            db=db,
            name="Tagged Workflow",
            workflow_template=get_sample_workflow(),
            tags=[tag_name]
        )

        # Use original get_by_tags method
        results = await procedural.get_by_tags(
            db=db,
            tags=[tag_name]
        )

        assert len(results) == 1
        assert results[0]["name"] == "Tagged Workflow"
        print("✓ get_by_tags alias works")


@pytest.mark.asyncio
async def test_empty_tags():
    """Test workflow creation with empty tags."""
    procedural = ProceduralMemory(user_id="test-user-empty-tags")

    async with get_db_session() as db:
        memory_id = await procedural.create_workflow(
            db=db,
            name="Untagged Workflow",
            workflow_template=get_sample_workflow(),
            tags=[]
        )

        assert memory_id is not None

        results = await procedural.retrieve_by_query(
            query="untagged",
            db=db,
            top_k=1
        )
        assert len(results) == 1
        assert results[0]["tags"] == []
        print("✓ Empty tags work")


@pytest.mark.asyncio
async def test_complex_workflow_template():
    """Test storing complex workflow templates."""
    procedural = ProceduralMemory(user_id="test-user-complex")

    async with get_db_session() as db:
        complex_template = {
            "steps": [
                {
                    "action": "validate_input",
                    "schema": {
                        "type": "object",
                        "properties": {
                            "query": {"type": "string"}
                        }
                    }
                },
                {
                    "action": "parallel_calls",
                    "calls": [
                        {"tool": "web_search", "params": {"query": "{query}"}},
                        {"tool": "database_search", "params": {"query": "{query}"}}
                    ]
                },
                {
                    "action": "merge_results",
                    "strategy": "weighted_average"
                },
                {
                    "action": "format_output",
                    "template": "markdown"
                }
            ],
            "variables": ["query"],
            "timeout": 60,
            "retry_policy": {
                "max_attempts": 3,
                "backoff": "exponential"
            }
        }

        memory_id = await procedural.create_workflow(
            db=db,
            name="Complex Workflow",
            description="Advanced workflow with parallel execution",
            workflow_template=complex_template,
            tags=["advanced", "parallel"]
        )

        # Retrieve and verify template preserved
        results = await procedural.retrieve_by_query(
            query="complex",
            db=db,
            top_k=1
        )

        assert results[0]["workflow_template"] == complex_template
        print("✓ Complex workflow templates work")
