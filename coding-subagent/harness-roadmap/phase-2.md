# Freya Harness Phase 2: Git Integration

## Overview

**Ticket ID**: freya-harness-002
**Priority**: HIGH
**Effort**: 2-3 days
**Dependencies**: Phase 1 (Lint-on-Save) 

## Problem Statement

Currently, when Freya modifies files:
1. Changes are written directly to disk
2. No undo capability - user must manually restore
3. No change history - can't see what was modified
4. Multiple iterations clobber previous work
5. No isolation - risky changes affect the project directly

**This creates anxiety for users and limits Freya's autonomy.**

## Solution

Implement **Git-Native Workflow** that:
1. Creates a temporary branch for each coding task
2. Auto-commits after successful operations
3. Provides rollback via `undo_last_change` tool
4. Enables diff-based editing (search-replace blocks)
5. Shows change summary before completion

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                     Task Lifecycle                               │
│                                                                  │
│  1. User: "Fix the login bug"                                   │
│     └─► GitService.start_task("fix-login-bug")                  │
│         └─► git checkout -b freya/fix-login-bug-1732567890      │
│                                                                  │
│  2. Freya reads, analyzes, writes fix                           │
│     └─► write_file() + lint passes                              │
│         └─► GitService.auto_commit("Fix: null check in login")  │
│                                                                  │
│  3. Freya writes another change                                 │
│     └─► write_file() + lint fails                               │
│         └─► No commit (lint must pass first)                    │
│                                                                  │
│  4. Freya fixes lint error                                      │
│     └─► write_file() + lint passes                              │
│         └─► GitService.auto_commit("Style: fix lint errors")    │
│                                                                  │
│  5. User: "Undo that last change"                               │
│     └─► GitService.undo_last_change()                           │
│         └─► git reset --hard HEAD~1                             │
│                                                                  │
│  6. Task complete                                               │
│     └─► GitService.finish_task()                                │
│         └─► (Optional) merge to original branch                 │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

## New Tools

### 1. `git_start_task`
Start a new coding task on a dedicated branch.

```python
def git_start_task(task_description: str) -> Dict[str, Any]:
    """
    Create a new branch for this coding task.
    
    Args:
        task_description: Short description (used in branch name)
        
    Returns:
        {
            "success": True,
            "branch_name": "freya/fix-login-bug-1732567890",
            "original_branch": "main",
            "message": "Created branch freya/fix-login-bug-1732567890"
        }
    """
```

### 2. `git_commit`
Commit current changes with a message.

```python
def git_commit(message: str) -> Dict[str, Any]:
    """
    Commit staged and unstaged changes.
    
    Args:
        message: Commit message
        
    Returns:
        {
            "success": True,
            "commit_hash": "abc123",
            "files_changed": 3,
            "insertions": 45,
            "deletions": 12
        }
    """
```

### 3. `git_undo_last_change`
Rollback the most recent commit.

```python
def git_undo_last_change() -> Dict[str, Any]:
    """
    Undo the last commit (hard reset to HEAD~1).
    
    Returns:
        {
            "success": True,
            "reverted_commit": "abc123",
            "message": "Fix: null check in login",
            "current_head": "def456"
        }
    """
```

### 4. `git_status`
Get current repository status.

```python
def git_status() -> Dict[str, Any]:
    """
    Get git status summary.
    
    Returns:
        {
            "branch": "freya/fix-login-bug-1732567890",
            "original_branch": "main",
            "commits_ahead": 3,
            "staged_files": [],
            "modified_files": ["src/login.py"],
            "untracked_files": []
        }
    """
```

### 5. `git_diff`
Show changes from a reference point.

```python
def git_diff(ref: str = "HEAD") -> Dict[str, Any]:
    """
    Show diff from reference point.
    
    Args:
        ref: Git reference (default: HEAD for unstaged changes)
        
    Returns:
        {
            "diff": "--- a/login.py\n+++ b/login.py\n...",
            "files_changed": ["src/login.py"],
            "stats": "+45 -12"
        }
    """
```

### 6. `git_finish_task`
Complete the task and optionally merge.

```python
def git_finish_task(merge: bool = False) -> Dict[str, Any]:
    """
    Finish the coding task.
    
    Args:
        merge: If True, merge branch back to original
        
    Returns:
        {
            "success": True,
            "branch_name": "freya/fix-login-bug-1732567890",
            "total_commits": 5,
            "merged": False,
            "summary": "Task complete. 5 commits on branch freya/fix-login-bug-1732567890"
        }
    """
```

