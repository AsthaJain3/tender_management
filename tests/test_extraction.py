"""Test script to debug extraction at steps 11-12"""

import asyncio
import json
from src.gem.agent import GEMSearchAgent
from src.utils.logger import setup_logger

logger = setup_logger(__name__)

async def test_search():
    """Test search and see what happens at steps 11-12"""
    try:
        async with GEMSearchAgent() as agent:
            logger.info("Starting search for 'computer'...")
            bids = await agent.search_by_keyword("computer", max_results=5)
            
            logger.info(f"\n{'='*60}")
            logger.info(f"FINAL RESULT: Found {len(bids)} bids")
            logger.info(f"{'='*60}\n")
            
            if bids:
                for i, bid in enumerate(bids, 1):
                    logger.info(f"\nBid {i}:")
                    logger.info(f"  Bid Number: {bid.bid_number}")
                    logger.info(f"  Items: {bid.items}")
                    logger.info(f"  Department: {bid.department}")
                    logger.info(f"  Start Date: {bid.start_date}")
                    logger.info(f"  End Date: {bid.end_date}")
            else:
                logger.warning("No bids found!")
                
    except Exception as e:
        logger.error(f"Test failed: {e}", exc_info=True)

if __name__ == "__main__":
    asyncio.run(test_search())

