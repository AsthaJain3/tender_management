"""Main entry point for GEM Tender Search Tool"""

import asyncio
import sys
from src.gem.agent import GEMSearchAgent
from src.utils.logger import setup_logger

logger = setup_logger(__name__)


async def main():
    """Main function to demonstrate basic usage"""
    agent = None
    try:
        logger.info("Initializing GEM Search Agent...")
        agent = GEMSearchAgent()
        
        # Navigate to bids page
        logger.info("Navigating to GEM bids page...")
        await agent.navigate_to_bids_page()
        
        # Perform a simple search
        logger.info("Performing search...")
        bids = await agent.get_current_page_bids()
        
        logger.info(f"Found {len(bids)} bids on the page")
        for bid in bids[:5]:  # Show first 5
            logger.info(f"Bid: {bid.bid_number} - {bid.items}")
        
    except KeyboardInterrupt:
        logger.info("Interrupted by user")
    except Exception as e:
        logger.error(f"Error: {e}", exc_info=True)
        sys.exit(1)
    finally:
        if agent:
            await agent.close()


if __name__ == "__main__":
    asyncio.run(main())

