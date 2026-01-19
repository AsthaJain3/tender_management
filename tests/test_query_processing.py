"""
Test script for Natural Language Query Processing

Tests the Planner-Executor pattern for converting natural language queries
into structured search parameters and executing searches.

Features tested:
- Planner: text → intent (SearchParameters) - no browser interaction
- Executor: intent → results (Bid objects) - browser automation
"""

import asyncio
import sys

from src.gem.agent import GEMSearchAgent
from src.gem.query_processor import SearchParameters
from src.utils.logger import setup_logger

logger = setup_logger(__name__)


async def test_query_processing():
    """
    Test natural language query processing pipeline.
    
    Tests both the planner (query → intent) and executor (intent → results).
    """
    agent = None
    try:
        logger.info("=" * 60)
        logger.info("Testing Natural Language Query Processing")
        logger.info("=" * 60)

        agent = GEMSearchAgent()

        # -------- Planner test: text → intent (no browser actions) --------
        sample_query = "Find computer tenders ending next month"
        logger.info("\n[Planner] Converting natural language to intent")
        logger.info(f"User query: {sample_query}")

        intent: SearchParameters = agent.plan_query(sample_query)
        logger.info(f"[Planner] Intent: {intent}")
        logger.info(f"[Planner] Intent as JSON: {intent.model_dump_json()}")

        # -------- Executor test: intent → results (browser) --------
        logger.info("\n[Executor] Running search using the planned intent")
        bids = await agent.execute_intent(intent)

        logger.info(f"[Executor] Search completed. Found {len(bids)} bids")
        if bids:
            sample = bids[0]
            logger.info(
                f"[Executor] Sample bid: {getattr(sample, 'bid_number', 'N/A')} - "
                f"{getattr(sample, 'items', '')[:80]}"
            )

        logger.info("\n" + "=" * 60)
        logger.info("Query Processing Tests: COMPLETED")
        logger.info("=" * 60)
        logger.info("Summary:")
        logger.info("  ✓ Planner: text → intent (SearchParameters)")
        logger.info("  ✓ Executor: intent → structured Bid results")

        return True

    except KeyboardInterrupt:
        logger.info("\nInterrupted by user")
        return False
    except Exception as e:
        logger.error(f"\n✗ Query processing test failed: {e}", exc_info=True)
        return False
    finally:
        if agent:
            await agent.close()


if __name__ == "__main__":
    success = asyncio.run(test_query_processing())
    sys.exit(0 if success else 1)

