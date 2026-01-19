"""Core GEM Search Agent using Browser Use and LangChain"""

import asyncio
import os
import json
import tempfile
import re
import requests
from typing import List, Optional, Tuple

from browser_use import Browser
from langchain_openai import ChatOpenAI as LangChainChatOpenAI
from langchain_anthropic import ChatAnthropic as LangChainChatAnthropic

from src.config import config, LLMProvider
from src.models.bid import Bid, BidType
from src.gem.parser import BidParser
from src.gem.query_processor import QueryProcessor, SearchParameters
from src.utils.exceptions import NavigationError, SearchError
from src.utils.logger import setup_logger

logger = setup_logger(__name__)


class GEMSearchAgent:
    """
    Main agent for searching and extracting tender information from GEM website.
    
    This class encapsulates browser automation and search functionality,
    following the Single Responsibility Principle.
    """
    
    def __init__(
        self,
        browser: Optional[Browser] = None,
        llm_provider: Optional[LLMProvider] = None
    ):
        """
        Initialize GEM Search Agent
        
        Args:
            browser: Optional pre-configured Browser instance
            llm_provider: Optional LLM provider override
        """
        self.config = config
        self.browser = browser or self._create_browser()
        self.langchain_llm = self._create_langchain_llm(llm_provider or config.llm.provider)
        self.parser = BidParser()
        self.query_processor = QueryProcessor(self.langchain_llm) if self.langchain_llm else None
        
    def _create_browser(self) -> Browser:
        """Create and configure browser instance"""
        browser_kwargs = {
            "headless": self.config.browser.headless,
        }
        
        if self.config.browser.user_data_dir:
            browser_kwargs["user_data_dir"] = self.config.browser.user_data_dir
        
        # Only use cloud browser if explicitly enabled AND API key is provided
        if self.config.browser.use_cloud and os.getenv("BROWSER_USE_API_KEY"):
            browser_kwargs["use_cloud"] = True
            if self.config.browser.cloud_profile_id:
                browser_kwargs["cloud_profile_id"] = self.config.browser.cloud_profile_id
            if self.config.browser.cloud_proxy_country_code:
                browser_kwargs["cloud_proxy_country_code"] = self.config.browser.cloud_proxy_country_code
        else:
            # Use local browser (default)
            browser_kwargs["use_cloud"] = False
        
        return Browser(**browser_kwargs)
    
    def _create_langchain_llm(self, provider: LLMProvider):
        """Create LangChain LLM instance for query processing"""
        api_key = self.config.llm.api_key
        
        if provider == LLMProvider.OPENAI:
            if not api_key:
                return None
            return LangChainChatOpenAI(
                model=self.config.llm.model,
                temperature=self.config.llm.temperature,
                api_key=api_key
            )
        elif provider == LLMProvider.ANTHROPIC:
            if not api_key:
                return None
            return LangChainChatAnthropic(
                model=self.config.llm.model,
                temperature=self.config.llm.temperature,
                api_key=api_key
            )
        else:
            # Browser Use doesn't have LangChain wrapper, use OpenAI if available
            openai_key = os.getenv("OPENAI_API_KEY")
            if openai_key:
                return LangChainChatOpenAI(
                    model="gpt-4o-mini",
                    temperature=0.0,
                    api_key=openai_key
                )
            return None

    async def _get_page(self):
        """
        Get (or create) the current Playwright page from Browser-Use Browser.

        We deliberately avoid Browser-Use Agent + LLM for extraction because it's slow and error-prone
        for tabular/card data. DOM evaluation is faster and deterministic.
        """
        try:
            if not hasattr(self.browser, "_started") or not getattr(self.browser, "_started", False):
                await self.browser.start()

            page = None
            if hasattr(self.browser, "get_current_page"):
                try:
                    page = await self.browser.get_current_page()
                except Exception:
                    page = None

            if page is None:
                if not hasattr(self.browser, "new_page"):
                    raise SearchError("Browser instance does not support new_page().")
                page = await self.browser.new_page(self.config.gem.bids_url)

            return page
        except Exception as e:
            raise SearchError(f"Failed to acquire browser page: {e}") from e

    async def _goto_all_bids(self, page) -> None:
        # browser_use.actor.page.Page is not Playwright's Page; keep calls compatible.
        await page.goto(self.config.gem.bids_url)
        # Minimal wait for client-side scripts to render the Bid Listing filters.
        await asyncio.sleep(2)
        els = await page.get_elements_by_css_selector('input[placeholder="Enter Keyword"]')
        if not els:
            raise SearchError("Could not locate Bid Listing keyword input (placeholder='Enter Keyword').")

    async def _perform_keyword_search(self, page, keyword: str) -> None:
        # Use deterministic element actions (no LLM).
        keyword_inputs = await page.get_elements_by_css_selector("#searchBid")
        if not keyword_inputs:
            # fallback to placeholder selector
            keyword_inputs = await page.get_elements_by_css_selector('input[placeholder="Enter Keyword"]')
        if not keyword_inputs:
            raise SearchError("Could not find the keyword input (#searchBid).")

        search_buttons = await page.get_elements_by_css_selector("#searchBidRA")
        if not search_buttons:
            raise SearchError("Could not find the search button (#searchBidRA).")

        await keyword_inputs[0].fill(keyword, clear=True)
        await search_buttons[0].click()
        # Short wait for the results list to refresh.
        await asyncio.sleep(1.2)

    @staticmethod
    def _split_department_org(raw: Optional[str]) -> Tuple[Optional[str], Optional[str]]:
        if not raw:
            return None, None
        parts = [p.strip() for p in raw.splitlines() if p.strip()]
        if not parts:
            return None, None
        if len(parts) == 1:
            return parts[0], None
        return parts[0], parts[1]

    async def _extract_visible_bids(self, page, max_results: Optional[int]) -> List[Bid]:
        """
        Extract visible bid cards using DOM evaluation (no LLM).

        The GeM bids page consistently shows cards with labels:
        BID NO, Items, Quantity, Department Name And Address, Start Date, End Date.
        """
        base_url = self.config.gem.base_url or "https://bidplus.gem.gov.in"
        max_n = int(max_results or 20)

        js = r"""
        (maxN) => {
          const out = [];
          const bidNoRe = /^GEM\/\d{4}\/[A-Z]\/\d+$/;

          const allBidLinks = Array.from(document.querySelectorAll('a'))
            .filter(a => bidNoRe.test((a.textContent || '').trim()));

          function findCardContainer(a) {
            // Climb until we find a container that includes the key labels
            let el = a;
            for (let i = 0; i < 8 && el; i++) {
              el = el.parentElement;
              if (!el) break;
              const t = (el.innerText || '');
              if (t.includes('Items:') && t.includes('Quantity:') && t.includes('Start Date:') && t.includes('End Date:')) {
                return el;
              }
            }
            return a.closest('div') || a.parentElement;
          }

          function valueFromStrong(container, label) {
            const strongs = Array.from(container.querySelectorAll('strong'));
            const s = strongs.find(x => (x.textContent || '').trim() === label);
            if (!s) return null;
            const host = s.parentElement;
            if (!host) return null;
            // Common pattern: <strong>Label</strong> value text node in same element
            const txt = (host.textContent || '').replace(label, '').trim();
            if (txt) return txt;
            // Sometimes value is in next sibling
            const next = host.nextElementSibling;
            if (next && next.textContent) return next.textContent.trim() || null;
            return null;
          }

          function deptValue(container) {
            const strongs = Array.from(container.querySelectorAll('strong'));
            const s = strongs.find(x => (x.textContent || '').trim() === 'Department Name And Address:');
            if (!s) return null;
            const host = s.parentElement;
            if (!host) return null;
            const next = host.nextElementSibling;
            if (next && next.innerText) return next.innerText.trim() || null;
            const txt = (host.innerText || '').replace('Department Name And Address:', '').trim();
            return txt || null;
          }

          for (const a of allBidLinks) {
            if (out.length >= maxN) break;
            const card = findCardContainer(a);
            if (!card) continue;

            const bid_number = (a.textContent || '').trim();
            const href = a.getAttribute('href');
            const bid_document_url = href ? href : null;

            const items = valueFromStrong(card, 'Items:');
            const quantity = valueFromStrong(card, 'Quantity:');
            const department_block = deptValue(card);
            const start_date = valueFromStrong(card, 'Start Date:');
            const end_date = valueFromStrong(card, 'End Date:');

            out.push({
              bid_number,
              items,
              quantity,
              department_block,
              start_date,
              end_date,
              bid_document_url,
            });
          }

          return out;
        }
        """

        raw = await page.evaluate(js, max_n)
        # browser_use Page.evaluate may return a JSON string depending on transport; normalize.
        if isinstance(raw, str):
            try:
                raw = json.loads(raw)
            except Exception:
                # If it's not JSON, treat as empty
                raw = []
        bids: List[Bid] = []

        for item in raw or []:
            if not isinstance(item, dict):
                continue
            bid_number = (item.get("bid_number") or "").strip()
            items = (item.get("items") or "").strip()
            if not bid_number or not items:
                continue

            # normalize doc url
            doc_url = item.get("bid_document_url")
            if isinstance(doc_url, str) and doc_url.startswith("/"):
                doc_url = base_url.rstrip("/") + doc_url

            dept, org = self._split_department_org(item.get("department_block"))

            bids.append(
                Bid(
                    bid_number=bid_number,
                    items=items,
                    quantity=(item.get("quantity") or None),
                    department=dept,
                    organization=org,
                    start_date=(item.get("start_date") or None),
                    end_date=(item.get("end_date") or None),
                    bid_document_url=doc_url,
                )
            )

        return bids
    
    async def search_natural_language(self, query: str, max_results: Optional[int] = None) -> List[Bid]:
        """
        Search using natural language query
        
        Args:
            query: Natural language search query (e.g., "Find computer tenders ending next month")
            max_results: Maximum number of results to return
        
        Returns:
            List of Bid objects
        
        Raises:
            SearchError: If search fails
        """
        try:
            logger.info(f"Processing natural language query: {query}")

            # Phase 3: Planner → Executor split
            # 1) Planner: convert NL query into a SearchParameters intent
            intent = self.plan_query(query)

            # Override max_results if provided for this specific call
            if max_results is not None:
                intent.max_results = max_results

            # 2) Executor: run browser search based on intent
            return await self.execute_intent(intent)
                
        except Exception as e:
            logger.error(f"Natural language search failed: {e}", exc_info=True)
            raise SearchError(f"Natural language search failed: {e}") from e
    
    def plan_query(self, query: str) -> SearchParameters:
        """
        Phase 3 Planner: Convert a natural language query into a structured SearchParameters intent.

        This does NOT use the browser and can be tested independently to debug
        why a query might produce empty results.
        """
        if not self.query_processor:
            raise SearchError("Query processor not available. Please configure an LLM provider.")

        intent = self.query_processor.process_query(query)
        logger.info(f"Planner produced intent: {intent}")
        return intent

    async def execute_intent(self, intent: SearchParameters) -> List[Bid]:
        """
        Phase 3 Executor: Run a GeM search given a SearchParameters intent.

        This uses the browser to execute the search and return structured Bid results.
        It can be tested independently of the planner by constructing SearchParameters
        directly in tests.
        """
        try:
            if not self.query_processor:
                raise SearchError("Query processor not available. Please configure an LLM provider.")

            # Make a shallow copy so we don't mutate the original intent object
            params = intent.copy()

            # Convert SearchParameters → executor kwargs
            agent_params = self.query_processor.convert_to_agent_params(params)

            logger.info(f"Executor received agent_params: {agent_params}")

            # Simple keyword-only search (no filters)
            if agent_params.get("keyword") and len(agent_params) == 1:
                return await self.search_by_keyword(
                    agent_params["keyword"],
                    max_results=agent_params.get("max_results")
                )

            # Filtered search path
            bids = await self.search_with_filters(**agent_params)

            # If no results with filters, fall back to keyword-only search when possible
            if not bids and agent_params.get("keyword"):
                logger.info("Executor: no results with filters, trying keyword-only search as fallback")
                return await self.search_by_keyword(
                    agent_params["keyword"],
                    max_results=agent_params.get("max_results", 20)
                )

            return bids

        except Exception as e:
            logger.error(f"Executor failed for intent {intent}: {e}", exc_info=True)
            raise SearchError(f"Executor failed: {e}") from e
    
    async def navigate_to_bids_page(self) -> bool:
        """
        Navigate to GEM bids page
        
        Returns:
            True if navigation successful, False otherwise
        
        Raises:
            NavigationError: If navigation fails
        """
        try:
            logger.info(f"Navigating to GEM bids page: {self.config.gem.bids_url}")

            page = await self._get_page()
            await self._goto_all_bids(page)
            logger.info("Successfully navigated to bids page")
            return True
            
        except Exception as e:
            logger.error(f"Failed to navigate to bids page: {e}", exc_info=True)
            raise NavigationError(f"Navigation failed: {e}") from e
    
    async def search_by_keyword(
        self,
        keyword: str,
        max_results: Optional[int] = 20  # Default to 20 to get more results
    ) -> List[Bid]:
        """
        Deterministic keyword search using DOM interaction + DOM extraction.

        Requirements from user:
        - Keep it simple and fast
        - Max 2 tries
        - Avoid long waits and LLM-based extraction
        """
        last_err: Optional[Exception] = None
        for attempt in range(2):
            try:
                logger.info(f"Searching bids by keyword (DOM mode): '{keyword}' (attempt {attempt + 1}/2)")
                page = await self._get_page()
                await self._goto_all_bids(page)
                await self._perform_keyword_search(page, keyword)
                bids = await self._extract_visible_bids(page, max_results=max_results or 20)
                logger.info(f"Found {len(bids)} bids for keyword '{keyword}'")
                return bids
            except Exception as e:
                last_err = e
                logger.warning(f"Keyword search attempt {attempt + 1}/2 failed: {e}")
                # On retry, open a fresh page (site can get into weird state)
                try:
                    if hasattr(self.browser, "new_page"):
                        await self.browser.new_page(self.config.gem.bids_url)
                except Exception:
                    pass

        raise SearchError(f"Keyword search failed after 2 attempts: {last_err}") from last_err
    
    async def search_with_filters(
        self,
        keyword: Optional[str] = None,
        bid_type: Optional[BidType] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        high_value_only: bool = False,
        max_results: Optional[int] = None
    ) -> List[Bid]:
        """
        Search for bids with multiple filters using JSON-based extraction
        
        Args:
            keyword: Optional search keyword
            bid_type: Optional bid type filter
            date_from: Optional start date (DD-MM-YYYY format)
            date_to: Optional end date (DD-MM-YYYY format)
            high_value_only: Filter for high value bids (≥ Rs 2 Cr)
            max_results: Maximum number of results to return
        
        Returns:
            List of Bid objects
        
        Raises:
            SearchError: If search fails
        """
        try:
            # Keep filtering interface, but intentionally keep runtime simple and deterministic.
            # We currently implement keyword search reliably; other filters vary with site changes.
            if keyword and (bid_type or date_from or date_to or high_value_only):
                logger.warning(
                    "Filter options requested, but deterministic filter application is not implemented yet. "
                    "Running keyword-only search for reliability."
                )
            if keyword:
                return await self.search_by_keyword(keyword=keyword, max_results=max_results or 20)
            # If no keyword provided, just extract visible bids from the page.
            page = await self._get_page()
            await self._goto_all_bids(page)
            return await self._extract_visible_bids(page, max_results=max_results or 20)
            
        except Exception as e:
            logger.error(f"Filtered search failed: {e}", exc_info=True)
            raise SearchError(f"Filtered search failed: {e}") from e
    
    async def get_current_page_bids(self, max_results: Optional[int] = None) -> List[Bid]:
        """
        Extract visible bids from the current page (DOM mode).
        
        Returns:
            List of Bid objects from current page
        """
        try:
            page = await self._get_page()
            bids = await self._extract_visible_bids(page, max_results=max_results or 10)
            logger.info(f"Extracted {len(bids)} bids from current page")
            return bids
            
        except Exception as e:
            logger.error(f"Failed to extract bids from current page: {e}", exc_info=True)
            raise SearchError(f"Extraction failed: {e}") from e
    
    async def download_pdf_by_bid_id(self, bid_id: str, output_path: Optional[str] = None) -> str:
        """
        Download PDF for a specific bid ID by navigating to GeM, searching for the bid,
        and downloading the PDF from the bid detail page.
        
        This uses the browser session which may have cookies/auth that make PDFs accessible.
        
        Args:
            bid_id: GeM bid ID (e.g., "GEM/2025/B/1234567")
            output_path: Optional output path (creates temp file if not provided)
        
        Returns:
            Path to downloaded PDF file
        
        Raises:
            SearchError: If PDF download fails
        """
        try:
            page = await self._get_page()
            
            # Step 1: Navigate to bids page
            logger.info(f"Navigating to GeM bids page to download PDF for bid: {bid_id}")
            await self._goto_all_bids(page)
            
            # Step 2: Search for the specific bid ID
            logger.info(f"Searching for bid ID: {bid_id}")
            await self._perform_keyword_search(page, bid_id)
            
            # Step 3: Wait a bit for results to load
            await asyncio.sleep(2)
            
            # Step 4: Find the bid link and click it to open detail page
            logger.info("Looking for bid link in results...")
            # Use exact text match instead of regex to avoid JS regex escaping issues
            target_bid_js = json.dumps(bid_id)
            bid_links = await page.evaluate(
                f"""
                () => {{
                    const target = {target_bid_js};
                    const links = Array.from(document.querySelectorAll('a'));
                    const matching = links.filter(a => ((a.textContent || '').trim() === target));
                    if (matching.length > 0) {{
                        return matching[0].getAttribute('href');
                    }}
                    return null;
                }}
                """
            )
            
            if not bid_links:
                raise SearchError(f"Could not find bid {bid_id} in search results")
            
            # Make URL absolute if relative
            bid_detail_url = bid_links
            if bid_detail_url.startswith("/"):
                bid_detail_url = "https://bidplus.gem.gov.in" + bid_detail_url
            
            logger.info(f"Found bid detail URL: {bid_detail_url}, navigating...")
            await page.goto(bid_detail_url)
            await asyncio.sleep(3)  # Wait for detail page to load
            
            # Step 5: Find and click the PDF download link on the detail page
            logger.info("Looking for PDF download link on bid detail page...")
            pdf_url = await page.evaluate("""
                () => {
                    // Look for common PDF download link patterns
                    const selectors = [
                        'a[href*="bidDocument"]',
                        'a[href*=".pdf"]',
                        'a[href*="download"]',
                        'a:contains("Download")',
                        'a:contains("Bid Document")',
                        'a:contains("View Document")'
                    ];
                    
                    // Try to find link with text containing "bid", "document", "pdf", "download"
                    const allLinks = Array.from(document.querySelectorAll('a'));
                    for (const link of allLinks) {
                        const href = link.getAttribute('href') || '';
                        const text = (link.textContent || '').toLowerCase();
                        if (href.includes('bidDocument') || 
                            href.includes('.pdf') ||
                            (text.includes('bid') && text.includes('document')) ||
                            (text.includes('download') && href)) {
                            return href;
                        }
                    }
                    return null;
                }
            """)
            
            if not pdf_url:
                raise SearchError(f"Could not find PDF download link on bid detail page for {bid_id}")
            
            # Make URL absolute if relative
            if pdf_url.startswith("/"):
                pdf_url = "https://bidplus.gem.gov.in" + pdf_url
            elif not pdf_url.startswith("http"):
                pdf_url = "https://bidplus.gem.gov.in/" + pdf_url.lstrip("/")
            
            logger.info(f"Found PDF URL: {pdf_url}, downloading via browser...")
            
            # Step 6: Use requests with browser cookies to download PDF
            # Get cookies from browser session
            cookies_dict = {}
            try:
                # Browser-use may expose cookies differently, try to get them
                if hasattr(page, '_cdp') and hasattr(page._cdp, 'get_cookies'):
                    browser_cookies = await page._cdp.get_cookies()
                    cookies_dict = {c['name']: c['value'] for c in browser_cookies}
            except Exception as cookie_err:
                logger.warning(f"Could not get browser cookies: {cookie_err}, proceeding without cookies")
            
            # Step 7: Download PDF using requests with browser cookies
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                'Accept': 'application/pdf,*/*',
                'Referer': bid_detail_url
            }
            
            response = requests.get(pdf_url, headers=headers, cookies=cookies_dict, timeout=60, stream=True)
            response.raise_for_status()
            
            # Step 8: Save PDF to file
            if not output_path:
                temp_dir = tempfile.gettempdir()
                filename = f"gem_bid_{bid_id.replace('/', '_')}.pdf"
                output_path = os.path.join(temp_dir, filename)
            
            with open(output_path, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)
            
            file_size = os.path.getsize(output_path)
            logger.info(f"PDF downloaded successfully: {output_path} ({file_size} bytes)")
            
            # Validate it's a PDF
            with open(output_path, 'rb') as f:
                header = f.read(5)
                if header != b'%PDF-':
                    raise SearchError(f"Downloaded file is not a valid PDF. Header: {header}")
            
            return output_path
            
        except Exception as e:
            logger.error(f"Failed to download PDF via browser for bid {bid_id}: {e}", exc_info=True)
            raise SearchError(f"Browser-based PDF download failed for {bid_id}: {e}") from e
    
    async def close(self):
        """Close browser and cleanup resources"""
        try:
            if self.browser:
                if hasattr(self.browser, 'stop'):
                    await self.browser.stop()
                elif hasattr(self.browser, 'kill'):
                    await self.browser.kill()
            logger.info("Browser closed and resources cleaned up")
        except Exception as e:
            logger.warning(f"Error during cleanup: {e}")
    
    async def __aenter__(self):
        """Async context manager entry"""
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit"""
        await self.close()

