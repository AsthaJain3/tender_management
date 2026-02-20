#!/usr/bin/env python3
"""Delete Pinecone index for fresh start"""

import os
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from dotenv import load_dotenv
from pinecone import Pinecone
from src.config import config

# Load environment variables
load_dotenv()

def delete_index(index_name: str = None):
    """Delete Pinecone index"""
    # Get API key
    pinecone_api_key = os.getenv("PINECONE_API_KEY") or config.llm.api_key
    if not pinecone_api_key:
        raise ValueError("PINECONE_API_KEY not found in environment or config")
    
    # Get index name
    index_name = index_name or os.getenv("PINECONE_INDEX_NAME", "tender-documents")
    
    print(f"🔌 Connecting to Pinecone...")
    pc = Pinecone(api_key=pinecone_api_key)
    
    # List existing indexes
    existing_indexes = [idx.name for idx in pc.list_indexes()]
    
    print(f"📋 Existing indexes: {existing_indexes}")
    
    if index_name not in existing_indexes:
        print(f"⚠️  Index '{index_name}' not found!")
        print(f"Available indexes: {existing_indexes}")
        return False
    
    # Confirm deletion
    print(f"\n⚠️  WARNING: About to delete index '{index_name}'")
    print(f"This will delete ALL vectors in the index!")
    
    if len(sys.argv) > 1 and sys.argv[1] == "--yes":
        confirm = "yes"
    else:
        confirm = input("Type 'yes' to confirm deletion: ").strip().lower()
    
    if confirm != "yes":
        print("❌ Deletion cancelled")
        return False
    
    # Delete index
    try:
        print(f"\n🗑️  Deleting index '{index_name}'...")
        pc.delete_index(index_name)
        print(f"✅ Index '{index_name}' deleted successfully!")
        return True
    except Exception as e:
        print(f"❌ Error deleting index: {e}")
        return False

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Delete Pinecone index")
    parser.add_argument("--index-name", type=str, help="Index name to delete (default: from env)")
    parser.add_argument("--yes", action="store_true", help="Skip confirmation prompt")
    
    args = parser.parse_args()
    
    try:
        success = delete_index(args.index_name)
        sys.exit(0 if success else 1)
    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

