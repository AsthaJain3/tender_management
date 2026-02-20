"""PDF to Markdown extraction with structure preservation"""

import base64
import io
import os
import re
import warnings
from pathlib import Path
from typing import List, Optional, Tuple, Dict
from pypdf import PdfReader
from pdf2image import convert_from_path
from openai import OpenAI
from src.utils.logger import setup_logger
from src.config import config

# Suppress harmless semaphore leak warning from pdf2image/multiprocessing
warnings.filterwarnings("ignore", category=UserWarning, module="multiprocessing.resource_tracker")

logger = setup_logger(__name__)


class PDFExtractor:
    """Extract text from PDFs and convert to structured Markdown"""
    
    def __init__(self, openai_api_key: Optional[str] = None):
        """
        Initialize PDF extractor
        
        Args:
            openai_api_key: OpenAI API key (defaults to config)
        """
        self.api_key = openai_api_key or config.llm.api_key
        if not self.api_key:
            raise ValueError("OpenAI API key is required for PDF extraction")
        
        self.client = OpenAI(api_key=self.api_key)
        self.model = config.llm.model
        self._last_table_count = 0
    
    @property
    def table_count(self) -> int:
        """Return table count from last extraction"""
        return self._last_table_count
    
    def pdf_to_markdown(self, pdf_path: str, use_vision: bool = True) -> Tuple[str, Dict]:
        """
        Convert PDF to markdown, preserving headings, tables, and structure
        
        Args:
            pdf_path: Path to PDF file
            use_vision: Use OpenAI Vision API for better structure extraction
        
        Returns:
            Tuple of (markdown_text, extraction_metadata)
            extraction_metadata includes: table_count, page_count, method
        """
        pdf_path = Path(pdf_path)
        if not pdf_path.exists():
            raise FileNotFoundError(f"PDF not found: {pdf_path}")
        
        logger.info(f"Extracting text from PDF: {pdf_path}")
        
        if use_vision:
            markdown, metadata = self._extract_with_vision(pdf_path)
        else:
            markdown, metadata = self._extract_with_pypdf(pdf_path)
        
        # Extract links using pypdf (works for both methods)
        try:
            reader = PdfReader(str(pdf_path))
            links = self._extract_links(reader)
            metadata["links"] = links
            logger.info(f"🔗 Detected {len(links)} unique external links in document")
        except Exception as e:
            logger.warning(f"Failed to extract links: {e}")
            metadata["links"] = []
            
        # Count tables in the extracted markdown
        self._last_table_count = self._count_tables(markdown)
        metadata["table_count"] = self._last_table_count
        
        logger.info(f"📊 Detected {self._last_table_count} tables in document")
        
        return markdown, metadata

    def _extract_links(self, reader: PdfReader) -> List[str]:
        """Extract all URI annotations from PDF"""
        links = set()
        try:
            for page in reader.pages:
                if "/Annots" in page:
                    for annot in page["/Annots"]:
                        obj = annot.get_object()
                        if "/A" in obj and "/URI" in obj["/A"]:
                            uri = obj["/A"]["/URI"]
                            if uri.startswith(("http://", "https://")):
                                links.add(uri)
        except Exception as e:
            logger.warning(f"Error traversing PDF annotations: {e}")
        return list(links)
    
    def _count_tables(self, markdown: str) -> int:
        """Count markdown tables and HTML tables in text"""
        # Count markdown tables (lines with |---|)
        md_table_pattern = r'\|[\s\-:]+\|'
        md_tables = len(re.findall(md_table_pattern, markdown))
        
        # Count HTML tables
        html_table_pattern = r'<table[^>]*>'
        html_tables = len(re.findall(html_table_pattern, markdown, re.IGNORECASE))
        
        return md_tables + html_tables
    
    def _extract_with_vision(self, pdf_path: Path) -> Tuple[str, Dict]:
        """
        Extract text using OpenAI Vision API for better structure preservation
        
        Args:
            pdf_path: Path to PDF file
        
        Returns:
            Tuple of (structured_markdown_text, metadata)
        """
        try:
            # Validate PDF file exists and is not empty
            pdf_path_str = str(pdf_path)
            if not os.path.exists(pdf_path_str):
                raise FileNotFoundError(f"PDF file not found: {pdf_path_str}")
            
            file_size = os.path.getsize(pdf_path_str)
            if file_size == 0:
                raise ValueError(f"PDF file is empty (0 bytes): {pdf_path_str}")
            
            # Check PDF header
            with open(pdf_path_str, "rb") as f:
                header = f.read(5)
                if header != b'%PDF-':
                    raise ValueError(f"File is not a valid PDF. Header: {header}")
            
            # Convert PDF pages to images
            logger.info(f"Converting PDF pages to images (file size: {file_size} bytes)...")
            images = convert_from_path(pdf_path_str, dpi=200)
            page_count = len(images)
            
            markdown_sections = []
            
            try:
                for i, image in enumerate(images):
                    logger.info(f"Processing page {i + 1}/{len(images)}")
                    
                    try:
                        # Convert PIL image to base64
                        buffered = io.BytesIO()
                        image.save(buffered, format="PNG")
                        img_base64 = base64.b64encode(buffered.getvalue()).decode()
                        
                        # Call OpenAI Vision API with enhanced table instructions
                        response = self.client.chat.completions.create(
                            model="gpt-4o",  # Use gpt-4o for vision
                            messages=[{
                                "role": "user",
                                "content": [
                                    {
                                        "type": "text",
                                        "text": """Extract text from this tender document page and convert to markdown format.

CRITICAL INSTRUCTIONS:

1. HEADINGS - Preserve ALL headings using markdown headers:
   - Main sections: # Section Title
   - Subsections: ## Subsection Title
   - Sub-subsections: ### Sub-subsection Title
   - Identify headings by: ALL CAPS, numbered sections (2.1 Xyz), lines ending with colon, bold/larger text

2. TABLES - This is critical:
   - Convert ALL tables to proper markdown table format
   - Include header row with | Header1 | Header2 | Header3 |
   - Include separator row with |---|---|---|
   - Include all data rows with | Data1 | Data2 | Data3 |
   - Preserve ALL columns and ALL rows - do not truncate
   - For complex/merged cells, use HTML table format: <table><tr><td>...</td></tr></table>
   - Mark table boundaries clearly with blank lines before and after

3. STRUCTURE - Preserve document structure:
   - Numbered lists (1., 2., 3.)
   - Bullet points (-, *)
   - Bold/italic formatting (**bold**, *italic*)

4. CONTENT:
   - Maintain exact text content - do not summarize or paraphrase
   - Include all footnotes and annotations
   - Preserve clause numbers (e.g., "2.1.3", "a)", "i)")

5. PAGE MARKER:
   - Add at the end: <!-- Page {page_number} -->

Return ONLY the markdown text, no explanations."""
                                    },
                                    {
                                        "type": "image_url",
                                        "image_url": {
                                            "url": f"data:image/png;base64,{img_base64}"
                                        }
                                    }
                                ]
                            }],
                            max_tokens=4000,
                            temperature=0.0
                        )
                        
                        page_markdown = response.choices[0].message.content
                        # Add page marker if not present
                        if f"<!-- Page {i+1} -->" not in page_markdown:
                            page_markdown += f"\n<!-- Page {i+1} -->"
                        markdown_sections.append(page_markdown)
                    finally:
                        # Clean up image from memory
                        image.close()
                        del image
            finally:
                # Nothing else to do here: each page image is closed in the per-page `finally`.
                # We keep `page_count` captured above so metadata doesn't depend on `images`.
                pass
            
            # Combine all pages
            full_markdown = "\n\n---\n\n".join(markdown_sections)
            logger.info(f"Extracted {len(markdown_sections)} pages as markdown")
            
            metadata = {
                "method": "vision",
                "page_count": page_count,
                "model": "gpt-4o"
            }
            
            return full_markdown, metadata
            
        except Exception as e:
            logger.error(f"Vision extraction failed: {e}", exc_info=True)
            logger.info("Falling back to pypdf extraction...")
            return self._extract_with_pypdf(pdf_path)
    
    def _extract_with_pypdf(self, pdf_path: Path) -> Tuple[str, Dict]:
        """
        Extract text using pypdf (fallback method)
        
        Args:
            pdf_path: Path to PDF file
        
        Returns:
            Tuple of (plain_text, metadata) - less structured than vision method
        """
        try:
            # Validate PDF file exists and is not empty
            pdf_path_str = str(pdf_path)
            if not os.path.exists(pdf_path_str):
                raise FileNotFoundError(f"PDF file not found: {pdf_path_str}")
            
            file_size = os.path.getsize(pdf_path_str)
            if file_size == 0:
                raise ValueError(f"PDF file is empty (0 bytes): {pdf_path_str}")
            
            reader = PdfReader(pdf_path_str)
            text_pages = []
            
            for i, page in enumerate(reader.pages):
                text = page.extract_text()
                if text.strip():
                    text_pages.append(text)
            
            full_text = "\n\n".join(text_pages)
            logger.info(f"Extracted {len(text_pages)} pages using pypdf")
            
            metadata = {
                "method": "pypdf",
                "page_count": len(reader.pages),
                "model": None
            }
            
            return full_text, metadata
            
        except Exception as e:
            logger.error(f"pypdf extraction failed: {e}", exc_info=True)
            raise

