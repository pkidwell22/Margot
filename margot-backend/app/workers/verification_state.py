"""Structured extraction of verification counters from executor checkpoint.

Replaces the ~90-line manual dict extraction in task_executor._execute_task
with a single from_checkpoint() call.  All fields are typed and defaulted.
"""

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class VerificationState:
    """All verification counters extracted from checkpoint['sheet_write_verification']."""

    # Spreadsheet
    total_writes: int = 0
    verified_writes: int = 0
    pending_writes: int = 0
    read_calls: int = 0
    rows_written: int = 0

    # Docs (GDU-005)
    total_docs_writes: int = 0
    verified_docs_writes: int = 0
    pending_docs_writes: int = 0

    # Slides (GDU-005)
    total_slides_writes: int = 0
    verified_slides_writes: int = 0
    pending_slides_writes: int = 0

    # URL / PageSpeed
    analyzed_url_count: int = 0

    # Files
    pending_file_paths: list = field(default_factory=list)
    written_file_paths: set = field(default_factory=set)
    total_file_writes: int = 0
    verified_file_writes: int = 0
    file_read_calls: int = 0
    file_read_size_by_path: dict = field(default_factory=dict)
    file_write_size_by_path: dict = field(default_factory=dict)
    file_write_mode_by_path: dict = field(default_factory=dict)

    # Email
    email_send_calls: int = 0
    email_draft_calls: int = 0
    sent_email_recipients: list = field(default_factory=list)
    draft_email_recipients: list = field(default_factory=list)
    email_body_placeholder_hit: bool = False

    # Tool calls
    successful_tool_calls: int = 0

    # Self-reported
    self_verified_false_seen: bool = False

    @classmethod
    def from_checkpoint(
        cls,
        checkpoint: dict,
        slice_result: Optional[dict] = None,
        normalize_path=None,
    ) -> "VerificationState":
        """Extract verification state from checkpoint dict.

        Args:
            checkpoint: The full checkpoint dict (state["checkpoint"]).
            slice_result: The slice result dict (for fallback successful_tool_calls).
            normalize_path: Optional callable to normalize file paths
                            (TaskExecutor._normalize_file_path).
        """
        vs = checkpoint.get("sheet_write_verification") or {}
        norm = normalize_path or (lambda x: x)

        pending_file_paths = [
            norm(path)
            for path in vs.get("pending_file_paths", [])
            if norm(path)
        ]
        written_file_paths = {
            norm(path)
            for path in vs.get("written_file_paths", [])
            if norm(path)
        }

        fallback_tool_calls = (
            (slice_result or {}).get("tool_calls", 0)
        )

        return cls(
            # Spreadsheet
            total_writes=int(vs.get("total_writes", 0)),
            verified_writes=int(vs.get("verified_writes", 0)),
            pending_writes=int(vs.get("pending_writes", 0)),
            read_calls=int(vs.get("read_calls", 0)),
            rows_written=int(vs.get("rows_written", 0)),
            # Docs
            total_docs_writes=int(vs.get("total_docs_writes", 0)),
            verified_docs_writes=int(vs.get("verified_docs_writes", 0)),
            pending_docs_writes=int(vs.get("pending_docs_writes", 0)),
            # Slides
            total_slides_writes=int(vs.get("total_slides_writes", 0)),
            verified_slides_writes=int(vs.get("verified_slides_writes", 0)),
            pending_slides_writes=int(vs.get("pending_slides_writes", 0)),
            # URL
            analyzed_url_count=int(vs.get("analyzed_url_count", 0)),
            # Files
            pending_file_paths=pending_file_paths,
            written_file_paths=written_file_paths,
            total_file_writes=int(vs.get("total_file_writes", 0)),
            verified_file_writes=int(vs.get("verified_file_writes", 0)),
            file_read_calls=int(vs.get("file_read_calls", 0)),
            file_read_size_by_path={
                str(path): int(size)
                for path, size in (vs.get("file_read_size_by_path") or {}).items()
                if isinstance(path, str)
            },
            file_write_size_by_path={
                str(path): int(size)
                for path, size in (vs.get("file_write_size_by_path") or {}).items()
                if isinstance(path, str)
            },
            file_write_mode_by_path={
                str(path): str(mode).strip().lower()
                for path, mode in (vs.get("file_write_mode_by_path") or {}).items()
                if isinstance(path, str)
            },
            # Email
            email_send_calls=int(vs.get("email_send_calls", 0)),
            email_draft_calls=int(vs.get("email_draft_calls", 0)),
            sent_email_recipients=[
                str(r).strip().lower()
                for r in vs.get("sent_email_recipients", [])
                if isinstance(r, str) and str(r).strip()
            ],
            draft_email_recipients=[
                str(r).strip().lower()
                for r in vs.get("draft_email_recipients", [])
                if isinstance(r, str) and str(r).strip()
            ],
            email_body_placeholder_hit=bool(
                vs.get("email_body_placeholder_hit", False)
            ),
            # Tool calls
            successful_tool_calls=int(
                vs.get("successful_tool_calls", fallback_tool_calls)
            ),
            # Self-reported
            self_verified_false_seen=bool(
                vs.get("self_verified_false_seen", False)
            ),
        )

    @property
    def any_workspace_writes(self) -> bool:
        return (
            self.total_writes > 0
            or self.total_docs_writes > 0
            or self.total_slides_writes > 0
        )
