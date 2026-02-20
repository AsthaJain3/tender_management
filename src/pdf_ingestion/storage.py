"""Storage module for embedding and storing chunks in Pinecone"""

import os
from typing import List, Dict, Optional
from openai import OpenAI
from pinecone import Pinecone, ServerlessSpec
from src.utils.logger import setup_logger
from src.config import config

logger = setup_logger(__name__)


class PDFStorage:
    """Handle embedding generation and Pinecone storage"""
    
    def __init__(
        self,
        openai_api_key: Optional[str] = None,
        pinecone_api_key: Optional[str] = None,
        pinecone_index_name: Optional[str] = None,
        embedding_model: str = "text-embedding-3-small"
    ):
        """
        Initialize PDF storage
        
        Args:
            openai_api_key: OpenAI API key for embeddings
            pinecone_api_key: Pinecone API key
            pinecone_index_name: Name of Pinecone index
            embedding_model: OpenAI embedding model to use
        """
        self.openai_api_key = openai_api_key or config.llm.api_key
        if not self.openai_api_key:
            raise ValueError("OpenAI API key is required for embeddings")
        
        self.pinecone_api_key = pinecone_api_key or os.getenv("PINECONE_API_KEY")
        self.pinecone_index_name = pinecone_index_name or os.getenv("PINECONE_INDEX_NAME", "tender-documents")
        self.embedding_model = embedding_model
        
        # Initialize OpenAI client
        self.openai_client = OpenAI(api_key=self.openai_api_key)
        
        # Initialize Pinecone
        if self.pinecone_api_key:
            self.pc = Pinecone(api_key=self.pinecone_api_key)
            self.index = None  # Will be initialized on first use
        else:
            logger.warning("Pinecone API key not provided, storage will be disabled")
            self.pc = None
            self.index = None
    
    def get_embedding(self, text: str) -> List[float]:
        """
        Generate embedding for text
        
        Args:
            text: Text to embed
        
        Returns:
            Embedding vector
        """
        try:
            response = self.openai_client.embeddings.create(
                model=self.embedding_model,
                input=text
            )
            return response.data[0].embedding
        except Exception as e:
            logger.error(f"Failed to generate embedding: {e}", exc_info=True)
            raise
    
    def get_embeddings_batch(self, texts: List[str]) -> List[List[float]]:
        """
        Generate embeddings for multiple texts (batch processing)
        
        Args:
            texts: List of texts to embed
        
        Returns:
            List of embedding vectors
        """
        try:
            response = self.openai_client.embeddings.create(
                model=self.embedding_model,
                input=texts
            )
            return [item.embedding for item in response.data]
        except Exception as e:
            logger.error(f"Failed to generate batch embeddings: {e}", exc_info=True)
            raise
    
    def _ensure_index(self):
        """Ensure Pinecone index exists and is initialized"""
        if not self.pc:
            raise ValueError("Pinecone not initialized. Provide PINECONE_API_KEY")
        
        if self.index is None:
            # Check if index exists
            existing_indexes = [idx.name for idx in self.pc.list_indexes()]
            
            if self.pinecone_index_name not in existing_indexes:
                logger.info(f"Creating Pinecone index: {self.pinecone_index_name}")
                # Create index with appropriate dimensions for text-embedding-3-small
                dimension = 1536  # text-embedding-3-small dimension
                
                self.pc.create_index(
                    name=self.pinecone_index_name,
                    dimension=dimension,
                    metric="cosine",
                    spec=ServerlessSpec(
                        cloud="aws",
                        region="us-east-1"  # Adjust as needed
                    )
                )
                logger.info(f"Index {self.pinecone_index_name} created")
            
            # Connect to index
            self.index = self.pc.Index(self.pinecone_index_name)
            logger.info(f"Connected to index: {self.pinecone_index_name}")
    
    def store_chunks(self, chunks: List[Dict]) -> int:
        """
        Store chunks in Pinecone with embeddings
        
        Args:
            chunks: List of chunk dictionaries with 'text' and 'metadata'
        
        Returns:
            Number of chunks stored
        """
        if not self.pc:
            logger.warning("Pinecone not configured, skipping storage")
            return 0
        
        try:
            self._ensure_index()
            
            logger.info(f"Storing {len(chunks)} chunks in Pinecone...")
            
            # Generate embeddings in batches
            batch_size = 100
            vectors_to_upsert = []
            
            for i in range(0, len(chunks), batch_size):
                batch = chunks[i:i + batch_size]
                texts = [chunk["text"] for chunk in batch]
                
                logger.info(f"Generating embeddings for batch {i//batch_size + 1}...")
                embeddings = self.get_embeddings_batch(texts)
                
                # Prepare vectors for upsert
                for chunk, embedding in zip(batch, embeddings):
                    # Store full text in metadata (Pinecone supports up to 40KB per metadata field)
                    chunk_text = chunk["text"]
                    if len(chunk_text) > 30000:  # Safety limit
                        chunk_text = chunk_text[:30000]
                    
                    vectors_to_upsert.append({
                        "id": chunk["chunk_id"],
                        "values": embedding,
                        "metadata": {
                            "tender_id": chunk["tender_id"],
                            "text": chunk_text,  # Store full text for retrieval
                            **chunk["metadata"]
                        }
                    })
            
            # Upsert to Pinecone
            logger.info(f"Upserting {len(vectors_to_upsert)} vectors to Pinecone...")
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
        Search for similar chunks
        
        Args:
            query: Search query text
            top_k: Number of results to return
            filter_dict: Optional metadata filters (e.g., {"section_type": "eligibility_criteria"})
        
        Returns:
            List of matching chunks with scores
        """
        if not self.pc:
            raise ValueError("Pinecone not initialized")
        
        try:
            self._ensure_index()
            
            # Generate query embedding
            query_embedding = self.get_embedding(query)
            
            # Search
            results = self.index.query(
                vector=query_embedding,
                top_k=top_k,
                include_metadata=True,
                filter=filter_dict
            )
            
            # Format results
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

