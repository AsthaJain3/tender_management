# Project Structure

## Directory Layout

```
tender-management/
├── src/                          # Main source code
│   ├── __init__.py
│   ├── __main__.py              # Entry point for CLI
│   ├── config.py                # Configuration management
│   │
│   ├── gem/                     # GeM (Government e-Marketplace) search agent
│   │   ├── __init__.py
│   │   ├── agent.py             # Browser-Use agent for GeM search
│   │   ├── parser.py            # Bid parsing utilities
│   │   └── query_processor.py   # Natural language → search intent
│   │
│   ├── models/                  # Pydantic data models
│   │   ├── __init__.py
│   │   ├── bid.py               # Bid/BidResponse models
│   │   └── tender_details.py    # TenderDetails model
│   │
│   ├── pdf_ingestion/           # PDF processing & RAG pipeline (Phase A)
│   │   ├── __init__.py
│   │   ├── extractor.py         # PDF → Markdown extraction
│   │   ├── chunker.py           # Section → Clause/Row chunking
│   │   ├── classifier.py        # Clause/section classification
│   │   ├── table_extractor.py   # Table → atomic rows
│   │   ├── clause_splitter.py   # Prose → clause-level units
│   │   ├── clause_merger.py    # Merge adjacent same-type clauses
│   │   ├── storage.py           # Pinecone vector storage
│   │   └── ingestion.py         # Complete ingestion pipeline
│   │
│   ├── prima_facie/             # Prima facie scrutiny (RAG-based extraction)
│   │   ├── __init__.py
│   │   └── scrutiny.py          # Extract structured details from PDFs
│   │
│   ├── utils/                   # Utility modules
│   │   ├── __init__.py
│   │   ├── logger.py            # Logging configuration
│   │   └── exceptions.py        # Custom exceptions
│   │
│   └── web/                     # Flask web application
│       ├── __init__.py
│       ├── app.py               # Flask routes & API
│       └── templates/
│           └── index.html        # Frontend UI
│
├── tests/                       # Test suite
│   ├── __init__.py
│   ├── test_phase_a.py          # Phase A storage correctness tests
│   ├── test_phases.py            # Phase 1 & 2 tests
│   ├── test_phase_3.py           # Phase 3 planner-executor tests
│   ├── test_pdf_ingestion.py    # PDF ingestion tests
│   └── test_extraction.py       # Extraction tests
│
├── scripts/                     # Utility scripts
│   ├── __init__.py
│   ├── inspect_pinecone_chunks.py  # Inspect Pinecone vector DB
│   └── setup_pdf_ingestion.py      # Setup verification
│
├── documentation/               # Documentation files
│   ├── IMPLEMENTATION_SUMMARY.md
│   ├── PHASE_STATUS.md
│   ├── PLAN.md
│   ├── QUICK_START.md
│   ├── README_WEB.md
│   └── REFACTORING_PLAN.md
│
├── run_web.py                   # Web app entry point
├── requirements.txt             # Python dependencies
├── README.md                    # Main README
└── REFACTORING_PLAN.md          # Refactoring documentation
```

## Import Patterns

### Absolute Imports (Recommended)
All imports use absolute paths with `src.` prefix:
```python
from src.gem.agent import GEMSearchAgent
from src.models.bid import Bid
from src.pdf_ingestion import ingest_tender_pdf
from src.utils.logger import setup_logger
```

### Relative Imports (Within Package)
Within package `__init__.py` files, relative imports are used:
```python
# src/pdf_ingestion/__init__.py
from .extractor import PDFExtractor
from .chunker import SectionChunker
```

## Module Dependencies

### Core Modules
- `src.config` - Configuration (no dependencies on other src modules)
- `src.utils.logger` - Logging (depends on `src.config`)
- `src.models.*` - Data models (no dependencies)

### Feature Modules
- `src.gem.*` - Depends on: `src.models`, `src.utils`, `src.config`
- `src.pdf_ingestion.*` - Depends on: `src.utils`, `src.config`
- `src.prima_facie.*` - Depends on: `src.pdf_ingestion`, `src.models`, `src.utils`, `src.config`
- `src.web.*` - Depends on: `src.gem`, `src.models`, `src.prima_facie`, `src.utils`

## Running Tests

From project root:
```bash
# Run Phase A tests
python tests/test_phase_a.py

# Run other tests
python tests/test_phases.py
python tests/test_phase_3.py
```

## Running Scripts

From project root:
```bash
# Inspect Pinecone chunks
python scripts/inspect_pinecone_chunks.py --list 10

# Setup verification
python scripts/setup_pdf_ingestion.py
```

## Running Web App

From project root:
```bash
python run_web.py
```