## Implementation

### File: `app/services/coding_agent/git_service.py`

```python
"""
Git Service for Freya Coding Agent

Provides version control capabilities for safe, reversible code modifications.
"""

import asyncio
import os
import re
import time
from pathlib import Path
from typing import Optional, Dict, Any, List, Tuple
from dataclasses import dataclass
import logging

logger = logging.getLogger(__name__)


@dataclass
class GitTaskContext:
    """Tracks the current coding task's git context."""
    branch_name: str
    original_branch: str
    task_id: str
    started_at: float
    commit_count: int = 0


class GitService:
    """
    Git integration service for Freya.
    
    Provides:
    - Branch-based task isolation
    - Auto-commit after successful operations
    - Rollback capability
    - Change tracking and summary
    
    Usage:
        service = GitService(project_path="/path/to/project")
        await service.start_task("fix login bug")
        # ... Freya makes changes ...
        await service.auto_commit("Fix null check")
        # ... if user says "undo" ...
        await service.undo_last_change()
        await service.finish_task()
    """
    
    BRANCH_PREFIX = "freya"
    
    def __init__(self, project_path: str):
        """
        Initialize GitService for a project.
        
        Args:
            project_path: Absolute path to the git repository
        """
        self.project_path = Path(project_path)
        self._current_task: Optional[GitTaskContext] = None
        
        # Verify it's a git repo
        if not (self.project_path / ".git").exists():
            raise ValueError(f"Not a git repository: {project_path}")
    
    async def _run_git(self, *args: str) -> Tuple[str, str, int]:
        """
        Run a git command asynchronously.
        
        Returns:
            Tuple of (stdout, stderr, return_code)
        """
        cmd = ["git", "-C", str(self.project_path)] + list(args)
        logger.debug(f"[GIT] Running: {' '.join(cmd)}")
        
        process = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        
        stdout, stderr = await process.communicate()
        return (
            stdout.decode().strip(),
            stderr.decode().strip(),
            process.returncode or 0
        )
    
    async def _get_current_branch(self) -> str:
        """Get the current branch name."""
        stdout, _, _ = await self._run_git("rev-parse", "--abbrev-ref", "HEAD")
        return stdout
    
    async def _has_uncommitted_changes(self) -> bool:
        """Check if there are uncommitted changes."""
        stdout, _, _ = await self._run_git("status", "--porcelain")
        return bool(stdout.strip())
    
    async def _stash_if_needed(self) -> bool:
        """Stash uncommitted changes if any exist."""
        if await self._has_uncommitted_changes():
            logger.info("[GIT] Stashing uncommitted changes")
            await self._run_git("stash", "push", "-m", "freya-auto-stash")
            return True
        return False
    
    async def _unstash_if_needed(self, was_stashed: bool) -> None:
        """Restore stashed changes if we stashed earlier."""
        if was_stashed:
            logger.info("[GIT] Restoring stashed changes")
            await self._run_git("stash", "pop")
    
    def _sanitize_branch_name(self, description: str) -> str:
        """Convert description to valid git branch name."""
        # Replace spaces and special chars with dashes
        sanitized = re.sub(r'[^a-zA-Z0-9-]', '-', description.lower())
        # Remove consecutive dashes
        sanitized = re.sub(r'-+', '-', sanitized)
        # Trim dashes from ends
        sanitized = sanitized.strip('-')
        # Truncate to reasonable length
        sanitized = sanitized[:50]
        return sanitized
    
    # ========================================================================
    # Public API
    # ========================================================================
    
    async def start_task(self, task_description: str) -> Dict[str, Any]:
        """
        Start a new coding task on a dedicated branch.
        
        Creates a branch like: freya/fix-login-bug-1732567890
        
        Args:
            task_description: Short description of the task
            
        Returns:
            Dict with branch info and status
        """
        if self._current_task:
            return {
                "success": False,
                "error": f"Task already in progress on branch {self._current_task.branch_name}. "
                         f"Call finish_task() first."
            }
        
        try:
            # Get current branch
            original_branch = await self._get_current_branch()
            
            # Generate branch name
            sanitized = self._sanitize_branch_name(task_description)
            timestamp = int(time.time())
            branch_name = f"{self.BRANCH_PREFIX}/{sanitized}-{timestamp}"
            
            # Stash any uncommitted changes
            was_stashed = await self._stash_if_needed()
            
            # Create and checkout new branch
            stdout, stderr, code = await self._run_git("checkout", "-b", branch_name)
            
            if code != 0:
                await self._unstash_if_needed(was_stashed)
                return {
                    "success": False,
                    "error": f"Failed to create branch: {stderr}"
                }
            
            # Store task context
            self._current_task = GitTaskContext(
                branch_name=branch_name,
                original_branch=original_branch,
                task_id=f"{sanitized}-{timestamp}",
                started_at=time.time()
            )
            
            logger.info(f"[GIT] Started task on branch: {branch_name}")
            
            return {
                "success": True,
                "branch_name": branch_name,
                "original_branch": original_branch,
                "task_id": self._current_task.task_id,
                "message": f"Created branch {branch_name}. All changes will be tracked here."
            }
            
        except Exception as e:
            logger.error(f"[GIT] start_task error: {e}")
            return {
                "success": False,
                "error": str(e)
            }
    
    async def auto_commit(self, message: str) -> Dict[str, Any]:
        """
        Commit all changes with the given message.
        
        Called automatically after successful write_file + lint pass.
        
        Args:
            message: Commit message describing the change
            
        Returns:
            Dict with commit info
        """
        if not self._current_task:
            # Allow commits even without a task (for manual use)
            pass
        
        try:
            # Stage all changes
            await self._run_git("add", "-A")
            
            # Check if there's anything to commit
            if not await self._has_uncommitted_changes():
                return {
                    "success": True,
                    "message": "No changes to commit",
                    "commit_hash": None
                }
            
            # Commit
            stdout, stderr, code = await self._run_git(
                "commit", "-m", f"[Freya] {message}"
            )
            
            if code != 0:
                return {
                    "success": False,
                    "error": f"Commit failed: {stderr}"
                }
            
            # Get commit hash
            hash_out, _, _ = await self._run_git("rev-parse", "--short", "HEAD")
            
            # Get stats
            stats_out, _, _ = await self._run_git(
                "diff", "--stat", "HEAD~1", "HEAD"
            )
            
            # Parse stats (last line like: "3 files changed, 45 insertions(+), 12 deletions(-)")
            files_changed = 0
            insertions = 0
            deletions = 0
            if stats_out:
                stats_line = stats_out.strip().split('\n')[-1]
                if 'file' in stats_line:
                    parts = stats_line.split(',')
                    for part in parts:
                        if 'file' in part:
                            files_changed = int(re.search(r'\d+', part).group())
                        elif 'insertion' in part:
                            insertions = int(re.search(r'\d+', part).group())
                        elif 'deletion' in part:
                            deletions = int(re.search(r'\d+', part).group())
            
            if self._current_task:
                self._current_task.commit_count += 1
            
            logger.info(f"[GIT] Committed: {hash_out} - {message}")
            
            return {
                "success": True,
                "commit_hash": hash_out,
                "message": message,
                "files_changed": files_changed,
                "insertions": insertions,
                "deletions": deletions
            }
            
        except Exception as e:
            logger.error(f"[GIT] auto_commit error: {e}")
            return {
                "success": False,
                "error": str(e)
            }
    
    async def undo_last_change(self) -> Dict[str, Any]:
        """
        Undo the last commit (hard reset to HEAD~1).
        
        Use with caution - this discards the changes permanently.
        
        Returns:
            Dict with rollback info
        """
        try:
            # Get info about the commit we're reverting
            msg_out, _, _ = await self._run_git("log", "-1", "--pretty=%s")
            hash_out, _, _ = await self._run_git("rev-parse", "--short", "HEAD")
            
            # Perform reset
            stdout, stderr, code = await self._run_git("reset", "--hard", "HEAD~1")
            
            if code != 0:
                return {
                    "success": False,
                    "error": f"Reset failed: {stderr}"
                }
            
            # Get new HEAD
            new_hash, _, _ = await self._run_git("rev-parse", "--short", "HEAD")
            
            if self._current_task:
                self._current_task.commit_count = max(0, self._current_task.commit_count - 1)
            
            logger.info(f"[GIT] Rolled back commit: {hash_out}")
            
            return {
                "success": True,
                "reverted_commit": hash_out,
                "reverted_message": msg_out,
                "current_head": new_hash,
                "message": f"Reverted commit {hash_out}: {msg_out}"
            }
            
        except Exception as e:
            logger.error(f"[GIT] undo_last_change error: {e}")
            return {
                "success": False,
                "error": str(e)
            }
    
    async def status(self) -> Dict[str, Any]:
        """
        Get current git status summary.
        
        Returns:
            Dict with branch info, modified files, etc.
        """
        try:
            branch = await self._get_current_branch()
            
            # Get modified files
            status_out, _, _ = await self._run_git("status", "--porcelain")
            
            staged = []
            modified = []
            untracked = []
            
            for line in status_out.split('\n'):
                if not line.strip():
                    continue
                status_code = line[:2]
                filepath = line[3:]
                
                if status_code[0] in 'MADRC':
                    staged.append(filepath)
                if status_code[1] in 'MD':
                    modified.append(filepath)
                if status_code == '??':
                    untracked.append(filepath)
            
            # Count commits ahead of original branch
            commits_ahead = 0
            if self._current_task:
                count_out, _, _ = await self._run_git(
                    "rev-list", "--count",
                    f"{self._current_task.original_branch}..HEAD"
                )
                commits_ahead = int(count_out) if count_out.isdigit() else 0
            
            return {
                "branch": branch,
                "original_branch": self._current_task.original_branch if self._current_task else None,
                "task_id": self._current_task.task_id if self._current_task else None,
                "commits_ahead": commits_ahead,
                "staged_files": staged,
                "modified_files": modified,
                "untracked_files": untracked,
                "has_changes": bool(staged or modified or untracked)
            }
            
        except Exception as e:
            logger.error(f"[GIT] status error: {e}")
            return {
                "success": False,
                "error": str(e)
            }
    
    async def diff(self, ref: str = "HEAD") -> Dict[str, Any]:
        """
        Show diff from reference point.
        
        Args:
            ref: Git reference (HEAD, HEAD~1, commit hash, branch name)
            
        Returns:
            Dict with diff content and stats
        """
        try:
            # Get diff
            diff_out, _, code = await self._run_git("diff", ref)
            
            # Get stat summary
            stat_out, _, _ = await self._run_git("diff", "--stat", ref)
            
            # Get list of changed files
            files_out, _, _ = await self._run_git("diff", "--name-only", ref)
            files = [f for f in files_out.split('\n') if f.strip()]
            
            return {
                "diff": diff_out[:10000] if diff_out else "",  # Truncate large diffs
                "truncated": len(diff_out) > 10000,
                "files_changed": files,
                "file_count": len(files),
                "stats": stat_out.strip().split('\n')[-1] if stat_out else ""
            }
            
        except Exception as e:
            logger.error(f"[GIT] diff error: {e}")
            return {
                "success": False,
                "error": str(e)
            }
    
    async def finish_task(self, merge: bool = False) -> Dict[str, Any]:
        """
        Finish the current coding task.
        
        Args:
            merge: If True, merge branch back to original (default: False)
            
        Returns:
            Dict with task summary
        """
        if not self._current_task:
            return {
                "success": False,
                "error": "No task in progress"
            }
        
        try:
            task = self._current_task
            
            # Get final status
            status = await self.status()
            
            # Commit any remaining changes
            if status.get("has_changes"):
                await self.auto_commit("Final changes before task completion")
            
            result = {
                "success": True,
                "branch_name": task.branch_name,
                "original_branch": task.original_branch,
                "total_commits": task.commit_count,
                "duration_seconds": time.time() - task.started_at,
                "merged": False
            }
            
            if merge:
                # Checkout original branch
                await self._run_git("checkout", task.original_branch)
                
                # Merge task branch
                stdout, stderr, code = await self._run_git(
                    "merge", task.branch_name, "--no-ff",
                    "-m", f"Merge Freya task: {task.task_id}"
                )
                
                if code == 0:
                    result["merged"] = True
                    result["message"] = f"Task complete. Merged {task.commit_count} commits to {task.original_branch}"
                    
                    # Optionally delete the task branch
                    await self._run_git("branch", "-d", task.branch_name)
                else:
                    result["merge_error"] = stderr
                    result["message"] = f"Task complete but merge failed: {stderr}"
            else:
                result["message"] = (
                    f"Task complete. {task.commit_count} commits on branch {task.branch_name}. "
                    f"Review and merge manually when ready."
                )
            
            # Clear task context
            self._current_task = None
            
            logger.info(f"[GIT] Finished task: {task.task_id}")
            
            return result
            
        except Exception as e:
            logger.error(f"[GIT] finish_task error: {e}")
            return {
                "success": False,
                "error": str(e)
            }
    
    async def log(self, count: int = 10) -> Dict[str, Any]:
        """
        Get recent commit log.
        
        Args:
            count: Number of commits to show
            
        Returns:
            Dict with commit list
        """
        try:
            log_out, _, _ = await self._run_git(
                "log", f"-{count}",
                "--pretty=format:%h|%s|%cr|%an"
            )
            
            commits = []
            for line in log_out.split('\n'):
                if not line.strip():
                    continue
                parts = line.split('|')
                if len(parts) >= 4:
                    commits.append({
                        "hash": parts[0],
                        "message": parts[1],
                        "time_ago": parts[2],
                        "author": parts[3]
                    })
            
            return {
                "commits": commits,
                "count": len(commits)
            }
            
        except Exception as e:
            logger.error(f"[GIT] log error: {e}")
            return {
                "success": False,
                "error": str(e)
            }


# ============================================================================
# Singleton and Tool Integration
# ============================================================================

_git_service: Optional[GitService] = None


def get_git_service(project_path: str) -> GitService:
    """Get or create GitService for a project."""
    global _git_service
    
    # If project path changed, create new service
    if _git_service is None or str(_git_service.project_path) != project_path:
        _git_service = GitService(project_path)
    
    return _git_service


# Tool wrapper functions for MCP integration
async def git_start_task(project_path: str, task_description: str) -> Dict[str, Any]:
    """Tool: Start a new coding task on a dedicated branch."""
    service = get_git_service(project_path)
    return await service.start_task(task_description)


async def git_commit(project_path: str, message: str) -> Dict[str, Any]:
    """Tool: Commit current changes."""
    service = get_git_service(project_path)
    return await service.auto_commit(message)


async def git_undo_last_change(project_path: str) -> Dict[str, Any]:
    """Tool: Undo the last commit."""
    service = get_git_service(project_path)
    return await service.undo_last_change()


async def git_status(project_path: str) -> Dict[str, Any]:
    """Tool: Get git status."""
    service = get_git_service(project_path)
    return await service.status()


async def git_diff(project_path: str, ref: str = "HEAD") -> Dict[str, Any]:
    """Tool: Show diff from reference."""
    service = get_git_service(project_path)
    return await service.diff(ref)


async def git_finish_task(project_path: str, merge: bool = False) -> Dict[str, Any]:
    """Tool: Finish the current task."""
    service = get_git_service(project_path)
    return await service.finish_task(merge)
```

