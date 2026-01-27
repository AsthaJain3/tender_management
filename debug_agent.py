import asyncio
import logging
import os
import sys

# Add project root to path
sys.path.append(os.getcwd())

from src.gem.agent import GEMSearchAgent
from src.utils.logger import setup_logger

logger = setup_logger(__name__)

async def main():
    bid_id = "GEM/2026/B/7089075"
    print(f"Testing download for {bid_id}...")
    
    agent = GEMSearchAgent()
    with open("debug_log.txt", "w", encoding="utf-8") as f:
        try:
            path = await agent.download_pdf_by_bid_id(bid_id)
            f.write(f"SUCCESS: {path}\n")
            print(f"SUCCESS: {path}")
        except Exception as e:
            f.write(f"FAILURE: {e}\n")
            import traceback
            traceback.print_exc(file=f)
            print(f"FAILURE: {e}")
        finally:
            await agent.close()

if __name__ == "__main__":
    asyncio.run(main())
