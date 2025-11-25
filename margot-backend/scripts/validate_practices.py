#!/usr/bin/env python3
"""
Best Practices Validation Script

Validates that the RAG system is working correctly with the ingested practices.
Runs test queries and verifies that relevant results are returned.

Usage:
    python scripts/validate_practices.py [--verbose]
"""

import asyncio
import argparse
import logging
import sys
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.database import get_db_session
from app.services.coding_rag import CodingRAGSystem
from app.models.coding_practice import PracticeSearchRequest, PracticeCategory

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


# Test queries with expected categories
TEST_QUERIES = [
    {
        "query": "React custom hooks for data fetching",
        "expected_category": PracticeCategory.REACT_PATTERNS,
        "expected_language": "typescript",
    },
    {
        "query": "FastAPI async database operations",
        "expected_category": PracticeCategory.ASYNC_PATTERNS,
        "expected_language": "python",
    },
    {
        "query": "pytest unit testing patterns",
        "expected_category": PracticeCategory.TESTING,
        "expected_language": "python",
    },
    {
        "query": "SQL injection prevention",
        "expected_category": PracticeCategory.SECURITY,
        "expected_language": "python",
    },
    {
        "query": "Tailwind CSS component patterns",
        "expected_category": PracticeCategory.TAILWIND_DESIGN,
        "expected_language": "typescript",
    },
    {
        "query": "Pydantic model validation",
        "expected_category": PracticeCategory.FASTAPI_PATTERNS,
        "expected_language": "python",
    },
    {
        "query": "PostgreSQL query optimization",
        "expected_category": PracticeCategory.DATABASE_PATTERNS,
        "expected_language": "sql",
    },
    {
        "query": "JWT authentication tokens",
        "expected_category": PracticeCategory.SECURITY,
        "expected_language": "python",
    },
    {
        "query": "React error boundaries",
        "expected_category": PracticeCategory.REACT_PATTERNS,
        "expected_language": "typescript",
    },
    {
        "query": "asyncpg connection pooling",
        "expected_category": PracticeCategory.DATABASE_PATTERNS,
        "expected_language": "python",
    },
]


async def validate_rag_system(verbose: bool = False):
    """Validate that RAG system returns relevant results."""

    async with get_db_session() as db:
        rag = CodingRAGSystem()

        # First, check total practices count
        from sqlalchemy import text
        result = await db.execute(text("""
            SELECT COUNT(*) as total,
                   COUNT(*) FILTER (WHERE user_id IS NULL) as global_count
            FROM coding_practices
        """))
        row = result.one()
        logger.info(f"Total practices: {row.total} (global: {row.global_count})")

        if row.total == 0:
            logger.error("No practices found! Run ingest_practices.py first.")
            return False

        # Run test queries
        passed = 0
        failed = 0

        for test in TEST_QUERIES:
            query = test["query"]
            expected_cat = test["expected_category"]
            expected_lang = test.get("expected_language")

            try:
                request = PracticeSearchRequest(
                    query=query,
                    top_k=3,
                    min_similarity=0.3,
                )

                response = await rag.retrieve(db, request)

                if not response.practices:
                    logger.warning(f"✗ No results: '{query}'")
                    failed += 1
                    continue

                top_result = response.practices[0]

                # Check if result is relevant
                is_relevant = (
                    top_result.category == expected_cat or
                    top_result.similarity >= 0.5
                )

                if is_relevant:
                    logger.info(f"✓ Query: '{query}'")
                    if verbose:
                        logger.info(f"  → Top result: {top_result.title}")
                        logger.info(f"  → Category: {top_result.category.value}")
                        logger.info(f"  → Similarity: {top_result.similarity:.3f}")
                    passed += 1
                else:
                    logger.warning(
                        f"✗ Unexpected result for '{query}': "
                        f"got {top_result.category.value}, "
                        f"expected {expected_cat.value}"
                    )
                    failed += 1

            except Exception as e:
                logger.error(f"✗ Error for '{query}': {e}")
                failed += 1

        logger.info(f"\n=== Validation Results ===")
        logger.info(f"  Passed: {passed}/{len(TEST_QUERIES)}")
        logger.info(f"  Failed: {failed}/{len(TEST_QUERIES)}")

        # Additional checks
        logger.info(f"\n=== Category Coverage ===")
        result = await db.execute(text("""
            SELECT category, COUNT(*) as count
            FROM coding_practices
            WHERE user_id IS NULL
            GROUP BY category
            ORDER BY count DESC
        """))

        categories_found = set()
        for row in result:
            categories_found.add(row.category)
            logger.info(f"  {row.category}: {row.count} practices")

        # Check for missing categories
        all_categories = {c.value for c in PracticeCategory}
        missing = all_categories - categories_found

        if missing:
            logger.warning(f"\n⚠ Missing categories: {missing}")

        success = passed == len(TEST_QUERIES)
        if success:
            logger.info("\n✓ All validation tests passed!")
        else:
            logger.warning(f"\n⚠ {failed} tests failed")

        return success


async def test_similarity_threshold(verbose: bool = False):
    """Test different similarity thresholds."""

    async with get_db_session() as db:
        rag = CodingRAGSystem()

        query = "How to handle errors in FastAPI"

        logger.info(f"\n=== Similarity Threshold Test ===")
        logger.info(f"Query: '{query}'")

        for threshold in [0.1, 0.3, 0.5, 0.7]:
            request = PracticeSearchRequest(
                query=query,
                top_k=5,
                min_similarity=threshold,
            )

            response = await rag.retrieve(db, request)
            count = len(response.practices)

            logger.info(f"  Threshold {threshold}: {count} results")

            if verbose and response.practices:
                for p in response.practices[:2]:
                    logger.info(f"    - {p.title} (sim={p.similarity:.3f})")


async def main():
    parser = argparse.ArgumentParser(
        description='Validate RAG system with ingested practices'
    )
    parser.add_argument(
        '--verbose', '-v',
        action='store_true',
        help='Show detailed results'
    )

    args = parser.parse_args()

    success = await validate_rag_system(verbose=args.verbose)
    await test_similarity_threshold(verbose=args.verbose)

    sys.exit(0 if success else 1)


if __name__ == "__main__":
    asyncio.run(main())