## System Prompt Update

Add to Freya's system prompt:

```
## Git Version Control

Your work is automatically tracked in Git for safety and reversibility.

**Task Lifecycle:**
1. When you start a coding task, a dedicated branch is created
2. After each successful file write + lint pass, changes are auto-committed
3. You can undo changes if needed
4. Task branches can be merged when complete

**Available Git Tools:**
- `git_start_task(description)`: Start a new task branch
- `git_commit(message)`: Commit current changes
- `git_undo_last_change()`: Rollback the last commit
- `git_status()`: Check current status
- `git_diff(ref)`: View changes
- `git_finish_task(merge)`: Complete the task

**Best Practices:**
1. Use descriptive commit messages
2. Commit after each logical change
3. Check status before finishing
4. Offer to merge when task is complete

**When User Says "Undo":**
1. Call `git_undo_last_change()`
2. Report what was reverted
3. Ask if they want you to try a different approach
```

## Testing

### Unit Tests: `tests/test_git_service.py`

```python
import pytest
import tempfile
import os
import subprocess
from app.services.coding_agent.git_service import GitService


@pytest.fixture
def git_repo():
    """Create a temporary git repository for testing."""
    with tempfile.TemporaryDirectory() as tmpdir:
        # Initialize git repo
        subprocess.run(["git", "init"], cwd=tmpdir, check=True)
        subprocess.run(["git", "config", "user.email", "test@test.com"], cwd=tmpdir)
        subprocess.run(["git", "config", "user.name", "Test"], cwd=tmpdir)
        
        # Create initial commit
        test_file = os.path.join(tmpdir, "test.txt")
        with open(test_file, 'w') as f:
            f.write("initial content")
        subprocess.run(["git", "add", "."], cwd=tmpdir, check=True)
        subprocess.run(["git", "commit", "-m", "Initial commit"], cwd=tmpdir, check=True)
        
        yield tmpdir


class TestGitService:
    
    @pytest.mark.asyncio
    async def test_start_task_creates_branch(self, git_repo):
        """Starting a task should create a new branch."""
        service = GitService(git_repo)
        result = await service.start_task("fix login bug")
        
        assert result["success"] is True
        assert "freya/fix-login-bug" in result["branch_name"]
        assert result["original_branch"] == "master" or result["original_branch"] == "main"
    
    @pytest.mark.asyncio
    async def test_auto_commit(self, git_repo):
        """Auto-commit should commit changes."""
        service = GitService(git_repo)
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
    async def test_undo_last_change(self, git_repo):
        """Undo should revert the last commit."""
        service = GitService(git_repo)
        await service.start_task("test task")
        
        # Make and commit a change
        test_file = os.path.join(git_repo, "to_revert.txt")
        with open(test_file, 'w') as f:
            f.write("this will be reverted")
        
        await service.auto_commit("Add file to revert")
        
        # Undo
        result = await service.undo_last_change()
        
        assert result["success"] is True
        assert not os.path.exists(test_file)  # File should be gone
    
    @pytest.mark.asyncio
    async def test_status(self, git_repo):
        """Status should return repo info."""
        service = GitService(git_repo)
        await service.start_task("test task")
        
        result = await service.status()
        
        assert "branch" in result
        assert "freya" in result["branch"]
        assert "modified_files" in result
    
    @pytest.mark.asyncio
    async def test_finish_task(self, git_repo):
        """Finish should complete the task."""
        service = GitService(git_repo)
        await service.start_task("test task")
        
        # Make a commit
        test_file = os.path.join(git_repo, "final.txt")
        with open(test_file, 'w') as f:
            f.write("final content")
        await service.auto_commit("Final change")
        
        result = await service.finish_task(merge=False)
        
        assert result["success"] is True
        assert result["total_commits"] >= 1
```

