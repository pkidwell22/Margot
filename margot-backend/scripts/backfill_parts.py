"""One-time backfill: generate metadata.parts for historical assistant messages.

Usage:
    cd margot-backend
    ./venv/bin/python scripts/backfill_parts.py [--batch-size 100] [--dry-run] [--limit 10]

Resumable: uses (created_at, id) cursor-based pagination. Skips messages that
already have metadata.parts (idempotent). Skips synthesis messages.

Produces the same rendering semantics as the frontend's legacy fallback:
trace parts before text, no interleaving.
"""

import argparse
import asyncio
import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path

# Ensure project root is on sys.path for imports
_project_root = Path(__file__).resolve().parent.parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

# Suppress SQLAlchemy SQL echo — the engine is created with echo=settings.debug
# which is too verbose for a batch script. Must suppress before engine is created.
for _sqla_name in ("sqlalchemy", "sqlalchemy.engine", "sqlalchemy.engine.Engine"):
    logging.getLogger(_sqla_name).setLevel(logging.WARNING)
# Also suppress the app.database module's own info logs
logging.getLogger("app.database").setLevel(logging.WARNING)


async def get_summary_counts(db, text_fn, conversation_id=None):
    """Log pre-run summary counts for safety review."""
    conv_filter = ""
    params = {}
    if conversation_id:
        conv_filter = " AND conversation_id = CAST(:conv_id AS uuid)"
        params["conv_id"] = conversation_id

    # Total assistant messages
    result = await db.execute(
        text_fn(f"""
            SELECT COUNT(*) FROM messages
            WHERE role = 'assistant'{conv_filter}
        """),
        params,
    )
    total_assistant = result.scalar() or 0

    # Already has parts
    result = await db.execute(
        text_fn(f"""
            SELECT COUNT(*) FROM messages
            WHERE role = 'assistant' AND metadata ? 'parts'{conv_filter}
        """),
        params,
    )
    already_has_parts = result.scalar() or 0

    # Candidates (no parts, not synthesis)
    result = await db.execute(
        text_fn(f"""
            SELECT COUNT(*) FROM messages
            WHERE role = 'assistant'
              AND (metadata IS NULL OR NOT (metadata ? 'parts'))
              AND (metadata IS NULL OR metadata->>'type' IS DISTINCT FROM 'synthesis')
              {conv_filter}
        """),
        params,
    )
    candidates = result.scalar() or 0

    logger.info(
        "Summary: Total assistant=%d | Already has parts=%d | Candidates=%d",
        total_assistant, already_has_parts, candidates,
    )
    return candidates


