# Tender Management — Prima Facie Scrutiny Toolkit

This repository contains a toolchain for searching Government e-Marketplace (GeM) tenders, downloading bid documents, extracting structured tender details, and generating a concise Tender Brief for Prima Facie Scrutiny.

Features
- Search GeM using keywords or natural language (Planner → Executor)
- Browser-based scraping with robust PDF download (falls back to browser if direct URL requires auth)
- Fast PDF → Markdown conversion (pypdf) with optional Vision API fallback
- Improved RAG ingestion, retrieval and field-wise extraction
- Structured Tender Brief generator (two-step LLM calls) and PDF export

Quick install

1. Create virtual environment and activate:

```bash
python3 -m venv venv
source venv/bin/activate
```

2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Set environment variables:

```bash
export OPENAI_API_KEY="sk-..."
# Optional:
export PINECONE_API_KEY="..."
export PINECONE_INDEX_NAME="tender-documents"
```

Run the web UI

```bash
python run_web.py
# Open http://localhost:5000
```

Run the standalone PDF tester

```bash
python run_pdf_tester.py
# Open http://localhost:5002
```

How to generate a Tender Brief (high-level)

1. Search or provide a bid (via UI or API) to get bid metadata and PDF URL.  
2. Click "Extract Details (RAG)" — the system downloads the PDF, extracts sections, and presents structured fields.  
3. Click "Prepare Tender Brief (PDF)" — the system calls the LLM to create a structured brief and returns a formatted PDF.

Notes and troubleshooting

- If a direct PDF URL returns HTML (login/error page), the system automatically uses a browser session to download the PDF (handles authenticated pages where possible).  
- For large documents the pipeline can switch to an improved RAG ingestion to avoid single-call LLM timeouts.  
- If the Project Period is missing in the tender document, the brief will show `Not found in document` (Period is contract duration, not publish or submission dates).

Contact

If you need help running or pushing this repository, provide the GitHub repo URL and I can initialize and push the code for you.

# GEM Tender Management System

An intelligent tool for searching and extracting tender information from the Government e Marketplace (GeM) website using LangChain and Browser Use.

## Features

- 🔍 **Intelligent Search**: Natural language query processing for tender searches
- 🎯 **Advanced Filtering**: Filter by bid type, date range, value, and more
- 📊 **Structured Data**: Extract and parse bid information into structured format
- 🤖 **Browser Automation**: Automated navigation and interaction with GEM website
- ⚙️ **Configurable**: Flexible configuration via environment variables

## Project Structure

```
tender-management/
├── src/
│   ├── __init__.py
│   ├── __main__.py          # Main entry point
│   ├── config.py            # Configuration management
│   ├── gem/
│   │   ├── __init__.py
│   │   ├── agent.py         # Core search agent
│   │   └── parser.py        # Bid data parser
│   ├── models/
│   │   ├── __init__.py
│   │   └── bid.py           # Bid data models
│   └── utils/
│       ├── __init__.py
│       ├── logger.py        # Logging utilities
│       └── exceptions.py    # Custom exceptions
├── requirements.txt
├── .env.example
├── README.md
└── PLAN.md
```

## Installation

1. **Clone the repository** (or navigate to project directory)

2. **Create virtual environment**:
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

3. **Install dependencies**:
```bash
pip install -r requirements.txt
```

4. **Set up environment variables**:
```bash
cp .env.example .env
# Edit .env and add your API keys
```

## Configuration

Create a `.env` file with the following variables:

```env
# LLM Provider (choose one)
OPENAI_API_KEY=your_key_here
OPENAI_MODEL=gpt-4o-mini

# OR
ANTHROPIC_API_KEY=your_key_here
ANTHROPIC_MODEL=claude-sonnet-4-0

# Browser Settings
BROWSER_HEADLESS=true
BROWSER_TIMEOUT=60

# GEM URLs (defaults provided)
GEM_BIDS_URL=https://bidplus.gem.gov.in/all-bids
GEM_BASE_URL=https://gem.gov.in
```

## Usage

### Basic Usage

```python
import asyncio
from src.gem.agent import GEMSearchAgent

async def search_tenders():
    async with GEMSearchAgent() as agent:
        # Navigate to bids page
        await agent.navigate_to_bids_page()
        
        # Search by keyword
        bids = await agent.search_by_keyword("computer", max_results=10)
        
        # Print results
        for bid in bids:
            print(f"{bid.bid_number}: {bid.items}")

asyncio.run(search_tenders())
```

### Advanced Search with Filters

```python
from src.models.bid import BidType

async def advanced_search():
    async with GEMSearchAgent() as agent:
        await agent.navigate_to_bids_page()
        
        bids = await agent.search_with_filters(
            keyword="furniture",
            bid_type=BidType.PRODUCT,
            date_from="01-01-2025",
            date_to="31-12-2025",
            high_value_only=True,
            max_results=20
        )
        
        return bids
```

### Command Line

```bash
python -m src
```

## Architecture

### Phase 1: Project Setup ✅
- Project structure
- Dependencies management
- Configuration system
- Logging and error handling

### Phase 2: Core Agent Implementation ✅
- Browser automation setup
- Navigation to GEM website
- Basic search functionality
- Data extraction

### Phase 3: Search Query Processing (Upcoming)
- Natural language processing
- Query understanding with LLM
- Parameter extraction

### Phase 4: Data Extraction & Parsing (Upcoming)
- Enhanced parsing
- Multi-page result handling
- Data validation

### Phase 5: Advanced Features (Upcoming)
- Document download
- Monitoring and alerts
- Caching

### Phase 6: User Interface (Upcoming)
- CLI interface
- API endpoints

## Development

### Code Quality

The project follows these principles:
- **SOLID Principles**: Single Responsibility, Open/Closed, etc.
- **Type Hints**: Full type annotation for better IDE support
- **Error Handling**: Custom exceptions and proper error propagation
- **Logging**: Structured logging throughout
- **Configuration**: Environment-based configuration
- **Modularity**: Clear separation of concerns

### Running Tests

```bash
# Add tests when implemented
pytest tests/
```

## License

MIT License

## Contributing

Contributions are welcome! Please follow the coding standards and submit pull requests.

## Notes

- Respect GEM website's terms of service
- Be mindful of rate limiting
- Use appropriate delays between requests
- Consider using Browser Use Cloud for production scaling

