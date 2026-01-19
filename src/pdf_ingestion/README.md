# PDF Ingestion Module - Section-wise Semantic Chunking

This module provides section-wise semantic chunking for tender PDF documents, preserving document structure and enabling accurate retrieval for prima facie scrutiny.

## Features

- **PDF to Markdown Extraction**: Uses OpenAI Vision API to extract structured markdown from PDFs, preserving headings and document structure
- **Section-wise Chunking**: Chunks documents by sections (e.g., "Eligibility Criteria", "Scope of Work") rather than fixed-size chunks
- **Section Classification**: Automatically classifies sections into types:
  - `eligibility_criteria`
  - `scope_of_work`
  - `technical_specification`
  - `commercial_terms`
  - `supply_condition`
  - `general_terms`
  - `tender_brief`
- **Smart Splitting**: Large sections are intelligently split while preserving context
- **Pinecone Integration**: Stores chunks with embeddings for semantic search

## Usage

### Basic Usage (Improved RAG Pipeline)

```python
from src.pdf_ingestion import ImprovedIngestion

ingestion = ImprovedIngestion()

result = ingestion.ingest_tender_pdf(
    pdf_path="tender.pdf",
    tender_id="GEM/2025/B/123456",
    use_vision=False,  # Use pypdf for faster extraction (or True for Vision API)
    store_in_pinecone=True,
    generate_section_summaries=False  # Set to True for section summaries
)

print(f"Status: {result['status']}")
print(f"Chunks created: {result.get('chunks_created', 0)}")
print(f"Chunks stored: {result.get('chunks_stored', 0)}")
```

### Advanced Usage (Improved RAG Pipeline)

```python
from src.pdf_ingestion import PDFExtractor, ImprovedIngestion, ImprovedStorage

# Step 1: Extract PDF to Markdown
extractor = PDFExtractor()
markdown = extractor.pdf_to_markdown("tender.pdf", use_vision=False)

# Step 2: Use Improved Ingestion Pipeline
ingestion = ImprovedIngestion()
result = ingestion.ingest_tender_pdf(
    pdf_path="tender.pdf",
    tender_id="GEM/2025/B/123456",
    use_vision=False,
    store_in_pinecone=True
)

# Step 3: Use Improved Storage for retrieval
storage = ImprovedStorage()
results = storage.search(
    query="What are the eligibility criteria?",
    top_k=5,
    filter_dict={"tender_id": "GEM/2025/B/123456"}
)
```

## Environment Variables

Required:
- `OPENAI_API_KEY`: For PDF extraction (Vision API) and embeddings

Optional:
- `PINECONE_API_KEY`: For vector storage
- `PINECONE_INDEX_NAME`: Pinecone index name (default: "tender-documents")

## Installation

Install dependencies:

```bash
pip install -r requirements.txt
```

Note: `pdf2image` requires system dependencies:
- **macOS**: `brew install poppler`
- **Ubuntu/Debian**: `sudo apt-get install poppler-utils`
- **Windows**: Download poppler binaries and add to PATH

## How It Works

1. **PDF Extraction**: 
   - Converts PDF pages to images
   - Uses OpenAI Vision API to extract structured markdown
   - Preserves headings, lists, tables, and formatting

2. **Section Detection**:
   - Uses `MarkdownHeaderTextSplitter` to detect sections by markdown headers (#, ##, ###)
   - Falls back to pattern matching for plain text

3. **Section Classification**:
   - Keyword-based classification with scoring
   - Identifies section types (eligibility, scope, tech spec, etc.)

4. **Chunking**:
   - Each section becomes one chunk (preserves semantic boundaries)
   - Large sections are split by paragraphs while maintaining context

5. **Storage**:
   - Generates embeddings using OpenAI `text-embedding-3-small`
   - Stores in Pinecone with rich metadata for filtering

## Chunk Metadata

Each chunk includes:
- `chunk_id`: Unique identifier
- `tender_id`: Tender identifier
- `text`: Chunk text content
- `section_type`: Classified section type
- `section_heading`: Section heading
- `section_level_1/2/3`: Markdown header hierarchy
- `chunk_index`: Position in document

## Benefits

1. **Better Retrieval**: Queries like "eligibility criteria" return complete eligibility sections
2. **Preserved Context**: Sections stay intact, maintaining document structure
3. **Metadata Filtering**: Filter by `section_type` for targeted searches
4. **Accurate Citations**: Know exactly which section a result came from

## Testing

```bash
python test_pdf_ingestion.py "path/to/tender.pdf" "GEM/2025/B/123456"
```

