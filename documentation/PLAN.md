# Plan: GEM Tender Search Tool using LangChain and Browser Use

## Overview
Build an intelligent tool that uses LangChain and Browser Use to automatically search for tender documents on the Government e Marketplace (GeM) website (https://gem.gov.in).

## Website Analysis

### Key Findings from GEM Website Exploration:
1. **Main Bids Page**: `https://bidplus.gem.gov.in/all-bids`
2. **Search Functionality**:
   - Keyword search box with "Contains" filter option
   - Advanced search option available
   - Multiple filter options:
     - Bid Type (Product Bid/RAs, Service Bid/RAs, Bid To RAs, etc.)
     - Bid Value (High Value Bids ≥ Rs 2 Cr)
     - Bid End Date (From/To date range)
     - Bid Status (Ongoing Bids/RA)
3. **Bid Information Available**:
   - Bid Number (e.g., GEM/2025/B/6794118)
   - RA Number (Request for Auction)
   - Items/Description
   - Quantity
   - Department Name and Address
   - Start Date and End Date
   - Links to bid documents and RA documents
   - Corrigendum/Representation links

## Architecture Plan

### Phase 1: Project Setup & Dependencies

#### 1.1 Project Structure
```
tender-management/
├── src/
│   ├── __init__.py
│   ├── gem_search_agent.py      # Main agent implementation
│   ├── gem_parser.py             # Parse bid results
│   └── config.py                 # Configuration settings
├── requirements.txt
├── .env.example
├── README.md
└── PLAN.md
```

#### 1.2 Dependencies
- `browser-use` - Browser automation framework
- `langchain` - LLM orchestration framework
- `langchain-openai` or `langchain-anthropic` - LLM providers
- `python-dotenv` - Environment variable management
- `pydantic` - Data validation
- `asyncio` - Async operations

### Phase 2: Core Agent Implementation

#### 2.1 Browser Use Agent Setup
- Initialize Browser Use agent with appropriate LLM (OpenAI GPT-4, Anthropic Claude, or ChatBrowserUse)
- Configure browser settings (headless/visible, wait times)
- Set up navigation to GEM bids page

#### 2.2 Search Capabilities
The agent should be able to:
1. **Navigate to bids page**: `https://bidplus.gem.gov.in/all-bids`
2. **Perform keyword search**: Enter search terms in the search box
3. **Apply filters**:
   - Select bid types (Product/Service/Custom)
   - Set date ranges (Bid End Date)
   - Filter by bid value
   - Filter by status (Ongoing/Closed)
4. **Extract results**: Parse bid listings with all relevant information
5. **Navigate pagination**: Handle multiple pages of results
6. **Download documents**: Access bid documents and RA documents

#### 2.3 LangChain Integration
- Use LangChain for:
  - **Prompt engineering**: Create structured prompts for search queries
  - **Chain composition**: Chain multiple operations (search → filter → extract)
  - **Memory**: Remember previous searches and context
  - **Output parsing**: Structure extracted bid information

### Phase 3: Search Query Processing

#### 3.1 Natural Language to Search Parameters
Convert user queries like:
- "Find all computer-related tenders ending in the next 30 days"
- "Show me high-value service bids from Ministry of Defence"
- "Search for furniture tenders above 50 lakhs"

Into structured search parameters:
- Keywords
- Date ranges
- Bid types
- Value filters
- Department filters

#### 3.2 Query Understanding
Use LLM to:
- Extract intent from natural language
- Identify relevant search terms
- Determine appropriate filters
- Set date ranges based on relative terms ("next 30 days", "this month")

### Phase 4: Data Extraction & Parsing

#### 4.1 Bid Information Extraction
Extract structured data for each bid:
```python
{
    "bid_number": "GEM/2025/B/6794118",
    "ra_number": "GEM/2025/R/594391",
    "items": "Custom Bid for Services - Cons...",
    "quantity": "1",
    "department": "Ministry of Petroleum and Natural Gas",
    "organization": "INDIAN OIL CORPORATION LIMITED",
    "start_date": "21-12-2025 6:00 PM",
    "end_date": "22-12-2025 6:29 PM",
    "bid_document_url": "...",
    "ra_document_url": "...",
    "corrigendum_url": "..."
}
```

#### 4.2 Result Aggregation
- Collect all bids from multiple pages
- Remove duplicates
- Sort by relevance/date/value
- Format for output

### Phase 5: Advanced Features

#### 5.1 Advanced Search
- Navigate to "Advance Search" page
- Handle complex multi-criteria searches
- Support boolean operators in search

#### 5.2 Document Download
- Access bid document PDFs
- Download RA documents
- Extract text from PDFs (optional)
- Store locally with organized naming

#### 5.3 Monitoring & Alerts
- Set up periodic searches
- Compare results with previous runs
- Alert on new matching tenders
- Track changes to existing bids

### Phase 6: User Interface (Optional)

#### 6.1 CLI Interface
- Command-line tool for quick searches
- Interactive mode for complex queries
- Export results to CSV/JSON

#### 6.2 API Interface
- REST API endpoints
- Webhook support for alerts
- Integration with other systems

## Implementation Steps

### Step 1: Basic Setup (Day 1)
1. Create project structure
2. Install dependencies
3. Set up environment variables
4. Create basic browser agent that navigates to GEM

### Step 2: Basic Search (Day 2)
1. Implement keyword search functionality
2. Extract and parse bid results
3. Return structured data

### Step 3: Filter Integration (Day 3)
1. Add date range filtering
2. Add bid type filtering
3. Add value filtering
4. Combine multiple filters

### Step 4: LangChain Integration (Day 4)
1. Set up LangChain chains
2. Implement natural language query processing
3. Create prompt templates
4. Add memory for context

### Step 5: Advanced Features (Day 5)
1. Implement pagination handling
2. Add document download capability
3. Create result export functionality
4. Add error handling and retries

### Step 6: Testing & Refinement (Day 6-7)
1. Test with various search queries
2. Handle edge cases
3. Optimize performance
4. Add logging and monitoring

## Technical Considerations

### Browser Use Configuration
```python
from browser_use import Agent, Browser, ChatOpenAI

browser = Browser(
    headless=False,  # Set to True for production
    user_data_dir='./browser-profile',
)

llm = ChatOpenAI(model="gpt-4o-mini", temperature=0)
agent = Agent(
    task="Search for tenders on GEM",
    llm=llm,
    browser=browser,
)
```

### LangChain Chain Structure
```python
from langchain.chains import LLMChain
from langchain.prompts import PromptTemplate

# Query understanding chain
query_chain = LLMChain(
    llm=llm,
    prompt=PromptTemplate(
        input_variables=["user_query"],
        template="Extract search parameters from: {user_query}"
    )
)

# Search execution chain
search_chain = LLMChain(...)
```

### Error Handling
- Handle website changes gracefully
- Retry failed operations
- Log errors for debugging
- Fallback mechanisms for search failures

### Rate Limiting
- Respect website's rate limits
- Add delays between requests
- Implement exponential backoff

## Success Criteria

1. ✅ Successfully navigate to GEM bids page
2. ✅ Perform keyword searches
3. ✅ Apply multiple filters simultaneously
4. ✅ Extract structured bid information
5. ✅ Handle pagination
6. ✅ Process natural language queries
7. ✅ Return results in structured format
8. ✅ Download bid documents (optional)

## Future Enhancements

1. **Multi-site support**: Extend to other tender portals
2. **ML-based relevance**: Rank results by relevance
3. **Automated bidding**: Auto-fill bid forms (requires authentication)
4. **Dashboard**: Web UI for monitoring
5. **Email alerts**: Send notifications for new matching tenders
6. **Integration**: Connect with CRM/ERP systems

## Scalability Analysis & Recommendations

### Current Scalability Concerns

#### ⚠️ Bottlenecks Identified:
1. **Single Browser Instance**: One browser per agent limits concurrent operations
2. **No Caching**: Repeated searches hit the website unnecessarily
3. **No Database**: Results stored in memory only
4. **Sequential Processing**: Can't handle multiple users simultaneously
5. **LLM API Costs**: Every query hits LLM API (costs scale linearly)
6. **Resource Intensive**: Browser automation requires significant CPU/memory

### Scalability Improvements

#### 1. **Concurrent Browser Management**
```python
# Use Browser Use's parallel agents feature
from browser_use import Agent, Browser
import asyncio

async def run_parallel_searches(queries: list):
    browsers = [Browser(headless=True) for _ in queries]
    agents = [
        Agent(task=q, browser=b, llm=llm) 
        for q, b in zip(queries, browsers)
    ]
    results = await asyncio.gather(*[a.run() for a in agents])
    return results
```

**Benefits:**
- Handle 10-50 concurrent searches (depending on resources)
- Scale horizontally with more servers

#### 2. **Database Layer for Caching & Storage**
```python
# Recommended: PostgreSQL or MongoDB
- Store search results with timestamps
- Cache frequently searched queries
- Track bid changes over time
- Enable fast retrieval without re-scraping
```

**Schema Example:**
```sql
CREATE TABLE bids (
    bid_number VARCHAR PRIMARY KEY,
    data JSONB,
    search_query_hash VARCHAR,
    created_at TIMESTAMP,
    updated_at TIMESTAMP,
    INDEX idx_query_hash (search_query_hash),
    INDEX idx_updated_at (updated_at)
);

CREATE TABLE search_cache (
    query_hash VARCHAR PRIMARY KEY,
    results JSONB,
    cached_at TIMESTAMP,
    expires_at TIMESTAMP
);
```

#### 3. **Task Queue System**
```python
# Use Celery or RQ for background processing
from celery import Celery

app = Celery('tender_search')

@app.task
def search_tenders_async(query_params):
    # Run browser agent in background
    return agent.run()
```

**Benefits:**
- Handle 100+ concurrent requests
- Queue management and prioritization
- Retry failed tasks automatically
- Monitor task status

#### 4. **Caching Strategy**
```python
# Multi-layer caching
1. Redis Cache (short-term, 15 min TTL)
   - Recent search results
   - Query parameter mappings

2. Database Cache (long-term, 24 hour TTL)
   - Historical bid data
   - Search result snapshots

3. LLM Response Cache
   - Cache query understanding results
   - Reuse for similar queries
```

#### 5. **Browser Pool Management**
```python
# Browser instance pooling
class BrowserPool:
    def __init__(self, pool_size=10):
        self.pool = [Browser(headless=True) for _ in range(pool_size)]
        self.available = asyncio.Queue()
        for browser in self.pool:
            self.available.put(browser)
    
    async def get_browser(self):
        return await self.available.get()
    
    async def return_browser(self, browser):
        await self.available.put(browser)
```

**Benefits:**
- Reuse browser instances (faster startup)
- Control resource usage
- Better memory management

#### 6. **Cloud Browser Service**
```python
# Use Browser Use Cloud for production
from browser_use import Browser

browser = Browser(
    use_cloud=True,  # Auto-scales in cloud
    cloud_proxy_country_code='in',  # India proxy
    cloud_timeout=30
)
```

**Benefits:**
- No local resource constraints
- Automatic scaling
- Built-in proxy rotation
- Better reliability

#### 7. **API Rate Limiting & Cost Optimization**
```python
# Strategies to reduce LLM API calls:
1. Query Deduplication: Cache similar queries
2. Batch Processing: Group similar searches
3. Use cheaper models for simple queries
4. Implement query result caching
5. Pre-compute common search patterns
```

#### 8. **Horizontal Scaling Architecture**
```
┌─────────────┐
│  Load Balancer │
└──────┬───────┘
       │
   ┌───┴───┬────────┬────────┐
   │       │        │        │
┌──▼──┐ ┌──▼──┐ ┌──▼──┐ ┌──▼──┐
│App 1│ │App 2│ │App 3│ │App N│
└──┬──┘ └──┬──┘ └──┬──┘ └──┬──┘
   │       │        │        │
   └───┬───┴────────┴────────┘
       │
┌──────▼──────┐
│  Task Queue │ (Redis/Celery)
└──────┬──────┘
       │
┌──────▼──────┐
│   Workers   │ (Browser agents)
└──────┬──────┘
       │
┌──────▼──────┐
│  Database   │ (PostgreSQL/MongoDB)
└─────────────┘
```

### Scalability Metrics

#### Current Plan (Single Instance):
- **Concurrent Users**: 1-2
- **Searches/hour**: ~10-20
- **Cost per search**: High (full LLM + browser)

#### With Scalability Improvements:
- **Concurrent Users**: 100+
- **Searches/hour**: 1000+
- **Cost per search**: Reduced by 60-80% (caching)

### Recommended Implementation Priority

1. **Phase 1 (Essential)**: Database + Caching
   - Add PostgreSQL/MongoDB
   - Implement result caching
   - Store historical data

2. **Phase 2 (High Impact)**: Task Queue
   - Add Celery/RQ
   - Background processing
   - Handle concurrent requests

3. **Phase 3 (Scale)**: Browser Pooling
   - Reuse browser instances
   - Better resource management

4. **Phase 4 (Production)**: Cloud Browser
   - Migrate to Browser Use Cloud
   - Auto-scaling infrastructure

### Cost Optimization

**Without Optimization:**
- LLM API: $0.01-0.05 per search
- Browser resources: High CPU/memory
- **Total**: ~$0.05-0.10 per search

**With Optimization:**
- Cached queries: $0 (no LLM call)
- Database queries: Negligible
- **Total**: ~$0.01-0.02 per search (80% reduction)

### Monitoring & Observability

```python
# Add metrics tracking
- Search latency (p50, p95, p99)
- Cache hit rate
- Browser pool utilization
- LLM API costs per day
- Error rates
- Concurrent user count
```

## Notes

- The GEM website may have anti-bot measures - may need to use proxies or cloud browser
- Some features may require authentication (login)
- Website structure may change - code should be flexible
- Consider using Browser Use cloud service for production deployment
- Respect website terms of service and robots.txt
- **For production scale**: Implement all scalability improvements above

