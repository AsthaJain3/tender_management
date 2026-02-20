"""Prima Facie Scrutiny using Improved RAG Pipeline"""

import os
import tempfile
import re
import requests
import concurrent.futures
import mimetypes
from typing import Optional
from docx import Document as DocxDocument
from markdownify import markdownify as md
from pathlib import Path
from openai import OpenAI
from src.pdf_ingestion.improved_ingestion import ImprovedIngestion
from src.pdf_ingestion.improved_storage import ImprovedStorage
from src.retrieval.improved_retriever import ImprovedRetriever
from src.retrieval.improved_extraction import ImprovedExtraction
from src.models.tender_details import TenderDetails
from src.utils.logger import setup_logger
from src.config import config

logger = setup_logger(__name__)


class PrimaFacieScrutiny:
    """Extract structured tender details using Improved RAG Pipeline"""
    
    def __init__(
        self,
        openai_api_key: Optional[str] = None,
        pinecone_api_key: Optional[str] = None,
        pinecone_index_name: Optional[str] = None
    ):
        """
        Initialize Prima Facie Scrutiny with Improved RAG Pipeline
        
        Args:
            openai_api_key: OpenAI API key
            pinecone_api_key: Pinecone API key (optional, for persistent storage)
            pinecone_index_name: Pinecone index name
        """
        self.openai_api_key = openai_api_key or config.llm.api_key
        if not self.openai_api_key:
            raise ValueError("OpenAI API key is required")
        
        self.pinecone_api_key = pinecone_api_key or os.getenv("PINECONE_API_KEY")
        self.pinecone_index_name = pinecone_index_name or os.getenv("PINECONE_INDEX_NAME", "tender-documents")
        
        self.openai_client = OpenAI(api_key=self.openai_api_key)
        
        # Initialize improved pipeline components
        self.storage = ImprovedStorage(
            openai_api_key=self.openai_api_key,
            pinecone_api_key=self.pinecone_api_key,
            pinecone_index_name=self.pinecone_index_name
        )
        
        self.retriever = ImprovedRetriever(
            storage=self.storage,
            openai_api_key=self.openai_api_key
        )
        
        self.extractor = ImprovedExtraction(
            storage=self.storage,
            retriever=self.retriever,
            openai_api_key=self.openai_api_key
        )
        
        self.ingestion = ImprovedIngestion(
            openai_api_key=self.openai_api_key,
            pinecone_api_key=self.pinecone_api_key,
            pinecone_index_name=self.pinecone_index_name
        )
    
    def download_pdf(self, url: str, output_path: Optional[str] = None) -> str:
        """
        Download PDF from URL with improved error handling and retry logic
        
        Args:
            url: PDF URL
            output_path: Optional output path (creates temp file if not provided)
        
        Returns:
            Path to downloaded PDF file
        """
        max_retries = 3
        retry_delay = 2  # seconds
        
        for attempt in range(max_retries):
            try:
                logger.info(f"Downloading PDF from: {url} (attempt {attempt + 1}/{max_retries})")
                
                # Create absolute URL if relative
                if url.startswith("/"):
                    base_url = "https://bidplus.gem.gov.in"
                    url = base_url + url
                
                # Enhanced headers for better compatibility
                headers = {
                    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                    'Accept': 'application/pdf,application/octet-stream,*/*',
                    'Accept-Language': 'en-US,en;q=0.9',
                    'Accept-Encoding': 'gzip, deflate, br',
                    'Connection': 'keep-alive',
                    'Referer': 'https://bidplus.gem.gov.in/',
                    'Sec-Fetch-Dest': 'document',
                    'Sec-Fetch-Mode': 'navigate',
                    'Sec-Fetch-Site': 'same-origin'
                }
                
                # Use session for cookie handling
                session = requests.Session()
                session.headers.update(headers)
                
                # First, try a HEAD request to check if the URL is accessible
                try:
                    head_response = session.head(url, timeout=30, allow_redirects=True)
                    logger.info(f"HEAD request status: {head_response.status_code}, Content-Type: {head_response.headers.get('Content-Type', 'N/A')}")
                except Exception as head_error:
                    logger.warning(f"HEAD request failed: {head_error}, proceeding with GET")
                
                # Now do the actual GET request
                response = session.get(url, timeout=60, stream=True, allow_redirects=True)
                
                # Log response details
                logger.info(f"Response status: {response.status_code}")
                logger.info(f"Response headers: Content-Type={response.headers.get('Content-Type', 'N/A')}, Content-Length={response.headers.get('Content-Length', 'N/A')}")
                logger.info(f"Final URL after redirects: {response.url}")
                
                # Check for redirects that might indicate authentication needed
                if response.url != url and 'login' in response.url.lower():
                    raise ValueError(f"URL redirected to login page. PDF may require authentication. Final URL: {response.url}")
                
                response.raise_for_status()
                
                # Check content type
                content_type = response.headers.get('Content-Type', '').lower()
                logger.info(f"Response content type: {content_type}")
                
                # Determine output path
                if not output_path:
                    # Create temp file with better naming
                    temp_dir = tempfile.gettempdir()
                    # Extract filename from URL or use a hash
                    filename = url.split("/")[-1].split("?")[0] or "tender"
                    # Clean filename
                    filename = re.sub(r'[^\w\-_\.]', '_', filename)
                    if not filename.endswith(".pdf"):
                        filename += ".pdf"
                    output_path = os.path.join(temp_dir, f"gem_tender_{hash(url) % 100000}_{filename}")
                
                # Save file with progress tracking
                total_size = 0
                with open(output_path, "wb") as f:
                    for chunk in response.iter_content(chunk_size=8192):
                        if chunk:
                            f.write(chunk)
                            total_size += len(chunk)
                
                # Validate downloaded file
                file_size = os.path.getsize(output_path)
                logger.info(f"Downloaded file size: {file_size} bytes (streamed: {total_size} bytes)")
                
                if file_size == 0:
                    if attempt < max_retries - 1:
                        logger.warning(f"Downloaded file is empty, retrying in {retry_delay} seconds...")
                        import time
                        time.sleep(retry_delay)
                        continue
                    raise ValueError(f"Downloaded file is empty (0 bytes) after {max_retries} attempts. URL may be invalid or require authentication. Final URL: {response.url}")
                
                # Check if it's a valid PDF (starts with %PDF-)
                with open(output_path, "rb") as f:
                    header = f.read(5)
                    if header != b'%PDF-':
                        # Check if it's HTML (common for error pages)
                        f.seek(0)
                        content_start = f.read(500).decode('utf-8', errors='ignore')
                        if '<html' in content_start.lower() or '<!doctype' in content_start.lower():
                            if attempt < max_retries - 1:
                                logger.warning(f"URL returned HTML instead of PDF, retrying in {retry_delay} seconds...")
                                import time
                                time.sleep(retry_delay)
                                continue
                            raise ValueError(f"URL returned HTML instead of PDF after {max_retries} attempts. This may be an error page or require login. Content preview: {content_start[:300]}")
                        logger.warning(f"Downloaded file doesn't appear to be a PDF. Header: {header}")
                
                logger.info(f"PDF downloaded successfully to: {output_path} ({file_size} bytes)")
                return output_path
                
            except requests.exceptions.RequestException as e:
                if attempt < max_retries - 1:
                    logger.warning(f"Request failed (attempt {attempt + 1}/{max_retries}): {e}, retrying in {retry_delay} seconds...")
                    import time
                    time.sleep(retry_delay)
                    continue
                else:
                    logger.error(f"Failed to download PDF after {max_retries} attempts: {e}", exc_info=True)
                    raise ValueError(f"Failed to download PDF after {max_retries} attempts: {str(e)}")
            except Exception as e:
                logger.error(f"Failed to download PDF: {e}", exc_info=True)
                raise
        
        # Should not reach here, but just in case
        raise ValueError(f"Failed to download PDF after {max_retries} attempts")
    
    def _process_linked_document(self, url: str) -> Optional[str]:
        """
        Download and extract content from a linked document (PDF, DOCX, HTML).
        """
        import os
        from src.pdf_ingestion.extractor import PDFExtractor
        
        try:
            # Handle relative URLs
            if url.startswith("/"):
                url = "https://bidplus.gem.gov.in" + url
                
            logger.info(f"Checking link type: {url}")
            
            # Setup headers (copied from download_pdf)
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8',
                'Referer': 'https://bidplus.gem.gov.in/'
            }
            
            # Check content type via HEAD
            is_pdf = False
            is_docx = False
            is_html = False
            
            try:
                head_resp = requests.head(url, headers=headers, timeout=10, allow_redirects=True)
                ct = head_resp.headers.get('Content-Type', '').lower()
                logger.info(f"Link Content-Type: {ct}")
                
                if 'pdf' in ct:
                    is_pdf = True
                elif 'word' in ct or 'officedocument' in ct:
                    is_docx = True
                elif 'html' in ct:
                    is_html = True
            except Exception as e:
                logger.warning(f"HEAD request failed: {e}")
            
            # Fallback to extension check
            if not (is_pdf or is_docx or is_html):
                clean_url = url.split('?')[0].lower()
                if clean_url.endswith('.pdf'):
                    is_pdf = True
                elif clean_url.endswith('.docx') or clean_url.endswith('.doc'):
                    is_docx = True
                else:
                    # Default to HTML if unknown
                    is_html = True
            
            # Download file
            response = requests.get(url, headers=headers, timeout=30, stream=True)
            response.raise_for_status()
            
            # Create temp file
            ext = ".tmp"
            if is_pdf: ext = ".pdf"
            elif is_docx: ext = ".docx"
            elif is_html: ext = ".html"
            
            temp_path = ""
            with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tf:
                for chunk in response.iter_content(chunk_size=8192):
                    tf.write(chunk)
                temp_path = tf.name
            
            content = ""
            try:
                if is_pdf:
                    logger.info("Extracting as PDF...")
                    extractor = PDFExtractor(openai_api_key=self.openai_api_key)
                    # Use pypdf for speed
                    content, _ = extractor.pdf_to_markdown(temp_path, use_vision=False)
                    
                elif is_docx:
                    logger.info("Extracting as DOCX...")
                    doc = DocxDocument(temp_path)
                    content = "\n".join([para.text for para in doc.paragraphs])
                    
                elif is_html:
                    logger.info("Extracting as HTML...")
                    with open(temp_path, 'r', encoding='utf-8', errors='ignore') as f:
                        html_content = f.read()
                        # Use markdownify to convert HTML to markdown
                        content = md(html_content)
            finally:
                if os.path.exists(temp_path):
                    os.remove(temp_path)
            
            if content and len(content.strip()) > 100:
                logger.info(f"Successfully extracted {len(content)} chars from linked doc")
                return content
            else:
                logger.warning("Extracted content empty or too short")
                return None
                
        except Exception as e:
            logger.warning(f"Failed to process linked doc {url}: {e}")
            return None    
    def extract_details_from_pdf(
        self,
        pdf_path: str,
        tender_id: str,
        use_rag: bool = True
    ) -> TenderDetails:
        """
        Extract structured tender details from PDF.
        
        Strategy:
        - For small documents (< 50 pages): Use direct full-doc extraction (fast, reliable)
        - For large documents (50+ pages): Use RAG pipeline (chunking + retrieval)
        
        Args:
            pdf_path: Path to PDF file
            tender_id: Tender identifier
            use_rag: Use RAG for large docs (small docs always use direct extraction)
        
        Returns:
            TenderDetails object with extracted information
        """
        import os
        from src.pdf_ingestion.extractor import PDFExtractor
        
        import sys
        
        try:
            file_size = os.path.getsize(pdf_path) if os.path.exists(pdf_path) else 0
            logger.info(f"Extracting details from PDF: {pdf_path} ({file_size} bytes)")
            sys.stdout.flush()
            
            # Step 1: Extract PDF to Markdown using FAST pypdf method
            # Vision API is extremely slow (1 API call per page = 6-8 mins for 40 pages)
            # pypdf extraction is fast (1-2 seconds) and works well for text-based PDFs
            logger.info("Step 1: Converting PDF to Markdown (fast pypdf method)...")
            sys.stdout.flush()
            
            extractor = PDFExtractor(openai_api_key=self.openai_api_key)
            markdown_text, metadata = extractor.pdf_to_markdown(pdf_path, use_vision=False)
            
            # Check if pypdf extraction returned meaningful content
            if len(markdown_text.strip()) < 500:
                logger.warning(f"pypdf extraction returned minimal text ({len(markdown_text)} chars). PDF may be scanned/image-based.")
                logger.info("Note: Vision-based extraction is available but takes 5-10 minutes for large documents.")
                # Don't auto-fallback to Vision - it's too slow. Just proceed with what we have.
            
            page_count = metadata.get("page_count", 0)
            table_count = metadata.get("table_count", 0)
            markdown_length = len(markdown_text)
            logger.info(f"Step 1 complete: Extracted {page_count} pages, {table_count} tables, {markdown_length} characters of markdown")
            sys.stdout.flush()

            # Step 1.5: Process Linked Documents (Internal Links)
            # Step 1.5: Process Linked Documents (Internal Links)
            links = metadata.get("links", [])
            if links:
                logger.info(f"🔗 Found {len(links)} links. Processing top 5 related documents in parallel...")
                processed_links = 0
                linked_contents = []
                
                with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
                    future_to_link = {executor.submit(self._process_linked_document, link): link for link in links[:5]}
                    
                    for future in concurrent.futures.as_completed(future_to_link):
                        link = future_to_link[future]
                        try:
                            content = future.result()
                            if content:
                                linked_contents.append(f"\n\n--- LINKED DOCUMENT: {link} ---\n\n{content}\n\n")
                                processed_links += 1
                        except Exception as e:
                            logger.warning(f"  ⚠️ Failed to process link {link}: {e}")
                
                 # Prepend all collected contents (join first to handle ordering if needed, but here simple prepend is fine)
                if linked_contents:
                    markdown_text = "".join(linked_contents) + markdown_text
                
                logger.info(f"Step 1.5 complete: Appended content from {processed_links} linked documents.")
                sys.stdout.flush()
            
            # Step 2: Decide extraction strategy based on document size
            # For documents < 50 pages, direct full-doc extraction is faster and more reliable
            estimated_tokens = len(markdown_text.split()) * 1.3
            logger.info(f"Step 2: Analyzing document size (pages={page_count}, ~{estimated_tokens:.0f} tokens)...")
            sys.stdout.flush()
            
            if page_count < 50 and estimated_tokens < 80000:
                logger.info(f"Step 2: Using DIRECT full-doc extraction (fast path for small documents)")
                logger.info("Step 3: Extracting all fields with single LLM call (30-60 seconds)...")
                sys.stdout.flush()
                result = self._extract_with_full_doc(markdown_text, tender_id)
                logger.info(f"Step 3 complete: Extraction finished. Found {len(result.sections_found)} sections.")
                sys.stdout.flush()
                return result
            else:
                logger.info(f"Step 2: Document is large ({page_count} pages, ~{estimated_tokens:.0f} tokens)")
                if use_rag:
                    logger.info("Step 3: Using RAG pipeline for large document (this may take 2-5 minutes)...")
                    logger.info("Step 3a: Ingesting document into vector database...")
                    result = self._extract_with_rag_pipeline(
                        pdf_path=pdf_path,
                        tender_id=tender_id,
                        markdown_text=markdown_text,
                        metadata=metadata
                    )
                    logger.info(f"Step 3 complete: RAG extraction finished. Found {len(result.sections_found)} sections.")
                    return result
                else:
                    # Even for large docs, try direct extraction with truncation
                    logger.warning("RAG disabled, using truncated direct extraction")
                    logger.info("Step 3: Extracting with truncated document (this may take 30-60 seconds)...")
                    result = self._extract_with_full_doc(markdown_text[:100000], tender_id)
                    logger.info(f"Step 3 complete: Extraction finished. Found {len(result.sections_found)} sections.")
                    return result
                
        except Exception as e:
            logger.error(f"Failed to extract details: {e}", exc_info=True)
            return TenderDetails(
                extraction_method="error",
                other_details=f"Extraction failed: {str(e)}"
            )
    
    def _extract_with_full_doc(self, markdown_text: str, tender_id: str) -> TenderDetails:
        """
        Extract all fields using full document context (best for small/medium docs).
        
        This is fast and reliable - sends the whole doc to LLM in one call.
        """
        import json
        
        try:
            # Truncate if too long (safety limit ~100K chars for gpt-4o-mini which has 128k context)
            # We want to keep the BEGINNING of the text (where linked docs are)
            context_text = markdown_text[:100000]
            
            logger.info("Extracting all fields with single LLM call...")
            
            prompt = f"""Extract tender details from this document. Return JSON with string values only (no nested objects).

DOCUMENT:
{context_text}

RULES:
- Extract only information present in the document.
- **CRITICAL**: Sections marked 'LINKED DOCUMENT' often contain the authoritative 'Bid Document' with precise tables. PRIORITIZE information from these sections over general text in the main document.
- **Bid Offer Validity**: Look for a specific "Bid Details" table, often found in a Linked Document. Trust the value in the "Bid Offer Validity (From End Date)" row (e.g., "180 (Days)") over any general "Extension" clauses found elsewhere.
- **RA Number**: Search the entire document (including headers, footers, and linked docs) for the "RA Number" (Pattern: `GEM/YYYY/R/...`). If found, include it in 'Commercial Terms'.
- **Organization & Department**: EXPLICITLY search for "Organisation Name" and "Department Name" in any tables. Include them in 'Other Details' as "Organization: [Name]" and "Department: [Name]".
- **FORMATTING**: Return ONLY strings. Do NOT return nested JSON objects. If a field has multiple details (like EMD), combine them into a single string with bullet points.
- Format with bullet points (•) and line breaks for readability.
- If not found, explain why (e.g., "No fixed price - reverse auction").
- Includes specific details: quantities, dates, locations, prices.
- Combine related information into the appropriate field.

FIELDS (7 core fields for Prima Facie Scrutiny + Bid Details Table):
- scope_of_work: Service/product description, quantities, locations, tasks, installation requirements, commissioning requirements
- technical_specification: Technical requirements, standards, parameters, equipment specifications (type, model, capacity, make)
- eligibility_criteria: Who can bid, experience requirements, certifications, financial requirements, exemptions (MSE/Startup)
- supply_delivery_conditions: Delivery location, timeline/schedule, quantity variations, inspection requirements, consignee details, logistics
- commercial_terms: Tender price/estimated value, Bid Offer Validity (or Bid Validity), **RA Number**, EMD (amount, type, exemptions), payment terms/schedule, contract terms, penalties, guarantees, insurance, any price format (RA, BOQ, etc.)
- warranty_cmc: Warranty period and terms (on-site/off-site, parts/labour), CMC/AMC requirements (duration, whether mandatory, scope, who provides spares, cost basis), and any other maintenance/service obligations
- other_details: Any other relevant information not covered above
- bid_details_table: Extract the "Bid Details" table (or similar key dates table) as a list of objects. Each object must have "label" and "value". Example: [{{"label": "Bid End Date", "value": "12-12-2025"}}, {{"label": "Bid Validity", "value": "180 days"}}]

Return JSON:"""

            response = self.openai_client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {
                        "role": "system", 
                        "content": """You are an expert tender analyst with deep knowledge of government procurement processes, 
GeM (Government e-Marketplace) tenders, reverse auctions, and two-packet bidding systems. 
Extract information with full context and explanations. When a field is not explicitly stated, 
explain WHY (e.g., "No fixed price - reverse auction where bidders quote their own price"). 
Return only valid JSON with string values."""
                    },
                    {"role": "user", "content": prompt}
                ],
                temperature=0.0,
                response_format={"type": "json_object"}
            )
            
            extracted_data = json.loads(response.choices[0].message.content)
            
            # Normalize: convert lists and dicts to strings, and format for readability
            for key, value in list(extracted_data.items()):
                if isinstance(value, dict):
                    # Convert dict to bullet points: "• Key: Value"
                    lines = [f"• {k}: {v}" for k, v in value.items() if v]
                    extracted_data[key] = "\n".join(lines) if lines else None
                elif isinstance(value, list):
                    # Convert list to newline-separated string with bullets
                    items = []
                    for item in value:
                        if isinstance(item, dict):
                            # Nested dict in list - format as key-value pairs
                            items.append(" | ".join(f"{k}: {v}" for k, v in item.items() if v))
                        else:
                            # Add bullet point if not already present
                            item_str = str(item).strip()
                            if item_str and not item_str.startswith(("•", "-", "*", "1.", "2.", "3.")):
                                items.append(f"• {item_str}")
                            else:
                                items.append(item_str)
                    extracted_data[key] = "\n".join(items) if items else None
                elif value == "null" or value == "":
                    extracted_data[key] = None
                elif isinstance(value, str):
                    # Post-process string to ensure proper formatting
                    extracted_data[key] = self._format_text_for_readability(value)
            
            # Ensure bid_details_table is a list of dicts (fix if LLM returned string or dict)
            if 'bid_details_table' in extracted_data:
                bdt = extracted_data['bid_details_table']
                if isinstance(bdt, str):
                    # Try to parse if it's a string, or just remove it if invalid
                    try:
                        import json
                        # Check if it looks like a list
                        if bdt.strip().startswith('['):
                             extracted_data['bid_details_table'] = json.loads(bdt)
                        else:
                             # If it's a string description, just ignore it or move to other_details
                             extracted_data['other_details'] = (extracted_data.get('other_details') or "") + "\nBid Details: " + bdt
                             del extracted_data['bid_details_table']
                    except:
                        del extracted_data['bid_details_table']
                elif isinstance(bdt, dict):
                    # Convert dict {"Label": "Value"} to [{"label": "Label", "value": "Value"}]
                    new_bdt = []
                    for k, v in bdt.items():
                        new_bdt.append({"label": k, "value": v})
                    extracted_data['bid_details_table'] = new_bdt
            
            # Final pass: Fix any remaining JSON strings (recursively)
            extracted_data = self._post_process_json_fields(extracted_data)
            
            # --- FORCE RA NUMBER EXTRACTION (REGEX SAFETY NET) ---
            # LLMs often miss headers. We scan the raw text for the pattern.
            import re
            
            # 1. RA Number
            ra_pattern = r'(GEM/\d{4}/R/\d+)'
            ra_match = re.search(ra_pattern, markdown_text)
            if ra_match:
                ra_number = ra_match.group(1)
                logger.info(f"Force-detected RA Number via Regex: {ra_number}")
                
                # Append to Commercial Terms
                comm_terms = extracted_data.get('commercial_terms', '')
                if ra_number not in str(comm_terms):
                    extracted_data['commercial_terms'] = f"RA Number: {ra_number}\n" + str(comm_terms)
                    
                # Append to Other Details
                other_details = extracted_data.get('other_details', '')
                if ra_number not in str(other_details):
                     extracted_data['other_details'] = f"RA Number: {ra_number}\n" + str(other_details)

            # 2. Organization and Department (GeM Headers)
            # Pattern: "Organisation Name" followed by value on same line or next
            # We look for "Organisation Name" then some text until newline
            org_pattern = r"(?:Organisation Name|Organization Name)\s*[:\-\|]?\s*([^\n]+)"
            dept_pattern = r"(?:Department Name)\s*[:\-\|]?\s*([^\n]+)"
            
            org_match = re.search(org_pattern, markdown_text, re.IGNORECASE)
            dept_match = re.search(dept_pattern, markdown_text, re.IGNORECASE)
            
            other_details = extracted_data.get('other_details', '')
            
            if org_match:
                org_val = org_match.group(1).strip()
                if org_val and org_val not in str(other_details):
                    logger.info(f"Force-detected Organization: {org_val}")
                    other_details = f"Organization: {org_val}\n{other_details}"
            
            if dept_match:
                dept_val = dept_match.group(1).strip()
                if dept_val and dept_val not in str(other_details):
                    logger.info(f"Force-detected Department: {dept_val}")
                    other_details = f"Department: {dept_val}\n{other_details}"

            extracted_data['other_details'] = other_details
            # -----------------------------------------------------

            # --- DETERMINISTIC TABLE EXTRACTION (Robustness) ---
            # Try to extract the Bid Details table using the deterministic parser from ImprovedExtraction
            # This is often more accurate than LLM for structured tables
            try:
                if hasattr(self, 'extractor'):
                    det_table = self.extractor._extract_bid_details_table(markdown_text)
                    if det_table:
                        # Prefer deterministic table if it found something substantial
                        # This overrides the LLM's attempt if both exist, as regex parsing of md tables is usually safer for this specific table
                        if len(det_table) >= 2:
                            extracted_data['bid_details_table'] = det_table
                            logger.info(f"Using deterministic Bid Details table extraction ({len(det_table)} rows)")
            except Exception as table_err:
                logger.warning(f"Deterministic table extraction failed: {table_err}")
            # -----------------------------------------------------
            
            sections_found = [k for k, v in extracted_data.items() if v and v != "null" and v is not None]
            
            logger.info(f"Extracted {len(sections_found)} sections: {sections_found}")
            
            return TenderDetails(
                **extracted_data,
                extraction_method="full_doc",
                sections_found=sections_found
            )
            
        except Exception as e:
            logger.error(f"Full-doc extraction failed: {e}", exc_info=True)
            return TenderDetails(
                extraction_method="error",
                other_details=f"Extraction failed: {str(e)}"
            )
    
    def _format_text_for_readability(self, text: str) -> str:
        """
        Post-process text to ensure proper formatting and readability.
        
        - Ensures consistent bullet points
        - Adds line breaks between sections
        - Removes excessive blank lines
        - Ensures proper spacing
        """
        if not text or not isinstance(text, str):
            return text
        
        # Remove excessive blank lines (more than 2 consecutive)
        import re
        text = re.sub(r'\n{3,}', '\n\n', text)
        
        # Ensure bullet points are consistent (normalize to •)
        text = re.sub(r'^[\-\*]\s+', '• ', text, flags=re.MULTILINE)
        
        # Ensure numbered lists have proper spacing
        text = re.sub(r'^(\d+\.)\s*([^\n]+)', r'\1 \2', text, flags=re.MULTILINE)
        
        # Add spacing after colons in structured text (but not in URLs)
        text = re.sub(r':([^\s\n/])', r': \1', text)
        
        # Remove trailing whitespace from each line
        lines = [line.rstrip() for line in text.split('\n')]
        text = '\n'.join(lines)
        
        # Remove leading/trailing blank lines
        text = text.strip()
        
        return text
        
        return text
        
    def _post_process_json_fields(self, data: dict) -> dict:
        """
        Recursively fix any fields that look like JSON strings or dictionaries.
        Forces everything to be a nice string.
        """
        import json
        import ast
        import re
        
        for key, value in data.items():
            if not value:
                continue
                
            # If it's already a dict, flatten it
            if isinstance(value, dict):
                lines = [f"• {k}: {v}" for k, v in value.items() if v]
                data[key] = "\n".join(lines)
                
            # If it's a string, check if it's actually JSON or a Dict string
            elif isinstance(value, str):
                value = value.strip()
                
                # Clean up false RA Numbers (B-series misidentified as RA)
                if 'RA Number' in value and '/B/' in value:
                     value = re.sub(r'RA Number:\s*GEM/\d+/B/\d+', '', value, flags=re.IGNORECASE)

                # Fix embedded python-dict strings (e.g. EMD details)
                # Matches { 'key': 'value' ... }
                # We use a pattern that balances braces slightly or just grabs specific structure
                dict_pattern = r"(\{'.+?':\s*.+?\})"
                matches = re.findall(dict_pattern, value)
                for dict_str in matches:
                    try:
                        parsed = ast.literal_eval(dict_str)
                        if isinstance(parsed, dict):
                            formatted_str = "\n".join([f"• {k}: {v}" for k, v in parsed.items() if v])
                            value = value.replace(dict_str, formatted_str)
                    except:
                        pass
                
                # Check for full-string JSON/Dict
                if (value.startswith('{') and value.endswith('}')) or \
                   (value.startswith('[') and value.endswith(']')):
                    try:
                        # Try standard JSON first
                        parsed = json.loads(value)
                    except json.JSONDecodeError:
                        try:
                            # Try AST for single-quoted dicts (Python style)
                            parsed = ast.literal_eval(value)
                        except (ValueError, SyntaxError):
                             parsed = None
                    
                    if parsed:
                        if isinstance(parsed, dict):
                            lines = [f"• {k}: {v}" for k, v in parsed.items() if v]
                            # Update the value to be the formatted string
                            value = "\n".join(lines)
                        elif isinstance(parsed, list):
                            items = []
                            for item in parsed:
                                if isinstance(item, dict):
                                    items.append(" | ".join(f"{k}: {v}" for k, v in item.items() if v))
                                else:
                                    items.append(f"• {str(item)}")
                            value = "\n".join(items)
                
                # Update the data with the modified value
                data[key] = value
                        
        return data
    
    def _extract_with_rag_pipeline(
        self, 
        pdf_path: str, 
        tender_id: str, 
        markdown_text: str,
        metadata: dict
    ) -> TenderDetails:
        """
        Extract using RAG pipeline (for large documents only).
        
        Simplified: Skip section summaries and reduce memory usage.
        """
        try:
            # Lightweight ingestion - skip section summaries to save memory
            logger.info("Running lightweight ingestion (no section summaries)...")
            try:
                ingestion_result = self.ingestion.ingest_tender_pdf(
                    pdf_path=pdf_path,
                    tender_id=tender_id,
                    use_vision=False,  # Already extracted above
                    store_in_pinecone=True,
                    generate_section_summaries=False  # Skip to save memory
                )
            except Exception as ingestion_err:
                logger.error(f"RAG ingestion failed with error: {ingestion_err}", exc_info=True)
                logger.warning("Falling back to direct extraction due to ingestion failure")
                return self._extract_with_full_doc(markdown_text[:100000], tender_id)
            
            if ingestion_result.get("status") != "success":
                logger.warning(f"RAG ingestion returned status: {ingestion_result.get('status')}, falling back to direct extraction")
                return self._extract_with_full_doc(markdown_text[:100000], tender_id)
            
            # Store full doc for extraction
            try:
                self.storage.store_document(
                    tender_id=tender_id,
                    full_markdown=markdown_text,
                    metadata=metadata
                )
            except Exception as storage_err:
                logger.error(f"Failed to store document: {storage_err}", exc_info=True)
                logger.warning("Continuing with extraction despite storage failure...")
            
            # Use improved extraction
            try:
                return self.extractor.extract_all_fields(
                    tender_id=tender_id,
                    use_full_doc=True
                )
            except Exception as extraction_err:
                logger.error(f"RAG extraction failed: {extraction_err}", exc_info=True)
                logger.warning("Falling back to direct extraction due to extraction failure")
                return self._extract_with_full_doc(markdown_text[:100000], tender_id)
            
        except Exception as e:
            logger.error(f"RAG pipeline failed with unexpected error: {e}", exc_info=True)
            # Fallback to direct extraction
            return self._extract_with_full_doc(markdown_text[:100000], tender_id)
    
    def extract_from_bid_id(
        self,
        bid_id: str,
        use_rag: bool = True
    ) -> TenderDetails:
        """
        Extract details from PDF by downloading it via browser using GeM bid ID.
        
        This method uses browser automation to navigate to GeM, search for the bid,
        and download the PDF from the bid detail page. This is more reliable than
        direct URL downloads because the browser session may have required cookies/auth.
        
        Args:
            bid_id: GeM bid ID (e.g., "GEM/2025/B/1234567")
            use_rag: Use RAG for extraction
        
        Returns:
            TenderDetails object
        """
        import asyncio
        import sys
        from src.gem.agent import GEMSearchAgent
        
        temp_pdf_path = None
        
        async def download_and_extract():
            """Async wrapper to handle browser lifecycle properly"""
            agent = None
            try:
                logger.info(f"[{bid_id}] Step 0: Starting browser-based PDF download...")
                sys.stdout.flush()
                
                # Create browser agent and download PDF
                agent = GEMSearchAgent()
                logger.info(f"[{bid_id}] Step 0a: Browser agent created, starting download...")
                sys.stdout.flush()
                
                # Download PDF (this is already async)
                pdf_path = await agent.download_pdf_by_bid_id(bid_id)
                
                logger.info(f"[{bid_id}] Step 0b: Download completed, verifying file...")
                sys.stdout.flush()
                
                if not pdf_path or not os.path.exists(pdf_path):
                    raise ValueError(f"PDF download completed but file not found at: {pdf_path}")
                
                file_size = os.path.getsize(pdf_path)
                logger.info(f"[{bid_id}] Step 0 complete: PDF downloaded successfully: {pdf_path} ({file_size} bytes)")
                sys.stdout.flush()
                
                return pdf_path
                
            finally:
                # Clean up browser agent within the same async context
                if agent:
                    try:
                        await agent.close()
                        logger.info(f"[{bid_id}] Browser session closed")
                    except Exception as e:
                        logger.warning(f"Error closing browser agent: {e}")
        
        try:
            # Run the async download in a single asyncio.run() call
            temp_pdf_path = asyncio.run(download_and_extract())
            
            # Extract details from downloaded PDF
            logger.info(f"[{bid_id}] Step 1: Starting extraction process...")
            sys.stdout.flush()
            
            result = self.extract_details_from_pdf(
                pdf_path=temp_pdf_path,
                tender_id=bid_id,
                use_rag=use_rag
            )
            
            logger.info(f"[{bid_id}] Extraction completed. Method: {result.extraction_method}, Sections: {len(result.sections_found)}")
            return result
            
        except Exception as download_error:
            logger.error(f"Browser-based PDF download failed for bid {bid_id}: {download_error}", exc_info=True)
            error_text = str(download_error)
            message = (
                f"Could not download PDF from GeM using browser for bid {bid_id}. "
                f"The bid may not be accessible or the document link may be invalid. "
                f"Error: {error_text}"
            )
            return TenderDetails(
                extraction_method="download_error",
                other_details=message
            )
        finally:
            # Clean up temp file
            if temp_pdf_path and os.path.exists(temp_pdf_path):
                try:
                    os.remove(temp_pdf_path)
                    logger.info(f"[{bid_id}] Cleaned up temp file")
                except Exception as e:
                    logger.warning(f"Failed to remove temp file: {e}")
    
    def extract_from_url(
        self,
        pdf_url: str,
        tender_id: str,
        use_rag: bool = True
    ) -> TenderDetails:
        """
        Extract details from PDF URL (downloads and extracts)
        
        This is the FAST path - uses direct HTTP download with requests library.
        Much faster and more reliable than browser-based download.
        
        Args:
            pdf_url: URL to PDF document
            tender_id: Tender identifier
            use_rag: Use RAG for extraction
        
        Returns:
            TenderDetails object
        """
        import sys
        temp_pdf_path = None
        
        try:
            # Step 1: Download PDF using requests (fast, ~5-10 seconds)
            logger.info(f"[{tender_id}] Step 1: Downloading PDF from URL...")
            sys.stdout.flush()  # Ensure log appears immediately
            
            try:
                temp_pdf_path = self.download_pdf(pdf_url)
                file_size = os.path.getsize(temp_pdf_path) if temp_pdf_path else 0
                logger.info(f"[{tender_id}] Step 1 complete: PDF downloaded ({file_size} bytes)")
                sys.stdout.flush()
            except Exception as download_error:
                # Common case: GeM returns HTML error_404 or login page instead of PDF.
                logger.warning(f"Direct PDF download failed for URL {pdf_url}: {download_error}")
                
                # FALLBACK: If we have a valid GeM Bid ID, try the browser-based downloader
                # "GEM/2024/B/1234567" pattern
                is_valid_id = tender_id and tender_id.startswith("GEM/") and "/B/" in tender_id
                
                if is_valid_id:
                    logger.info(f"Fallback: Attempting browser-based download for Bid ID: {tender_id}")
                    try:
                        return self.extract_from_bid_id(tender_id, use_rag=use_rag)
                    except Exception as fallback_error:
                         logger.error(f"Fallback browser download also failed: {fallback_error}")
                         # Continue to return error below
                
                # Check if URL contains Bid ID we can extract
                # e.g. .../GEM/2024/B/1234567/...
                elif "GEM/" in pdf_url and "/B/" in pdf_url:
                     import re
                     match = re.search(r'(GEM/\d{4}/[A-Z]/\d+)', pdf_url)
                     if match:
                         extracted_id = match.group(1)
                         logger.info(f"Fallback: Extracted Bid ID {extracted_id} from URL. Attempting browser download.")
                         try:
                            return self.extract_from_bid_id(extracted_id, use_rag=use_rag)
                         except Exception as fallback_error:
                             logger.error(f"Fallback browser download failed for extracted ID: {fallback_error}")

                # Clean up the error message for UI (remove long HTML preview if present)
                error_text = str(download_error)
                if "Content preview:" in error_text:
                    error_text = error_text.split("Content preview:")[0].strip()
                
                message = (
                    "Could not download PDF from GeM. "
                    "The document link may be invalid, removed, or require login. "
                    f"\nDirect Download Error: {error_text}"
                )
                if is_valid_id:
                     message += "\nFallback browser download also failed."
                     
                return TenderDetails(
                    extraction_method="download_error",
                    other_details=message
                )
            
            # Step 2: Extract details from PDF (30-60 seconds)
            logger.info(f"[{tender_id}] Step 2: Starting PDF extraction...")
            sys.stdout.flush()
            
            result = self.extract_details_from_pdf(
                pdf_path=temp_pdf_path,
                tender_id=tender_id,
                use_rag=use_rag
            )
            
            logger.info(f"[{tender_id}] Extraction complete. Method: {result.extraction_method}, Sections: {len(result.sections_found)}")
            return result
            
        finally:
            # Clean up temp file
            if temp_pdf_path and os.path.exists(temp_pdf_path):
                try:
                    os.remove(temp_pdf_path)
                except Exception as e:
                    logger.warning(f"Failed to remove temp file: {e}")

