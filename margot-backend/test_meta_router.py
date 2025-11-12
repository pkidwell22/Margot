"""Test meta-router in isolation to verify it works."""
import asyncio
import logging
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.dirname(__file__))

from app.services.meta_router import MetaRouter

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

async def test_meta_router():
    """Test meta-router in isolation"""

    logger.info("[TEST] Testing meta-router initialization...")

    try:
        router = MetaRouter()
        logger.info("[OK] MetaRouter initialized successfully")
        logger.info(f"   Type: {type(router)}")

    except Exception as e:
        logger.error(f"[ERROR] MetaRouter initialization FAILED: {e}")
        import traceback
        traceback.print_exc()
        return

    # Test queries
    test_queries = [
        "Hey Margot, who won the NFL game last night?",
        "What's the weather like?",
        "List files on my Desktop",
        "Search for the latest Bitcoin price"
    ]

    for query in test_queries:
        logger.info(f"\n[TEST] Testing query: {query}")

        try:
            decision = await router.select_tools(query, [])

            logger.info(f"[OK] Decision received:")
            logger.info(f"   Tools: {decision['tools']}")
            logger.info(f"   Confidence: {decision['confidence']}")
            logger.info(f"   Reasoning: {decision['reasoning']}")

        except Exception as e:
            logger.error(f"[ERROR] Query FAILED: {e}")
            import traceback
            traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(test_meta_router())
