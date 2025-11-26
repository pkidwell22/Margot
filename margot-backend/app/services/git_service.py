"""
Git Service for Freya Coding Agent

Provides version control capabilities for safe, reversible code modifications.
This enables Freya to:
- Create dedicated branches for each coding task
- Auto-commit after successful operations (lint passes)
- Rollback changes on request
- Track and summarize changes

Usage:
    service = GitService(project_path="/path/to/project")
    await service.start_task("fix login bug")
    # ... Freya makes changes ...
    await service.auto_commit("Fix null check")
    # ... if user says "undo" ...
    await service.undo_last_change()
    await service.finish_task()
"""

import asyncio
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

    @property
    def current_task(self) -> Optional[GitTaskContext]:
        """Get the current task context if any."""
        return self._current_task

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

    async def _has_staged_changes(self) -> bool:
        """Check if there are staged changes ready to commit."""
        stdout, _, _ = await self._run_git("diff", "--cached", "--name-only")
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
        try:
            # Stage all changes
            await self._run_git("add", "-A")

            # Check if there's anything to commit
            if not await self._has_staged_changes():
                return {
                    "success": True,
                    "message": "No changes to commit",
                    "commit_hash": None
                }

            # Commit with Freya prefix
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
                            match = re.search(r'\d+', part)
                            if match:
                                files_changed = int(match.group())
                        elif 'insertion' in part:
                            match = re.search(r'\d+', part)
                            if match:
                                insertions = int(match.group())
                        elif 'deletion' in part:
                            match = re.search(r'\d+', part)
                            if match:
                                deletions = int(match.group())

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
            # Check we have commits to undo
            count_out, _, _ = await self._run_git("rev-list", "--count", "HEAD")
            if int(count_out) <= 1:
                return {
                    "success": False,
                    "error": "Cannot undo - only one commit on this branch"
                }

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
                "success": True,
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
                "success": True,
                "diff": diff_out[:10000] if diff_out else "",  # Truncate large diffs
                "truncated": len(diff_out) > 10000 if diff_out else False,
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
                "success": True,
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

_git_services: Dict[str, GitService] = {}


def get_git_service(project_path: str) -> GitService:
    """
    Get or create GitService for a project.

    Args:
        project_path: Path to the git repository

    Returns:
        GitService instance for the project
    """
    global _git_services

    # Normalize path for consistent key
    normalized_path = str(Path(project_path).resolve())

    if normalized_path not in _git_services:
        _git_services[normalized_path] = GitService(normalized_path)

    return _git_services[normalized_path]


def clear_git_service(project_path: str) -> None:
    """Clear cached GitService for a project (useful for testing)."""
    global _git_services
    normalized_path = str(Path(project_path).resolve())
    if normalized_path in _git_services:
        del _git_services[normalized_path]


# ============================================================================
# Tool wrapper functions for MCP/CodingAgent integration
# ============================================================================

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


async def git_log(project_path: str, count: int = 10) -> Dict[str, Any]:
    """Tool: Get recent commit log."""
    service = get_git_service(project_path)
    return await service.log(count)
