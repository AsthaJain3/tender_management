"""
PDF ingestion module for tender documents.

Improved RAG Pipeline:
- PDF to Markdown extraction
- Hierarchical structure with document/section summaries
- Contextual embeddings
- Improved storage and retrieval
"""

from .extractor import PDFExtractor
from .storage import PDFStorage
# Improved RAG pipeline
from .improved_ingestion import ImprovedIngestion
from .improved_storage import ImprovedStorage

__all__ = [
    # Core components
    "PDFExtractor",
    "PDFStorage",
    # Improved RAG pipeline
    "ImprovedIngestion",
    "ImprovedStorage",
]

