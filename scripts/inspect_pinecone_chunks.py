#!/usr/bin/env python3
"""
One-time script to inspect chunks stored in Pinecone vector database
"""

import os
import json
from typing import Optional, List, Dict
from dotenv import load_dotenv
from pinecone import Pinecone
from src.config import config

# Load environment variables
load_dotenv()


def get_pinecone_client():
    """Initialize Pinecone client"""
    pinecone_api_key = os.getenv("PINECONE_API_KEY") or config.llm.api_key
    if not pinecone_api_key:
        raise ValueError("PINECONE_API_KEY not found in environment or config")
    
    return Pinecone(api_key=pinecone_api_key)


def get_index(pc: Pinecone, index_name: Optional[str] = None):
    """Get or create Pinecone index"""
    index_name = index_name or os.getenv("PINECONE_INDEX_NAME", "tender-documents")
    
    # List existing indexes
    existing_indexes = [idx.name for idx in pc.list_indexes()]
    
    if index_name not in existing_indexes:
        print(f"❌ Index '{index_name}' not found!")
        print(f"Available indexes: {existing_indexes}")
        return None
    
    return pc.Index(index_name)


def fetch_chunk_by_id(index, chunk_id: str):
    """Fetch a specific chunk by ID"""
    try:
        result = index.fetch(ids=[chunk_id])
        if chunk_id in result.vectors:
            return result.vectors[chunk_id]
        return None
    except Exception as e:
        print(f"Error fetching chunk: {e}")
        return None


def list_all_chunks(index, limit: int = 10, tender_id: Optional[str] = None):
    """List chunks from index (with optional filter)"""
    try:
        # Use query with empty vector to get random samples, or use list with filter
        # Pinecone doesn't have a direct "list all" - we'll use query with a dummy vector
        
        # Better approach: use query with a very generic query
        from openai import OpenAI
        openai_key = os.getenv("OPENAI_API_KEY") or config.llm.api_key
        client = OpenAI(api_key=openai_key)
        
        # Generate embedding for a generic query
        response = client.embeddings.create(
            model="text-embedding-3-small",
            input="document"
        )
        query_vector = response.data[0].embedding
        
        # Build filter
        filter_dict = {}
        if tender_id:
            filter_dict["tender_id"] = tender_id
        
        # Query
        results = index.query(
            vector=query_vector,
            top_k=limit,
            include_metadata=True,
            filter=filter_dict if filter_dict else None
        )
        
        return results.matches
    except Exception as e:
        print(f"Error listing chunks: {e}")
        return []


def search_chunks(index, query_text: str, top_k: int = 5, filter_dict: Optional[Dict] = None):
    """Search chunks by semantic similarity"""
    try:
        from openai import OpenAI
        openai_key = os.getenv("OPENAI_API_KEY") or config.llm.api_key
        client = OpenAI(api_key=openai_key)
        
        # Generate query embedding
        response = client.embeddings.create(
            model="text-embedding-3-small",
            input=query_text
        )
        query_vector = response.data[0].embedding
        
        # Query Pinecone
        results = index.query(
            vector=query_vector,
            top_k=top_k,
            include_metadata=True,
            filter=filter_dict
        )
        
        return results.matches
    except Exception as e:
        print(f"Error searching chunks: {e}")
        return []


def display_chunk(chunk_data, show_embedding: bool = False):
    """Pretty print chunk data"""
    print("\n" + "="*80)
    
    if isinstance(chunk_data, dict):
        # From fetch
        chunk_id = chunk_data.get("id", "unknown")
        metadata = chunk_data.get("metadata", {})
        values = chunk_data.get("values", [])
    else:
        # From query/match
        chunk_id = chunk_data.id
        metadata = chunk_data.metadata or {}
        values = getattr(chunk_data, "values", None)
        score = getattr(chunk_data, "score", None)
        if score is not None:
            print(f"📊 Similarity Score: {score:.4f}")
    
    print(f"🆔 Chunk ID: {chunk_id}")
    print(f"📏 Embedding Dimensions: {len(values) if values else 'N/A'}")
    
    print("\n📋 Metadata:")
    print("-" * 80)
    for key, value in metadata.items():
        if key == "text" and isinstance(value, str):
            # Truncate long text for display
            text_preview = value[:500] + "..." if len(value) > 500 else value
            print(f"  {key}: {text_preview}")
            if len(value) > 500:
                print(f"    ... (total length: {len(value)} characters)")
        else:
            print(f"  {key}: {value}")
    
    # Show full text if available
    full_text = metadata.get("text", "")
    if full_text:
        print("\n📄 Full Text Content:")
        print("-" * 80)
        # Show first 1000 chars, then option to see more
        if len(full_text) > 1000:
            print(full_text[:1000])
            print(f"\n... (showing first 1000 of {len(full_text)} characters)")
            print("   Use --full-text flag to see complete text")
        else:
            print(full_text)
    
    if show_embedding and values:
        print("\n🔢 Embedding Vector (first 10 dimensions):")
        print(f"  {values[:10]}...")
        print(f"  (total: {len(values)} dimensions)")
    
    print("="*80)


