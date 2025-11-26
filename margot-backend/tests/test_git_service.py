"""
Tests for the Git Service.

Tests cover:
- Branch creation and task lifecycle
- Auto-commit functionality
- Undo/rollback capability
- Status and diff operations
- Error handling and edge cases
"""

import pytest
import tempfile
import os
import subprocess
from pathlib import Path

from app.services.git_service import (
    GitService,
    GitTaskContext,
    get_git_service,
    clear_git_service,
    git_start_task,
    git_commit,
    git_undo_last_change,
    git_status,
    git_diff,
    git_finish_task,
    git_log
)


@pytest.fixture
def git_repo():
    """Create a temporary git repository for testing."""
    with tempfile.TemporaryDirectory() as tmpdir:
        # Initialize git repo
        subprocess.run(["git", "init"], cwd=tmpdir, check=True, capture_output=True)
        subprocess.run(
            ["git", "config", "user.email", "test@test.com"],
            cwd=tmpdir, check=True, capture_output=True
        )
        subprocess.run(
            ["git", "config", "user.name", "Test User"],
            cwd=tmpdir, check=True, capture_output=True
        )

        # Create initial commit (git requires at least one commit for many operations)
        test_file = os.path.join(tmpdir, "initial.txt")
        with open(test_file, 'w') as f:
            f.write("initial content")
        subprocess.run(["git", "add", "."], cwd=tmpdir, check=True, capture_output=True)
        subprocess.run(
            ["git", "commit", "-m", "Initial commit"],
            cwd=tmpdir, check=True, capture_output=True
        )

        yield tmpdir

        # Clean up cached service
        clear_git_service(tmpdir)


@pytest.fixture
def service(git_repo):
    """Create a GitService instance for the test repository."""
    return GitService(git_repo)


