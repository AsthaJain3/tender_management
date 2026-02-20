# Quick Start Guide - Web Interface

## 🚀 Start the Web Application

1. **Activate virtual environment:**
```bash
cd /Users/prashantsingh/Documents/tender-management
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

## ✨ Features

### Natural Language Search
Type queries like:
- "Find computer tenders ending next month"
- "Show me high-value service bids"
- "Search for furniture tenders above 50 lakhs"

### Keyword Search
Switch to "Keyword Only" mode for simple keyword searches.

### Results Display
- See all bid details
- View bid documents
- Filter by department, date, etc.

## Troubleshooting

### If the server doesn't start:
- Make sure virtual environment is activated
- Check that Flask is installed: `pip install flask`
- Verify API key is set in `.env` file

### If search fails:
- Check browser console for errors
- Verify OpenAI API key is valid
- Check server logs for detailed error messages

## API Usage

You can also use the API directly:

```bash
curl -X POST http://localhost:5000/api/search \
  -H "Content-Type: application/json" \
  -d '{"query": "Find computer tenders", "type": "natural"}'
```

