"""
Tests for Skills API Router
"""

import pytest
import tempfile
from pathlib import Path
from unittest.mock import patch, MagicMock
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers.skills import router
from app.services.skills_manager import SkillsManager


# Create a test app
app = FastAPI()
app.include_router(router)


@pytest.fixture
def temp_skills_dir():
    """Create a temporary skills directory."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


@pytest.fixture
def skills_manager_with_skill(temp_skills_dir):
    """Create a skills manager with a test skill."""
    # Create a test skill
    skill_dir = temp_skills_dir / "test-skill"
    skill_dir.mkdir()
    (skill_dir / "SKILL.md").write_text("""---
name: test-skill
description: A test skill for API testing
---

# Test Skill

This is test content.
""")

    manager = SkillsManager(temp_skills_dir)
    manager.discover_skills()
    return manager


@pytest.fixture
def client_with_manager(skills_manager_with_skill):
    """Create a test client with mocked skills manager."""
    with patch('app.routers.skills.get_skills_manager') as mock_get:
        mock_get.return_value = skills_manager_with_skill
        with patch('app.routers.skills.refresh_skills') as mock_refresh:
            mock_refresh.return_value = skills_manager_with_skill.skills
            client = TestClient(app)
            yield client


class TestListSkills:
    def test_list_skills_returns_list(self, client_with_manager):
        response = client_with_manager.get("/skills")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        assert len(data) >= 1

    def test_list_skills_contains_test_skill(self, client_with_manager):
        response = client_with_manager.get("/skills")
        data = response.json()
        names = [s["name"] for s in data]
        assert "test-skill" in names

    def test_list_skills_has_required_fields(self, client_with_manager):
        response = client_with_manager.get("/skills")
        data = response.json()
        skill = data[0]
        assert "name" in skill
        assert "description" in skill
        assert "path" in skill


class TestGetSkill:
    def test_get_existing_skill(self, client_with_manager):
        response = client_with_manager.get("/skills/test-skill")
        assert response.status_code == 200
        data = response.json()
        assert data["name"] == "test-skill"
        assert "content" in data

    def test_get_nonexistent_skill(self, client_with_manager):
        response = client_with_manager.get("/skills/nonexistent")
        assert response.status_code == 404

    def test_get_skill_includes_content(self, client_with_manager):
        response = client_with_manager.get("/skills/test-skill")
        data = response.json()
        assert "Test Skill" in data["content"]


class TestGetSkillRaw:
    def test_get_raw_content(self, client_with_manager):
        response = client_with_manager.get("/skills/test-skill/raw")
        assert response.status_code == 200
        data = response.json()
        assert "content" in data
        assert "---" in data["content"]  # Has frontmatter
        assert "name: test-skill" in data["content"]

    def test_get_raw_nonexistent(self, client_with_manager):
        response = client_with_manager.get("/skills/nonexistent/raw")
        assert response.status_code == 404


class TestUpdateSkill:
    def test_update_skill_success(self, client_with_manager, skills_manager_with_skill):
        new_content = """---
name: test-skill
description: Updated description
---

# Updated Content