class TestGitService:
    """Test cases for GitService class."""

    @pytest.mark.asyncio
    async def test_start_task_creates_branch(self, service, git_repo):
        """Starting a task should create a new branch."""
        result = await service.start_task("fix login bug")

        assert result["success"] is True
        assert "freya/fix-login-bug" in result["branch_name"]
        assert result["original_branch"] in ["master", "main"]
        assert "task_id" in result

        # Verify branch exists
        process = subprocess.run(
            ["git", "branch", "--list", result["branch_name"]],
            cwd=git_repo, capture_output=True, text=True
        )
        assert result["branch_name"] in process.stdout

    @pytest.mark.asyncio
    async def test_start_task_prevents_duplicate(self, service):
        """Cannot start a new task when one is in progress."""
        await service.start_task("first task")

        result = await service.start_task("second task")

        assert result["success"] is False
        assert "already in progress" in result["error"]

    @pytest.mark.asyncio
    async def test_auto_commit(self, service, git_repo):
        """Auto-commit should commit changes."""
        await service.start_task("test task")

        # Make a change
        test_file = os.path.join(git_repo, "new_file.txt")
        with open(test_file, 'w') as f:
            f.write("new content")

        result = await service.auto_commit("Add new file")

        assert result["success"] is True
        assert result["commit_hash"] is not None
        assert result["files_changed"] >= 1

    @pytest.mark.asyncio
    async def test_auto_commit_no_changes(self, service):
        """Auto-commit with no changes should succeed but not create commit."""
        await service.start_task("test task")

        result = await service.auto_commit("Empty commit")

        assert result["success"] is True
        assert result["commit_hash"] is None
        assert "No changes" in result["message"]

    @pytest.mark.asyncio
    async def test_undo_last_change(self, service, git_repo):
        """Undo should revert the last commit."""
        await service.start_task("test task")

        # Make and commit a change
        test_file = os.path.join(git_repo, "to_revert.txt")
        with open(test_file, 'w') as f:
            f.write("this will be reverted")

        await service.auto_commit("Add file to revert")
        assert os.path.exists(test_file)

        # Undo
        result = await service.undo_last_change()

        assert result["success"] is True
        assert result["reverted_commit"] is not None
        assert not os.path.exists(test_file)  # File should be gone

    @pytest.mark.asyncio
    async def test_undo_prevents_removing_only_commit(self, service, git_repo):
        """Cannot undo if it would remove the only commit."""
        # Note: The fixture creates an initial commit, so we need a task branch
        # with only one commit to test this properly
        await service.start_task("test task")

        # Try to undo without making any commits on the task branch
        # This should fail because the initial commit is the only one
        result = await service.undo_last_change()

        assert result["success"] is False
        assert "Cannot undo" in result["error"]

    @pytest.mark.asyncio
    async def test_status(self, service, git_repo):
        """Status should return repo info."""
        await service.start_task("test task")

        result = await service.status()

        assert result["success"] is True
        assert "branch" in result
        assert "freya" in result["branch"]
        assert "modified_files" in result
        assert "staged_files" in result
        assert "untracked_files" in result

    @pytest.mark.asyncio
    async def test_status_tracks_modified_files(self, service, git_repo):
        """Status should track modified and untracked files."""
        await service.start_task("test task")

        # Create an untracked file
        untracked_file = os.path.join(git_repo, "untracked.txt")
        with open(untracked_file, 'w') as f:
            f.write("untracked content")

        result = await service.status()

        assert result["success"] is True
        assert "untracked.txt" in result["untracked_files"]
        assert result["has_changes"] is True

    @pytest.mark.asyncio
    async def test_diff(self, service, git_repo):
        """Diff should show changes."""
        await service.start_task("test task")

        # Make a change
        test_file = os.path.join(git_repo, "diff_test.txt")
        with open(test_file, 'w') as f:
            f.write("some content")

        result = await service.diff()

        assert result["success"] is True
        assert "diff" in result
        assert "files_changed" in result

    @pytest.mark.asyncio
    async def test_finish_task(self, service, git_repo):
        """Finish should complete the task."""
        await service.start_task("test task")

        # Make a commit
        test_file = os.path.join(git_repo, "final.txt")
        with open(test_file, 'w') as f:
            f.write("final content")
        await service.auto_commit("Final change")

        result = await service.finish_task(merge=False)

        assert result["success"] is True
        assert result["total_commits"] >= 1
        assert result["merged"] is False

    @pytest.mark.asyncio
    async def test_finish_task_with_merge(self, service, git_repo):
        """Finish with merge should merge back to original branch."""
        await service.start_task("test task")

        # Make a commit
        test_file = os.path.join(git_repo, "merged.txt")
        with open(test_file, 'w') as f:
            f.write("merged content")
        await service.auto_commit("Merge test change")

        result = await service.finish_task(merge=True)

        assert result["success"] is True
        assert result["merged"] is True

    @pytest.mark.asyncio
    async def test_finish_task_no_task(self, service):
        """Finish should fail if no task in progress."""
        result = await service.finish_task()

        assert result["success"] is False
        assert "No task in progress" in result["error"]

    @pytest.mark.asyncio
    async def test_log(self, service, git_repo):
        """Log should return recent commits."""
        await service.start_task("test task")

        # Make some commits
        for i in range(3):
            test_file = os.path.join(git_repo, f"file_{i}.txt")
            with open(test_file, 'w') as f:
                f.write(f"content {i}")
            await service.auto_commit(f"Commit {i}")

        result = await service.log(count=5)

        assert result["success"] is True
        assert len(result["commits"]) >= 3
        assert result["commits"][0]["message"].startswith("[Freya]")


class TestGitTaskContext:
    """Test GitTaskContext dataclass."""

    def test_task_context_creation(self):
        """Task context should store branch info."""
        context = GitTaskContext(
            branch_name="freya/test-task-12345",
            original_branch="main",
            task_id="test-task-12345",
            started_at=1234567890.0
        )

        assert context.branch_name == "freya/test-task-12345"
        assert context.original_branch == "main"
        assert context.commit_count == 0

    def test_task_context_commit_count(self):
        """Commit count should be mutable."""
        context = GitTaskContext(
            branch_name="freya/test",
            original_branch="main",
            task_id="test",
            started_at=0.0
        )

        context.commit_count += 1
        assert context.commit_count == 1