## Success Criteria

1. ✅ `GitService` class with full task lifecycle management
2. ✅ Branch creation with sanitized names
3. ✅ Auto-commit after successful operations
4. ✅ Undo/rollback capability
5. ✅ Status and diff reporting
6. ✅ Task completion with optional merge
7. ✅ Integration with `write_file` (commit after lint pass)
8. ✅ System prompt updated with Git instructions
9. ✅ Unit tests passing (5+ test cases)
10. ✅ User can say "undo" and changes revert

## Integration with Phase 1

After Phase 1 (Lint-on-Save) is complete, modify the `write_file` flow:

```python
async def write_file(path: str, content: str) -> Dict[str, Any]:
    # 1. Validate sandbox path
    validated_path = validate_sandbox_path(path)
    
    # 2. Write the file
    with open(validated_path, 'w') as f:
        f.write(content)
    
    # 3. Run lint middleware (Phase 1)
    lint_result = await lint_after_write(validated_path)
    
    # 4. If lint passes, auto-commit (Phase 2)
    if lint_result["lint_status"] == "PASSED":
        git_result = await git_commit(
            project_path,
            f"Update {Path(path).name}"
        )
        lint_result["git_commit"] = git_result.get("commit_hash")
    
    return {
        "success": True,
        "file_path": validated_path,
        **lint_result
    }
```

## Rollback Plan

If issues arise:
1. Remove Git tool registrations
2. Remove auto-commit from write_file
3. Tools revert to basic file operations

## Files to Create/Modify

| File | Action |
|------|--------|
| `app/services/coding_agent/git_service.py` | CREATE |
| `app/services/coding_agent/__init__.py` | UPDATE |
| `app/mcp/tools/coding_tools.py` | UPDATE (add Git tools) |
| `prompts/freya_coding.txt` | UPDATE (add Git docs) |
| `tests/test_git_service.py` | CREATE |

## Estimated Time

- Implementation: 1.5-2 days
- Testing: 0.5 day
- Documentation: 2-3 hours
- **Total: 2-3 days**