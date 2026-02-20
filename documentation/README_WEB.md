# GEM Tender Search - Web Interface

## 🎉 Phase 3 Implementation Complete!

Natural Language Query Processing and Web UI have been implemented.

## Features

### ✅ Natural Language Query Processing
- Convert natural language queries to structured search parameters
- Understand relative dates ("next month", "30 days")
- Extract keywords, bid types, departments, and filters
- Uses LangChain for intelligent query understanding

### ✅ Web Interface
- Beautiful, modern UI
- Real-time search results
- Natural language and keyword search modes
- Example queries for quick testing
- Responsive design

## How to Run

1. **Activate virtual environment:**
```bash
source venv/bin/activate
```

2. **Start the web server:**
```bash
python run_web.py
```

3. **Open your browser:**
```
http://localhost:5000
```

## Example Queries

Try these natural language queries:

- "Find computer tenders ending next month"
- "Show me high-value service bids"
- "Search for furniture tenders above 50 lakhs"
- "Find all product bids from Ministry of Defence"
- "Computer tenders this month"

## API Endpoints

### POST /api/search
Search for tenders

**Request:**
```json
{
  "query": "Find computer tenders ending next month",
  "type": "natural"  // or "keyword"
}
```

**Response:**
```json
{
  "success": true,
  "count": 10,
  "results": [
    {
      "bid_number": "GEM/2025/B/123456",
      "items": "Computer Equipment",
      "department": "Ministry of Defence",
      ...
    }
  ]
}
```

### GET /api/health
Health check endpoint

## Architecture

### Query Processing Flow:
```
User Query (Natural Language)
    ↓
QueryProcessor (LangChain)
    ↓
Extract Parameters (keywords, dates, filters)
    ↓
GEMSearchAgent
    ↓
Browser Automation
    ↓
Results Display
```

## Files Created

- `src/gem/query_processor.py` - Natural language query processor
- `src/web/app.py` - Flask web application
- `src/web/templates/index.html` - Web UI
- `run_web.py` - Web server startup script

## Next Steps

- Add pagination support
- Implement result export (CSV/JSON)
- Add search history
- Improve error handling

