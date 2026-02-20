"""
Improved Storage with Contextual Embeddings and Full Document Storage

Features:
- Contextual embeddings (chunk + context)
- Full document storage for direct LLM extraction
- Enhanced metadata with source tracking
"""

import os
import json
from typing import List, Dict, Optional
from openai import OpenAI
from pinecone import Pinecone, ServerlessSpec
from src.utils.logger import setup_logger
from src.config import config

logger = setup_logger(__name__)


class ImprovedStorage:
    """Enhanced storage with contextual embeddings and full document support"""
    
    def __init__(
        self,
        openai_api_key: Optional[str] = None,
        pinecone_api_key: Optional[str] = None,
        pinecone_index_name: Optional[str] = None,
        embedding_model: str = "text-embedding-3-small"
    ):
        """Initialize improved storage"""
        self.openai_api_key = openai_api_key or config.llm.api_key
        if not self.openai_api_key:
            raise ValueError("OpenAI API key is required")
        
        self.pinecone_api_key = pinecone_api_key or os.getenv("PINECONE_API_KEY")
        self.pinecone_index_name = pinecone_index_name or os.getenv("PINECONE_INDEX_NAME", "tender-documents")
        self.embedding_model = embedding_model
        
        self.openai_client = OpenAI(api_key=self.openai_api_key)
        
        # Initialize Pinecone
        if self.pinecone_api_key:
            self.pc = Pinecone(api_key=self.pinecone_api_key)
            self.index = None
        else:
            logger.warning("Pinecone API key not provided, storage will be disabled")
            self.pc = None
            self.index = None
        
        # In-memory document store (for full markdown)
        # In production, use Redis or a database
        self._document_store: Dict[str, Dict] = {}
    
    def _ensure_index(self):
        """Ensure Pinecone index exists"""
        if not self.pc:
            raise ValueError("Pinecone not initialized")
        
        if self.index is None:
            existing_indexes = [idx.name for idx in self.pc.list_indexes()]
            
            if self.pinecone_index_name not in existing_indexes:
                logger.info(f"Creating Pinecone index: {self.pinecone_index_name}")
                dimension = 1536  # text-embedding-3-small
                
                self.pc.create_index(
                    name=self.pinecone_index_name,
                    dimension=dimension,
                    metric="cosine",
                    spec=ServerlessSpec(cloud="aws", region="us-east-1")
                )
            
            self.index = self.pc.Index(self.pinecone_index_name)
            logger.info(f"Connected to index: {self.pinecone_index_name}")
    
    def create_contextual_embedding(
        self,
        chunk_text: str,
        section_heading: str,
        doc_summary_snippet: Optional[str] = None
    ) -> List[float]:
        """
        Create embedding with context prepended.
        
        This helps the embedding "understand" the chunk's place in the document.
        """
        # Build contextual input
        context_parts = [
            "Document type: Tender/Bid Document",
            f"Section: {section_heading}"
        ]
        
        if doc_summary_snippet:
            context_parts.append(f"Context: {doc_summary_snippet[:500]}")
        
        context_parts.append(f"Content: {chunk_text}")
        
        embedding_input = "\n".join(context_parts)
        
        try:
            response = self.openai_client.embeddings.create(
                model=self.embedding_model,
                input=embedding_input
            )
            return response.data[0].embedding
        except Exception as e:
            logger.error(f"Failed to create contextual embedding: {e}", exc_info=True)
            raise
    
    def get_embedding(self, text: str) -> List[float]:
        """Generate standard embedding (for queries)"""
        try:
            response = self.openai_client.embeddings.create(
                model=self.embedding_model,
                input=text
            )
            return response.data[0].embedding
        except Exception as e:
            logger.error(f"Failed to generate embedding: {e}", exc_info=True)
            raise
    
    def store_document(
        self,
        tender_id: str,
        full_markdown: str,
        metadata: Optional[Dict] = None
    ):
        """
        Store full document markdown for direct LLM extraction.
        
        In production, use a proper database or Redis.
        """
        self._document_store[tender_id] = {
            "tender_id": tender_id,
            "full_markdown": full_markdown,
            "token_count": len(full_markdown.split()) * 1.3,  # Rough estimate
            "metadata": metadata or {}
        }
        logger.info(f"Stored full document for tender: {tender_id}")
    
    def get_document(self, tender_id: str) -> Optional[Dict]:
        """Retrieve full document"""
        return self._document_store.get(tender_id)
    
    def store_chunks(self, chunks: List[Dict], doc_summary: Optional[str] = None) -> int:
        """
        Store chunks with contextual embeddings.
        
        Args:
            chunks: List of chunk dictionaries
            doc_summary: Document summary for contextual embeddings
        
        Returns:
            Number of chunks stored
        """
        if not self.pc:
            logger.warning("Pinecone not configured, skipping storage")
            return 0
        
        try:
            self._ensure_index()
            
            logger.info(f"Storing {len(chunks)} chunks with contextual embeddings...")
            
            # Get document summary snippet for context
            doc_summary_snippet = doc_summary[:500] if doc_summary else None
            
            vectors_to_upsert = []
            batch_size = 100
            
            for i in range(0, len(chunks), batch_size):
                batch = chunks[i:i + batch_size]
                
                logger.info(f"Processing batch {i//batch_size + 1}...")
                
                for chunk in batch:
                    chunk_text = chunk["text"]
                    if len(chunk_text) > 30000:
                        chunk_text = chunk_text[:30000]
                    
                    # Get section heading for context
                    section_heading = chunk.get("metadata", {}).get("section_heading", "Document")
                    
                    # Create contextual embedding
                    embedding = self.create_contextual_embedding(
                        chunk_text=chunk_text,
                        section_heading=section_heading,
                        doc_summary_snippet=doc_summary_snippet if chunk.get("level") == "detail" else None
                    )
                    
                    # Prepare metadata
                    metadata = {
                        "tender_id": chunk["tender_id"],
                        "text": chunk_text,
                        **chunk.get("metadata", {})
                    }
                    
                    # Add parent_id if present
                    if "parent_id" in chunk:
                        metadata["parent_id"] = chunk["parent_id"]
                    
                    vectors_to_upsert.append({
                        "id": chunk["chunk_id"],
                        "values": embedding,
                        "metadata": metadata
                    })
            
            # Upsert to Pinecone
            logger.info(f"Upserting {len(vectors_to_upsert)} vectors...")
            self.index.upsert(vectors=vectors_to_upsert)
            
            logger.info(f"Successfully stored {len(vectors_to_upsert)} chunks")
            return len(vectors_to_upsert)
            
        except Exception as e:
            logger.error(f"Failed to store chunks: {e}", exc_info=True)
            raise
    
    def search(
        self,
        query: str,
        top_k: int = 5,
        filter_dict: Optional[Dict] = None
    ) -> List[Dict]:
        """
        Search for similar chunks.
        
        Returns:
            List of matching chunks with scores
        """
        if not self.pc:
            raise ValueError("Pinecone not initialized")
        
        try:
            self._ensure_index()
            
            query_embedding = self.get_embedding(query)
            
            results = self.index.query(
                vector=query_embedding,
                top_k=top_k,
                include_metadata=True,
                filter=filter_dict
            )
            
            matches = []
            for match in results.matches:
                matches.append({
                    "chunk_id": match.id,
                    "score": match.score,
                    "metadata": match.metadata
                })
            
            return matches
            
        except Exception as e:
            logger.error(f"Search failed: {e}", exc_info=True)
            raise
    
    def get_chunk(self, chunk_id: str) -> Optional[Dict]:
        """Retrieve a specific chunk by ID"""
        if not self.pc:
            return None
        
        try:
            self._ensure_index()
            result = self.index.fetch(ids=[chunk_id])
            
            if result.vectors:
                vector_data = result.vectors[chunk_id]
                return {
                    "chunk_id": chunk_id,
                    "metadata": vector_data.metadata
                }
            
            return None
            
        except Exception as e:
            logger.error(f"Failed to get chunk: {e}", exc_info=True)
            return None

