"""One-time backfill: encrypt plaintext device tokens in device_push_tokens.

Usage:
    cd margot-backend
    ./venv/bin/python scripts/backfill_encrypt_tokens.py [--batch-size 50] [--dry-run]

Resumable: uses cursor-based pagination on `id`. Safe to re-run (skips
already-encrypted rows by attempting Fernet decrypt first).
"""

import argparse
import asyncio
import logging
import sys

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


async def backfill(batch_size: int, dry_run: bool):
    from app.database import get_db_session
    from app.utils.token_cipher import TokenCipher
    from cryptography.fernet import InvalidToken
    from sqlalchemy import text

    cipher = TokenCipher.get_instance()
    total_processed = 0
    total_encrypted = 0
    total_skipped = 0
    last_id = None

    while True:
        async with get_db_session() as db:
            if last_id is None:
                result = await db.execute(
                    text("""
                        SELECT id, token_encrypted
                        FROM device_push_tokens
                        ORDER BY id
                        LIMIT :batch_size
                    """),
                    {"batch_size": batch_size},
                )
            else:
                result = await db.execute(
                    text("""
                        SELECT id, token_encrypted
                        FROM device_push_tokens
                        WHERE id > CAST(:last_id AS uuid)
                        ORDER BY id
                        LIMIT :batch_size
                    """),
                    {"last_id": str(last_id), "batch_size": batch_size},
                )

            rows = result.fetchall()
            if not rows:
                break

            for row in rows:
                row_id, token_value = row[0], row[1]
                last_id = row_id
                total_processed += 1

                # Check if already encrypted (Fernet tokens start with gAAAAA)
                try:
                    cipher._cipher.decrypt(token_value.encode())
                    total_skipped += 1
                    continue  # Already encrypted
                except (InvalidToken, Exception):
                    pass  # Plaintext — needs encryption

                encrypted = cipher.encrypt(token_value)

                if dry_run:
                    logger.info(f"[DRY RUN] Would encrypt token id={row_id}")
                    total_encrypted += 1
                else:
                    await db.execute(
                        text("""
                            UPDATE device_push_tokens
                            SET token_encrypted = :encrypted, updated_at = NOW()
                            WHERE id = CAST(:id AS uuid)
                        """),
                        {"id": str(row_id), "encrypted": encrypted},
                    )
                    total_encrypted += 1

        logger.info(
            f"Progress: processed={total_processed} encrypted={total_encrypted} "
            f"skipped={total_skipped}"
        )

    logger.info(
        f"Done. Total processed={total_processed} encrypted={total_encrypted} "
        f"skipped={total_skipped}"
    )

    if not dry_run and total_encrypted > 0:
        # Verification: count plaintext rows still remaining
        async with get_db_session() as db:
            result = await db.execute(
                text("""
                    SELECT COUNT(*) FROM device_push_tokens
                    WHERE token_encrypted NOT LIKE 'gAAAAA%' AND is_active = TRUE
                """)
            )
            remaining = result.scalar() or 0
            if remaining == 0:
                logger.info("Verification PASSED: all active tokens are encrypted")
            else:
                logger.warning(
                    f"Verification: {remaining} active tokens still plaintext"
                )


def main():
    parser = argparse.ArgumentParser(description="Encrypt plaintext device tokens")
    parser.add_argument("--batch-size", type=int, default=50)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    asyncio.run(backfill(args.batch_size, args.dry_run))


if __name__ == "__main__":
    main()