def get_index_stats(index):
    """Get statistics about the index"""
    try:
        stats = index.describe_index_stats()
        return stats
    except Exception as e:
        print(f"Error getting stats: {e}")
        return None


def main():
    import argparse
    
    parser = argparse.ArgumentParser(description="Inspect Pinecone chunks")
    parser.add_argument("--chunk-id", type=str, help="Fetch specific chunk by ID")
    parser.add_argument("--tender-id", type=str, help="Filter chunks by tender_id")
    parser.add_argument("--search", type=str, help="Search chunks by query text")
    parser.add_argument("--list", type=int, default=10, help="List N chunks (default: 10)")
    parser.add_argument("--full-text", action="store_true", help="Show full text content")
    parser.add_argument("--show-embedding", action="store_true", help="Show embedding vector")
    parser.add_argument("--stats", action="store_true", help="Show index statistics")
    parser.add_argument("--index-name", type=str, help="Pinecone index name (default: from env)")
    
    args = parser.parse_args()
    
    try:
        # Initialize
        print("🔌 Connecting to Pinecone...")
        pc = get_pinecone_client()
        
        index = get_index(pc, args.index_name)
        if not index:
            return
        
        print(f"✅ Connected to index: {index}")
        
        # Show stats
        if args.stats:
            print("\n📊 Index Statistics:")
            stats = get_index_stats(index)
            if stats:
                print(json.dumps(stats.dict(), indent=2))
            print()
        
        # Fetch specific chunk
        if args.chunk_id:
            print(f"\n🔍 Fetching chunk: {args.chunk_id}")
            chunk = fetch_chunk_by_id(index, args.chunk_id)
            if chunk:
                display_chunk(chunk, show_embedding=args.show_embedding)
                if args.full_text:
                    metadata = chunk.get("metadata", {})
                    full_text = metadata.get("text", "")
                    if full_text:
                        print("\n📄 Complete Text:")
                        print("-" * 80)
                        print(full_text)
            else:
                print(f"❌ Chunk '{args.chunk_id}' not found")
        
        # Search chunks
        elif args.search:
            print(f"\n🔍 Searching for: '{args.search}'")
            filter_dict = {}
            if args.tender_id:
                filter_dict["tender_id"] = args.tender_id
            
            matches = search_chunks(index, args.search, top_k=args.list, filter_dict=filter_dict if filter_dict else None)
            
            if matches:
                print(f"\n✅ Found {len(matches)} chunks:")
                for i, match in enumerate(matches, 1):
                    print(f"\n--- Result {i}/{len(matches)} ---")
                    display_chunk(match, show_embedding=args.show_embedding)
                    if args.full_text:
                        metadata = match.metadata or {}
                        full_text = metadata.get("text", "")
                        if full_text:
                            print("\n📄 Complete Text:")
                            print("-" * 80)
                            print(full_text)
            else:
                print("❌ No chunks found")
        
        # List chunks
        else:
            print(f"\n📋 Listing {args.list} chunks...")
            if args.tender_id:
                print(f"   Filter: tender_id = {args.tender_id}")
            
            matches = list_all_chunks(index, limit=args.list, tender_id=args.tender_id)
            
            if matches:
                print(f"\n✅ Found {len(matches)} chunks:")
                for i, match in enumerate(matches, 1):
                    print(f"\n--- Chunk {i}/{len(matches)} ---")
                    display_chunk(match, show_embedding=args.show_embedding)
                    if args.full_text:
                        metadata = match.metadata or {}
                        full_text = metadata.get("text", "")
                        if full_text:
                            print("\n📄 Complete Text:")
                            print("-" * 80)
                            print(full_text)
            else:
                print("❌ No chunks found in index")
    
    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()