New instructions here.
"""
        response = client_with_manager.put(
            "/skills/test-skill",
            json={"content": new_content}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True

    def test_update_nonexistent_skill(self, client_with_manager):
        response = client_with_manager.put(
            "/skills/nonexistent",
            json={"content": "---\nname: nonexistent\n---\n"}
        )
        assert response.status_code == 404

    def test_update_skill_invalid_frontmatter(self, client_with_manager):
        response = client_with_manager.put(
            "/skills/test-skill",
            json={"content": "No frontmatter here"}
        )
        assert response.status_code == 400
        assert "frontmatter" in response.json()["detail"].lower()

    def test_update_skill_name_mismatch(self, client_with_manager):
        response = client_with_manager.put(
            "/skills/test-skill",
            json={"content": "---\nname: wrong-name\ndescription: test\n---\n"}
        )
        assert response.status_code == 400
        assert "name" in response.json()["detail"].lower()


class TestCreateSkill:
    def test_create_skill_success(self, temp_skills_dir):
        manager = SkillsManager(temp_skills_dir)
        manager.discover_skills()

        with patch('app.routers.skills.get_skills_manager') as mock_get:
            mock_get.return_value = manager
            client = TestClient(app)

            response = client.post("/skills", json={
                "name": "new-skill",
                "description": "A brand new skill",
                "content": "Some instructions"
            })

            assert response.status_code == 201
            data = response.json()
            assert data["success"] is True
            assert data["skill_name"] == "new-skill"

            # Verify skill was created
            assert (temp_skills_dir / "new-skill" / "SKILL.md").exists()

    def test_create_skill_already_exists(self, client_with_manager):
        response = client_with_manager.post("/skills", json={
            "name": "test-skill",
            "description": "Duplicate",
            "content": ""
        })
        assert response.status_code == 409

    def test_create_skill_invalid_name(self, temp_skills_dir):
        manager = SkillsManager(temp_skills_dir)
        manager.discover_skills()

        with patch('app.routers.skills.get_skills_manager') as mock_get:
            mock_get.return_value = manager
            client = TestClient(app)

            response = client.post("/skills", json={
                "name": "Invalid Name",
                "description": "Bad name",
                "content": ""
            })
            assert response.status_code == 422  # Validation error


class TestDeleteSkill:
    def test_delete_skill_success(self, temp_skills_dir):
        # Create a skill to delete
        skill_dir = temp_skills_dir / "deletable-skill"
        skill_dir.mkdir()
        (skill_dir / "SKILL.md").write_text("""---
name: deletable-skill
description: Will be deleted
---

# Content
""")

        manager = SkillsManager(temp_skills_dir)
        manager.discover_skills()

        with patch('app.routers.skills.get_skills_manager') as mock_get:
            mock_get.return_value = manager
            client = TestClient(app)

            response = client.delete("/skills/deletable-skill")
            assert response.status_code == 200
            data = response.json()
            assert data["success"] is True

            # Verify deleted
            assert not skill_dir.exists()

    def test_delete_nonexistent_skill(self, client_with_manager):
        response = client_with_manager.delete("/skills/nonexistent")
        assert response.status_code == 404


class TestRefreshSkills:
    def test_refresh_returns_skill_list(self, client_with_manager):
        response = client_with_manager.post("/skills/refresh")
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert "skills_count" in data
        assert "skill_names" in data
        assert isinstance(data["skill_names"], list)


class TestSkillSummaryModel:
    def test_skill_summary_fields(self, client_with_manager):
        response = client_with_manager.get("/skills")
        skill = response.json()[0]

        # Check all expected fields
        assert "name" in skill
        assert "description" in skill
        assert "path" in skill
        assert "has_scripts" in skill
        assert "has_references" in skill


class TestSkillDetailModel:
    def test_skill_detail_fields(self, client_with_manager):
        response = client_with_manager.get("/skills/test-skill")
        skill = response.json()

        # Check all expected fields
        assert "name" in skill
        assert "description" in skill
        assert "path" in skill
        assert "content" in skill
        assert "has_scripts" in skill
        assert "has_references" in skill
        assert "scripts" in skill
        assert "references" in skill


class TestIncludeResources:
    def test_get_skill_with_resources(self, temp_skills_dir):
        # Create skill with scripts and references
        skill_dir = temp_skills_dir / "resource-skill"
        skill_dir.mkdir()
        (skill_dir / "scripts").mkdir()
        (skill_dir / "references").mkdir()

        (skill_dir / "SKILL.md").write_text("""---
name: resource-skill
description: Has resources
---

# Content
""")
        (skill_dir / "scripts" / "helper.py").write_text("print('hello')")
        (skill_dir / "references" / "docs.md").write_text("# Docs")

        manager = SkillsManager(temp_skills_dir)
        manager.discover_skills()

        with patch('app.routers.skills.get_skills_manager') as mock_get:
            mock_get.return_value = manager
            client = TestClient(app)

            # Without resources
            response = client.get("/skills/resource-skill")
            data = response.json()
            assert data["scripts"] == {}
            assert data["references"] == {}

            # With resources
            response = client.get("/skills/resource-skill?include_resources=true")
            data = response.json()
            assert "helper.py" in data["scripts"]
            assert "docs.md" in data["references"]