class TestBranchNameSanitization:
    """Test branch name sanitization."""

    def test_sanitize_simple_name(self):
        """Simple names should be preserved."""
        service = GitService.__new__(GitService)
        service.project_path = Path("/tmp")

        result = service._sanitize_branch_name("fix login bug")
        assert result == "fix-login-bug"

    def test_sanitize_special_characters(self):
        """Special characters should be replaced."""
        service = GitService.__new__(GitService)
        service.project_path = Path("/tmp")

        result = service._sanitize_branch_name("Fix: the user's $100 bug!")
        assert result == "fix-the-user-s-100-bug"

    def test_sanitize_long_name(self):
        """Long names should be truncated."""
        service = GitService.__new__(GitService)
        service.project_path = Path("/tmp")

        long_name = "a" * 100
        result = service._sanitize_branch_name(long_name)
        assert len(result) <= 50


class TestGitServiceSingleton:
    """Test GitService singleton behavior."""

    def test_get_git_service_returns_same_instance(self, git_repo):
        """get_git_service should return cached instance for same path."""
        clear_git_service(git_repo)

        service1 = get_git_service(git_repo)
        service2 = get_git_service(git_repo)

        assert service1 is service2

    def test_get_git_service_different_paths(self, git_repo):
        """get_git_service should return different instances for different paths."""
        # Create another git repo
        with tempfile.TemporaryDirectory() as tmpdir2:
            subprocess.run(["git", "init"], cwd=tmpdir2, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.email", "test@test.com"], cwd=tmpdir2, capture_output=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=tmpdir2, capture_output=True)
            # Create initial commit
            test_file = os.path.join(tmpdir2, "init.txt")
            with open(test_file, 'w') as f:
                f.write("init")
            subprocess.run(["git", "add", "."], cwd=tmpdir2, capture_output=True)
            subprocess.run(["git", "commit", "-m", "init"], cwd=tmpdir2, capture_output=True)

            clear_git_service(git_repo)
            clear_git_service(tmpdir2)

            service1 = get_git_service(git_repo)
            service2 = get_git_service(tmpdir2)

            assert service1 is not service2

            clear_git_service(tmpdir2)


class TestToolWrappers:
    """Test the tool wrapper functions."""

    @pytest.mark.asyncio
    async def test_git_start_task_wrapper(self, git_repo):
        """git_start_task wrapper should work."""
        clear_git_service(git_repo)

        result = await git_start_task(git_repo, "wrapper test")

        assert result["success"] is True
        assert "freya/wrapper-test" in result["branch_name"]

        clear_git_service(git_repo)

    @pytest.mark.asyncio
    async def test_git_commit_wrapper(self, git_repo):
        """git_commit wrapper should work."""
        clear_git_service(git_repo)

        await git_start_task(git_repo, "commit test")

        # Create a file
        test_file = os.path.join(git_repo, "wrapper_file.txt")
        with open(test_file, 'w') as f:
            f.write("wrapper content")

        result = await git_commit(git_repo, "Wrapper commit")

        assert result["success"] is True
        assert result["commit_hash"] is not None

        clear_git_service(git_repo)

    @pytest.mark.asyncio
    async def test_git_status_wrapper(self, git_repo):
        """git_status wrapper should work."""
        clear_git_service(git_repo)

        result = await git_status(git_repo)

        assert result["success"] is True
        assert "branch" in result

        clear_git_service(git_repo)


class TestErrorHandling:
    """Test error handling scenarios."""

    def test_non_git_repo_raises_error(self):
        """Creating service for non-git directory should raise error."""
        with tempfile.TemporaryDirectory() as tmpdir:
            with pytest.raises(ValueError) as exc_info:
                GitService(tmpdir)

            assert "Not a git repository" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_multiple_commits_can_be_undone_sequentially(self, service, git_repo):
        """Multiple commits can be undone one at a time."""
        await service.start_task("multi-undo test")

        # Make multiple commits
        files = []
        for i in range(3):
            test_file = os.path.join(git_repo, f"undo_test_{i}.txt")
            files.append(test_file)
            with open(test_file, 'w') as f:
                f.write(f"content {i}")
            await service.auto_commit(f"Commit {i}")

        # Verify all files exist
        assert all(os.path.exists(f) for f in files)

        # Undo one at a time
        for i in range(2, -1, -1):
            result = await service.undo_last_change()
            assert result["success"] is True
            assert not os.path.exists(files[i])