async def backfill(batch_size: int, dry_run: bool, limit: int, conversation_id: str, verbose: bool):
    from app.database import get_db_session
    from scripts.lib.trace_to_parts import reconstruct_parts_from_trace
    from sqlalchemy import text

    total_processed = 0
    total_generated = 0
    total_skipped_empty = 0
    last_created_at = datetime(1970, 1, 1)
    last_id = "00000000-0000-0000-0000-000000000000"

    # Pre-run summary
    async with get_db_session() as db:
        candidate_count = await get_summary_counts(db, text, conversation_id)

    if candidate_count == 0:
        logger.info("No candidates to backfill. Done.")
        return

    if dry_run:
        logger.info("[DRY RUN] Would process up to %d candidates.", candidate_count)

    while True:
        if limit and total_processed >= limit:
            logger.info("Limit of %d reached. Stopping.", limit)
            break

        remaining = (limit - total_processed) if limit else batch_size
        effective_batch = min(batch_size, remaining)

        async with get_db_session() as db:
            # Build query with optional conversation filter
            conv_filter = ""
            params = {
                "batch_size": effective_batch,
                "last_created_at": last_created_at,
                "last_id": last_id,
            }
            if conversation_id:
                conv_filter = " AND conversation_id = CAST(:conv_id AS uuid)"
                params["conv_id"] = conversation_id

            result = await db.execute(
                text(f"""
                    SELECT id, content, metadata, created_at
                    FROM messages
                    WHERE role = 'assistant'
                      AND (metadata IS NULL OR NOT (metadata ? 'parts'))
                      AND (metadata IS NULL OR metadata->>'type' IS DISTINCT FROM 'synthesis')
                      AND (created_at, id) > (:last_created_at, CAST(:last_id AS uuid))
                      {conv_filter}
                    ORDER BY created_at, id
                    LIMIT :batch_size
                """),
                params,
            )
            rows = result.fetchall()

            if not rows:
                break

            for row in rows:
                row_id = row[0]
                content = row[1] or ""
                metadata = row[2] or {}
                created_at = row[3]

                last_id = str(row_id)
                last_created_at = created_at if isinstance(created_at, datetime) else datetime.fromisoformat(str(created_at))
                total_processed += 1

                trace = metadata.get("trace") if isinstance(metadata, dict) else None
                parts = reconstruct_parts_from_trace(trace, content)

                if not parts and not content:
                    total_skipped_empty += 1
                    if verbose:
                        logger.info("  Skipped (empty): id=%s", row_id)
                    continue

                # Even if parts is empty (no trace, no content), we still write
                # an empty array so the message is marked as processed.
                parts_json = json.dumps(parts)

                if dry_run:
                    if verbose:
                        logger.info(
                            "  [DRY RUN] Would backfill: id=%s parts=%d trace=%s",
                            row_id, len(parts), "yes" if trace else "no",
                        )
                    total_generated += 1
                else:
                    await db.execute(
                        text("""
                            UPDATE messages
                            SET metadata = jsonb_set(
                                COALESCE(metadata, '{}'::jsonb),
                                '{parts}', CAST(:parts_json AS jsonb)
                            )
                            WHERE id = CAST(:id AS uuid)
                        """),
                        {"id": str(row_id), "parts_json": parts_json},
                    )
                    total_generated += 1
                    if verbose:
                        logger.info(
                            "  Backfilled: id=%s parts=%d",
                            row_id, len(parts),
                        )

        logger.info(
            "Batch complete: processed=%d generated=%d skipped_empty=%d",
            total_processed, total_generated, total_skipped_empty,
        )

    logger.info(
        "Done. Total processed=%d generated=%d skipped_empty=%d",
        total_processed, total_generated, total_skipped_empty,
    )

    # Post-run verification
    if not dry_run and total_generated > 0:
        async with get_db_session() as db:
            # Remaining count
            conv_filter = ""
            params = {}
            if conversation_id:
                conv_filter = " AND conversation_id = CAST(:conv_id AS uuid)"
                params["conv_id"] = conversation_id

            result = await db.execute(
                text(f"""
                    SELECT COUNT(*) FROM messages
                    WHERE role = 'assistant'
                      AND (metadata IS NULL OR NOT (metadata ? 'parts'))
                      AND (metadata IS NULL OR metadata->>'type' IS DISTINCT FROM 'synthesis')
                      {conv_filter}
                """),
                params,
            )
            remaining = result.scalar() or 0

            if remaining == 0:
                logger.info("Verification PASSED: all assistant messages have metadata.parts")
            else:
                logger.warning(
                    "Verification: %d assistant messages still missing metadata.parts",
                    remaining,
                )

            # Sample check
            result = await db.execute(
                text("""
                    SELECT id, LEFT(content, 80) AS content_preview,
                           jsonb_array_length(metadata->'parts') AS part_count
                    FROM messages
                    WHERE role = 'assistant' AND metadata ? 'parts'
                    ORDER BY created_at DESC
                    LIMIT 5
                """),
            )
            samples = result.fetchall()
            if samples:
                logger.info("Sample backfilled messages:")
                for s in samples:
                    logger.info(
                        "  id=%s parts=%d preview=%s",
                        s[0], s[2] or 0, repr(s[1]),
                    )


def main():
    parser = argparse.ArgumentParser(
        description="Generate metadata.parts for historical assistant messages"
    )
    parser.add_argument("--batch-size", type=int, default=100,
                        help="Rows per cursor page (default: 100)")
    parser.add_argument("--dry-run", action="store_true",
                        help="Log what would be done without writing")
    parser.add_argument("--limit", type=int, default=0,
                        help="Process at most N messages (0 = no limit)")
    parser.add_argument("--conversation-id", type=str, default=None,
                        help="Limit to a single conversation UUID")
    parser.add_argument("--verbose", action="store_true",
                        help="Log each processed message ID (default: batch summaries)")
    args = parser.parse_args()

    asyncio.run(backfill(
        batch_size=args.batch_size,
        dry_run=args.dry_run,
        limit=args.limit,
        conversation_id=args.conversation_id,
        verbose=args.verbose,
    ))


if __name__ == "__main__":
    main()
