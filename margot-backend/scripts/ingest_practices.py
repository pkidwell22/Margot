#!/usr/bin/env python3
"""
Best Practices Corpus Ingestion Script

Parses markdown files with YAML frontmatter from the best-practices directory
and ingests them into the coding_practices table for RAG retrieval.

Usage:
    python scripts/ingest_practices.py [--dry-run] [--clear]

Options:
    --dry-run   Parse files without database insertion
    --clear     Clear existing practices before ingestion
"""

import asyncio
import argparse
import logging
import sys
from pathlib import Path
from datetime import datetime
from typing import Optional

import yaml

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.database import get_db_session
from app.services.coding_rag import CodingRAGSystem
from app.models.coding_practice import CodingPracticeCreate, PracticeCategory

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def parse_practice_file(file_path: Path) -> Optional[CodingPracticeCreate]:
    """
    Parse markdown file with YAML frontmatter.

    Expected format:
    ---
    title: Practice Title
    category: react_patterns
    language: typescript
    framework: react
    confidence: 1.0
    ---

    # Practice content...
    """
    try:
        content = file_path.read_text(encoding='utf-8')

        # Split frontmatter and content
        parts = content.split('---\n', 2)
        if len(parts) < 3:
            logger.warning(f"Invalid format (missing frontmatter): {file_path}")
            return None

        # Parse YAML frontmatter
        frontmatter = yaml.safe_load(parts[1])
        if not frontmatter:
            logger.warning(f"Empty frontmatter: {file_path}")
            return None

        body = parts[2].strip()

        # Validate required fields
        required_fields = ['title', 'category']
        for field in required_fields:
            if field not in frontmatter:
                logger.warning(f"Missing required field '{field}': {file_path}")
                return None

        # Map category string to enum
        try:
            category = PracticeCategory(frontmatter['category'])
        except ValueError:
            logger.warning(
                f"Invalid category '{frontmatter['category']}': {file_path}. "
                f"Valid categories: {[c.value for c in PracticeCategory]}"
            )
            return None

        return CodingPracticeCreate(
            user_id=None,  # Global practice
            category=category,
            title=frontmatter['title'],
            content=body,
            language=frontmatter.get('language'),
            framework=frontmatter.get('framework'),
            confidence=frontmatter.get('confidence', 1.0),
            metadata={
                'source': 'manual_curation',
                'file': str(file_path.relative_to(file_path.parent.parent.parent)),
                'ingested_at': datetime.now().isoformat()
            }
        )

    except yaml.YAMLError as e:
        logger.error(f"YAML parsing error in {file_path}: {e}")
        return None
    except Exception as e:
        logger.error(f"Error parsing {file_path}: {e}")
        return None


async def ingest_all_practices(
    practices_dir: Path,
    dry_run: bool = False,
    clear_existing: bool = False
):
    """Ingest all practice files into database."""

    # Find all markdown files
    md_files = list(practices_dir.rglob('*.md'))

    # Exclude templates
    md_files = [f for f in md_files if '_templates' not in str(f)]

    logger.info(f"Found {len(md_files)} practice files in {practices_dir}")

    if not md_files:
        logger.warning("No practice files found!")
        return

    # Parse all files first
    practices = []
    for file_path in md_files:
        practice = parse_practice_file(file_path)
        if practice:
            practices.append((file_path, practice))
            logger.debug(f"Parsed: {practice.title}")
        else:
            logger.warning(f"Skipped: {file_path}")

    logger.info(f"Successfully parsed {len(practices)} of {len(md_files)} files")

    if dry_run:
        logger.info("\n=== DRY RUN - No database changes ===")
        for file_path, practice in practices:
            logger.info(
                f"  [{practice.category.value}] {practice.title} "
                f"(lang={practice.language}, framework={practice.framework})"
            )
        return

    # Ingest into database
    async with get_db_session() as db:
        rag = CodingRAGSystem()

        if clear_existing:
            logger.info("Clearing existing practices...")
            from sqlalchemy import text
            await db.execute(text("DELETE FROM coding_practices WHERE user_id IS NULL"))
            await db.commit()
            logger.info("Existing global practices cleared")

        ingested = 0
        updated = 0
        failed = 0

        for file_path, practice in practices:
            try:
                # Check if practice with same title exists
                from sqlalchemy import select
                from app.models.coding_practice import CodingPractice

                # Note: upsert_practice handles deduplication
                practice_id = await rag.upsert_practice(db, practice)

                logger.info(f"✓ Ingested: {practice.title} ({practice_id})")
                ingested += 1

            except Exception as e:
                logger.error(f"✗ Failed: {file_path} - {e}")
                failed += 1

        logger.info(f"\n=== Ingestion Complete ===")
        logger.info(f"  Ingested: {ingested}")
        logger.info(f"  Failed: {failed}")

        # Show summary by category
        from sqlalchemy import func, select

        result = await db.execute(
            select(
                func.unnest(func.array_agg(func.distinct(
                    func.cast(CodingPractice.category, func.text())
                ))).label('category'),
                func.count().label('count')
            )
            .where(CodingPractice.user_id.is_(None))
            .group_by('category')
        )

        logger.info("\n=== Practices by Category ===")

        # Alternative simpler query
        from sqlalchemy.orm import Session
        result = await db.execute(text("""
            SELECT category, COUNT(*) as count
            FROM coding_practices
            WHERE user_id IS NULL
            GROUP BY category
            ORDER BY count DESC
        """))

        for row in result:
            logger.info(f"  {row.category}: {row.count}")


async def main():
    parser = argparse.ArgumentParser(
        description='Ingest best practices into RAG database'
    )
    parser.add_argument(
        '--dry-run',
        action='store_true',
        help='Parse files without database insertion'
    )
    parser.add_argument(
        '--clear',
        action='store_true',
        help='Clear existing global practices before ingestion'
    )
    parser.add_argument(
        '--dir',
        type=str,
        default='best-practices',
        help='Directory containing practice files'
    )

    args = parser.parse_args()

    # Find practices directory
    script_dir = Path(__file__).parent
    backend_dir = script_dir.parent
    practices_dir = backend_dir / args.dir

    if not practices_dir.exists():
        logger.error(f"Practices directory not found: {practices_dir}")
        sys.exit(1)

    await ingest_all_practices(
        practices_dir=practices_dir,
        dry_run=args.dry_run,
        clear_existing=args.clear
    )


if __name__ == "__main__":
    asyncio.run(main())
