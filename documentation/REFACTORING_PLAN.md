# Refactoring Plan: Streamlining Agentic Browser Search Pipeline

## Problem Statement

The current implementation has accumulated redundancy and inefficiency through iterative bug fixes, resulting in:
- **12+ steps** for a task that should take **3-4 steps**
- Redundant navigation calls
- Over-detailed prompting that micromanages the agent
- Complex JSON parsing/repair logic that shouldn't be necessary
- Multiple agent initializations instead of session reuse

## Current Pipeline Issues

### 1. Redundant Navigation
- **Step A**: `navigate_to_bids_page()` starts an agent just to navigate
- **Step B**: `_search_keyword_json()` starts a NEW agent that says "Go to URL..." again
- **Result**: Agent wastes time verifying/reloading the page, double startup cost

### 2. Over-Detailed Prompting
- Current: "Locate input #search, type 'computer', click button #submit, wait 5s"
- Problem: Micromanaging the agent instead of trusting its vision/DOM analysis
- Better: "Search for 'computer'" - let the agent figure out the UI

### 3. Complex Data Extraction
- Current flow: Extract text → Save to file → Read file → Parse JSON → Repair JSON
- Problem: Asking LLM to format entire page into massive JSON blob is error-prone
- Result: JSON parsing errors requiring repair logic

### 4. Multiple Agent Initializations
- Each search creates a new agent instance
- No browser session reuse
- Wastes time on browser startup/teardown

## Industry Standard Pipeline (Based on Research)

After researching how startups (Perplexity, BrowserOS) and open-source projects build agentic search apps, the standard pattern is:

### The "Controller" Pattern (3-Step Flow)

1. **Controller/Orchestrator** (LangChain/LLM)
   - Converts natural language query into structured `SearchIntent` object
   - Single conversion: `"Find computer tenders"` → `{url, actions: [{action: "search", value: "computer"}]}`
   - No step-by-step reasoning loops

2. **Execution Layer** (Browser-Use)
   - Stateless and fast execution
   - Uses **structured output** (Pydantic models) passed directly to agent
   - Prompt: "You are on page X. Extract all items matching schema Y."
   - Returns pure JSON/Objects in first pass - no "thinking" loops

3. **Data Layer** (Validation)
   - Stream structured objects directly from agent response
   - No file I/O, no JSON repair
   - Direct Pydantic validation

## Proposed Refactored Pipeline

### Target: 3-4 Steps Total

```
Query → Parse Intent → Single Agent Run → Structured Output → Display
```

### Implementation Plan

#### Phase 1: Remove Redundant Navigation
- **Remove**: `navigate_to_bids_page()` as separate step
- **Action**: Merge navigation into main search task
- **Benefit**: Eliminates 1 agent initialization + 2-3 steps

#### Phase 2: Simplify Prompting
- **Remove**: Micro-instructions like "Click ID=123", "Wait 10s"
- **Action**: Use goal-oriented prompts: "Search for 'computer'"
- **Benefit**: Agent uses its vision to find elements, reduces steps by 3-4

#### Phase 3: Use Structured Output
- **Remove**: Text extraction → File write → File read → JSON parse → Repair
- **Action**: Use `browser-use`'s `structured_output` parameter with `Bid` Pydantic model
- **Benefit**: Agent returns `List[Bid]` directly, eliminates 5+ steps and all repair logic

#### Phase 4: Browser Session Reuse
- **Remove**: New browser instance per search
- **Action**: Reuse single browser session across searches
- **Benefit**: Faster subsequent searches, no startup overhead

### Code Changes Required

#### 1. Refactor `search_by_keyword()` and `search_with_filters()`
```python
# BEFORE (Current - 12+ steps):
async def search_by_keyword(self, keyword: str):
    await self.navigate_to_bids_page()  # Agent run #1
    bids = await self._search_keyword_json(keyword)  # Agent run #2
    return bids

# AFTER (Refactored - 3-4 steps):
async def search_by_keyword(self, keyword: str):
    task = f"Go to {GEM_URL}, search for '{keyword}', and return results as Bid objects"
    agent = BrowserAgent(
        task=task,
        llm=self.llm,
        browser=self.browser,  # Reuse existing
        structured_output=List[Bid]  # Direct Pydantic output
    )
    result = await agent.run(max_steps=4)
    return result.parsed  # Direct List[Bid], no parsing needed
```

#### 2. Remove Redundant Methods
- **Delete**: `navigate_to_bids_page()` (merge into main task)
- **Delete**: `_repair_json()` (no longer needed with structured output)
- **Delete**: `_parse_extracted_content()` (redundant with Pydantic)
- **Simplify**: `_extract_bids_from_json_task()` → becomes simple wrapper

#### 3. Update Browser Management
- **Change**: Initialize browser once in `__init__` or `__aenter__`
- **Keep**: Browser alive across multiple searches
- **Add**: Proper cleanup in `__aexit__` or `close()`

### Expected Improvements

| Metric | Before | After | Improvement |
|--------|--------|-------|-------------|
| **Steps per search** | 12+ | 3-4 | **70% reduction** |
| **Agent initializations** | 2 per search | 1 per search | **50% reduction** |
| **JSON parsing errors** | Common | None | **100% elimination** |
| **Code complexity** | High (repair logic) | Low (direct output) | **Simpler** |
| **Search latency** | ~30-60s | ~10-15s | **50-75% faster** |

### Migration Strategy

1. **Step 1**: Implement new streamlined methods alongside old ones
2. **Step 2**: Add feature flag to switch between old/new pipeline
3. **Step 3**: Test new pipeline thoroughly
4. **Step 4**: Switch default to new pipeline
5. **Step 5**: Remove old code after validation period

### Risks & Mitigations

| Risk | Mitigation |
|------|------------|
| Structured output not supported in browser-use version | Check version, use fallback to current approach |
| Agent fails to find elements with simplified prompts | Add minimal hints only when needed, not micromanagement |
| Browser session reuse causes state issues | Clear state between searches or use fresh tabs |

### Success Criteria

- [ ] Search completes in ≤ 15 seconds
- [ ] ≤ 4 agent steps per search
- [ ] Zero JSON parsing errors
- [ ] No redundant navigation calls
- [ ] Code reduction: Remove ~200 lines of parsing/repair logic
- [ ] UI displays results correctly (no regression)

## References

- Browser-Use Documentation: Fast Agent pattern
- Industry Examples: Perplexity Comet, BrowserOS, OpenAI Operator
- LangChain Structured Output: Pydantic integration
- Browser-Use MCP: Controller patterns

