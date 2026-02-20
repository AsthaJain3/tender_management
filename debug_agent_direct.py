import os
import sys

# Add src to path
sys.path.append(os.getcwd())

from dotenv import load_dotenv
load_dotenv(override=True)

print("--- Checking Agent Initialization ---")
try:
    from src.gem.agent import GEMSearchAgent
    
    print("Instantiating GEMSearchAgent...")
    agent = GEMSearchAgent()
    
    print(f"Agent Config LLM Provider: {agent.config.llm.provider}")
    print(f"Agent Config LLM Key: {agent.config.llm.api_key[:10] if agent.config.llm.api_key else 'None'}...")
    
    if agent.query_processor:
        print("Query Processor: AVAILABLE")
    else:
        print("Query Processor: NOT AVAILABLE (This is the error)")
        
except Exception as e:
    print(f"Error during agent debug: {e}")
