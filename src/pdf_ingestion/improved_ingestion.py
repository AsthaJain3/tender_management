"""
Improved RAG Ingestion Pipeline with Hierarchical Structure

Features:
- Document summary (global context)
- Section summaries (section context)
- Detail chunks with page tracking
- Contextual embeddings
- Attachment detection
"""

import re
import json
from typing import List, Dict, Optional, Tuple
from openai import OpenAI
from langchain_text_splitters import MarkdownHeaderTextSplitter
from src.pdf_ingestion.extractor import PDFExtractor
from src.pdf_ingestion.storage import PDFStorage
from src.utils.logger import setup_logger
from src.config import config

logger = setup_logger(__name__)


class ImprovedIngestion:
    """Improved ingestion with hierarchical structure and source tracking"""
    
    def __init__(
        self,
        openai_api_key: Optional[str] = None,
        pinecone_api_key: Optional[str] = None,
        pinecone_index_name: Optional[str] = None
    ):
        """Initialize improved ingestion"""
        self.openai_api_key = openai_api_key or config.llm.api_key
        if not self.openai_api_key:
            raise ValueError("OpenAI API key is required")
        
        self.openai_client = OpenAI(api_key=self.openai_api_key)
        self.extractor = PDFExtractor(openai_api_key=self.openai_api_key)
        self.storage = PDFStorage(
            openai_api_key=self.openai_api_key,
            pinecone_api_key=pinecone_api_key,
            pinecone_index_name=pinecone_index_name
        )
    
    def create_document_summary(self, full_markdown: str, tender_id: str) -> Dict:
        """
        Generate a 500-token summary of the entire document.
        
        Returns:
            Dictionary with summary chunk
        """
        try:
            logger.info("Generating document summary...")
            
            # Truncate if too long (keep first 50k chars for summary generation)
            summary_input = full_markdown[:50000]
            
            prompt = f"""Summarize this tender document in ~500 words. Include:
- What is being procured (item/service)
- Quantity and location
- Key dates (submission deadline, delivery)
- Who can bid (eligibility summary)
- Special conditions
- Referenced attachments/annexures

DOCUMENT:
{summary_input}
"""
            
            response = self.openai_client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": "You are an expert at summarizing tender documents. Be concise and factual."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.0,
                max_tokens=500
            )
            
            summary_text = response.choices[0].message.content.strip()
            
            return {
                "chunk_id": f"{tender_id}_doc_summary",
                "tender_id": tender_id,
                "text": summary_text,
                "level": "doc_summary",
                "metadata": {
                    "level": "doc_summary",
                    "section_heading": "Document Summary",
                    "page_start": 1,
                    "page_end": 1,
                }
            }
            
        except Exception as e:
            logger.error(f"Failed to create document summary: {e}", exc_info=True)
            # Return a minimal summary
            return {
                "chunk_id": f"{tender_id}_doc_summary",
                "tender_id": tender_id,
                "text": "Tender document summary unavailable.",
                "level": "doc_summary",
                "metadata": {
                    "level": "doc_summary",
                    "section_heading": "Document Summary",
                    "page_start": 1,
                    "page_end": 1,
                }
            }
    
    def create_section_summary(self, section_text: str, section_heading: str, page_start: int) -> str:
        """
        Generate a 100-token summary of a section.
        
        Returns:
            Summary text
        """
        try:
            # Truncate section if too long
            section_input = section_text[:10000]
            
            prompt = f"""Summarize this section "{section_heading}" in 2-3 sentences.
Focus on concrete facts, not generic policy.

SECTION:
{section_input}
"""
            
            response = self.openai_client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": "You are an expert at summarizing document sections. Be concise and factual."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.0,
                max_tokens=150
            )
            
            return response.choices[0].message.content.strip()
            
        except Exception as e:
            logger.warning(f"Failed to create section summary for '{section_heading}': {e}")
            return f"Summary of {section_heading} section."

    def create_section_summaries_batch(
        self,
        sections: List[Dict],
    ) -> Dict[str, str]:
        """
        Generate section summaries in ONE LLM call to avoid N calls (slow).

        Args:
            sections: list of {"key": str, "heading": str, "page": int, "text": str}

        Returns:
            dict mapping section["key"] -> summary string
        """
        if not sections:
            return {}

        try:
            logger.info(f"Generating {len(sections)} section summaries (batched)...")

            # Keep prompt bounded: send only a snippet of each section
            payload = []
            for s in sections:
                payload.append(
                    {
                        "key": s["key"],
                        "heading": s["heading"],
                        "page": s.get("page", 1),
                        "text_snippet": (s.get("text") or "")[:2000],
                    }
                )

            prompt = f"""You summarize tender document sections.

For each item, write a concise 2-3 sentence summary focusing on concrete, tender-specific facts.
Avoid generic policy boilerplate unless it is specifically stated as a requirement in that section.

Return ONLY valid JSON in this format:
{{"summaries": {{"<key>": "<summary>", ...}}}}

SECTIONS:
{json.dumps(payload, ensure_ascii=False)}
"""

            response = self.openai_client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {
                        "role": "system",
                        "content": "You are an expert at summarizing tender document sections. Return only JSON.",
                    },
                    {"role": "user", "content": prompt},
                ],
                temperature=0.0,
                response_format={"type": "json_object"},
                timeout=120,
            )

            data = json.loads(response.choices[0].message.content)
            summaries = data.get("summaries", {}) if isinstance(data, dict) else {}
            if not isinstance(summaries, dict):
                return {}
            # Ensure all values are strings
            return {k: str(v) for k, v in summaries.items()}

        except Exception as e:
            logger.warning(f"Failed to create batched section summaries: {e}", exc_info=True)
            return {}
    
    def extract_page_numbers(self, markdown_text: str) -> Dict[int, int]:
        """
        Extract page markers from markdown.
        Assumes page markers like "<!-- Page 5 -->" or "Page 5"
        
        Returns:
            Dictionary mapping character position to page number
        """
        page_map = {}
        
        # Pattern 1: HTML comments <!-- Page X -->
        pattern1 = r"<!--\s*Page\s+(\d+)\s*-->"
        for match in re.finditer(pattern1, markdown_text):
            pos = match.start()
            page = int(match.group(1))
            page_map[pos] = page
        
        # Pattern 2: Plain "Page X" markers
        pattern2 = r"(?:^|\n)\s*Page\s+(\d+)\s*(?:\n|$)"
        for match in re.finditer(pattern2, markdown_text, re.MULTILINE):
            pos = match.start()
            page = int(match.group(1))
            if pos not in page_map:  # Don't override HTML comments
                page_map[pos] = page
        
        return page_map
    
    def get_page_for_position(self, char_pos: int, page_map: Dict[int, int]) -> int:
        """Get page number for a character position"""
        if not page_map:
            return 1
        
        # Find the closest page marker before this position
        closest_page = 1
        for marker_pos, page_num in sorted(page_map.items()):
            if marker_pos <= char_pos:
                closest_page = page_num
            else:
                break
        
        return closest_page
    
    def chunk_with_overlap(
        self,
        text: str,
        chunk_size: int = 500,
        overlap: int = 100,
        section_heading: str = "Document",
        section_type: str = "other",
        page_map: Dict[int, int] = None
    ) -> List[Dict]:
        """
        Split text into chunks with overlap, preserving page tracking.
        
        Args:
            text: Text to chunk
            chunk_size: Target chunk size in tokens (approximate)
            overlap: Overlap size in tokens
            section_heading: Section heading for context
            section_type: Section type classification
            page_map: Map of character positions to page numbers
        
        Returns:
            List of chunk dictionaries
        """
        chunks = []
        
        # Simple token approximation: ~4 chars per token
        char_chunk_size = chunk_size * 4
        char_overlap = overlap * 4
        
        start = 0
        chunk_idx = 0
        
        while start < len(text):
            end = min(start + char_chunk_size, len(text))
            chunk_text = text[start:end].strip()
            
            if not chunk_text:
                break
            
            # Get page numbers for this chunk
            page_start = self.get_page_for_position(start, page_map or {})
            page_end = self.get_page_for_position(end, page_map or {})
            
            chunks.append({
                "text": chunk_text,
                "char_start": start,
                "char_end": end,
                "page_start": page_start,
                "page_end": page_end,
                "section_heading": section_heading,
                "section_type": section_type,
                "chunk_index": chunk_idx,
                "overlap_with_prev": start > 0
            })
            
            chunk_idx += 1
            start = end - char_overlap  # Overlap with previous chunk
        
        return chunks
    
    def ingest_tender_pdf(
        self,
        pdf_path: str,
        tender_id: str,
        use_vision: bool = True,
        store_in_pinecone: bool = True,
        generate_section_summaries: bool = True
    ) -> dict:
        """
        Complete improved ingestion pipeline.
        
        Returns:
            Dictionary with ingestion results
        """
        try:
            logger.info(f"🚀 Starting improved ingestion for tender: {tender_id}")
            
            # Step 1: Extract PDF to Markdown
            logger.info("Step 1: Extracting PDF to Markdown...")
            markdown_text, extraction_metadata = self.extractor.pdf_to_markdown(
                pdf_path, use_vision=use_vision
            )
            
            page_count = extraction_metadata.get("page_count", 0)
            table_count = extraction_metadata.get("table_count", 0)
            logger.info(f"Extracted {page_count} pages, {table_count} tables")
            
            # Step 2: Extract page markers
            page_map = self.extract_page_numbers(markdown_text)
            logger.info(f"Detected {len(page_map)} page markers")
            
            # Step 3: Create document summary
            logger.info("Step 2: Creating document summary...")
            doc_summary = self.create_document_summary(markdown_text, tender_id)
            
            # Step 4: Split by sections (using MarkdownHeaderTextSplitter)
            logger.info("Step 3: Splitting into sections...")
            headers_to_split_on = [
                ("#", "Heading 1"),
                ("##", "Heading 2"),
                ("###", "Heading 3"),
            ]
            
            markdown_splitter = MarkdownHeaderTextSplitter(
                headers_to_split_on=headers_to_split_on,
                strip_headers=False
            )
            
            sections = markdown_splitter.split_text(markdown_text)
            logger.info(f"Split into {len(sections)} sections")
            
            # Step 5: Process each section
            all_chunks = [doc_summary]  # Start with document summary
            section_summaries = []

            # Precompute section headings + snippets for batched summaries (fast)
            batch_sections: List[Dict] = []
            for idx, section in enumerate(sections):
                section_text = section.page_content
                section_metadata = section.metadata
                section_heading = (
                    section_metadata.get("Heading 3")
                    or section_metadata.get("Heading 2")
                    or section_metadata.get("Heading 1")
                    or "Document"
                )
                section_start_pos = markdown_text.find(section_text)
                section_page = self.get_page_for_position(section_start_pos, page_map)
                batch_sections.append(
                    {
                        "key": f"sec_{idx}",
                        "heading": section_heading,
                        "page": section_page,
                        "text": section_text,
                    }
                )

            summaries_by_key: Dict[str, str] = {}
            if generate_section_summaries:
                summaries_by_key = self.create_section_summaries_batch(batch_sections)
            
            for idx, section in enumerate(sections):
                section_text = section.page_content
                section_metadata = section.metadata
                
                # Get section heading
                section_heading = (
                    section_metadata.get("Heading 3") or
                    section_metadata.get("Heading 2") or
                    section_metadata.get("Heading 1") or
                    "Document"
                )
                
                section_start_pos = markdown_text.find(section_text)
                section_page = self.get_page_for_position(section_start_pos, page_map)

                if idx % 5 == 0 or idx == len(sections) - 1:
                    logger.info(f"Processing sections: {idx+1}/{len(sections)} (current: {section_heading})")

                # Use batched summary if available; else fallback to lightweight local summary
                sec_key = f"sec_{idx}"
                section_summary_text = summaries_by_key.get(sec_key)
                if not section_summary_text:
                    # deterministic fallback: first ~500 chars, stripped
                    section_summary_text = (section_text.strip().replace("\n", " ")[:500] + "...") if section_text else f"Section: {section_heading}"
                
                section_summary_chunk = {
                    "chunk_id": f"{tender_id}_section_{len(section_summaries)}",
                    "tender_id": tender_id,
                    "text": section_summary_text,
                    "level": "section_summary",
                    "parent_id": None,  # Document summary is parent
                    "metadata": {
                        "level": "section_summary",
                        "section_heading": section_heading,
                        "page_start": section_page,
                        "page_end": section_page,
                    }
                }
                section_summaries.append(section_summary_chunk)
                all_chunks.append(section_summary_chunk)
                
                # Chunk the section text with overlap
                detail_chunks = self.chunk_with_overlap(
                    text=section_text,
                    chunk_size=500,  # ~500 tokens
                    overlap=100,     # ~100 token overlap
                    section_heading=section_heading,
                    section_type="other",  # Will be classified later if needed
                    page_map=page_map
                )
                
                # Add detail chunks
                for chunk in detail_chunks:
                    chunk_id = f"{tender_id}_chunk_{len(all_chunks)}"
                    all_chunks.append({
                        "chunk_id": chunk_id,
                        "tender_id": tender_id,
                        "text": chunk["text"],
                        "level": "detail",
                        "parent_id": section_summary_chunk["chunk_id"],
                        "metadata": {
                            "level": "detail",
                            "section_heading": chunk["section_heading"],
                            "section_type": chunk["section_type"],
                            "page_start": chunk["page_start"],
                            "page_end": chunk["page_end"],
                            "char_start": chunk["char_start"],
                            "char_end": chunk["char_end"],
                            "chunk_index": chunk["chunk_index"],
                            "overlap_with_prev": chunk["overlap_with_prev"]
                        }
                    })
            
            logger.info(f"Created {len(all_chunks)} total chunks: 1 doc summary, {len(section_summaries)} section summaries, {len(all_chunks) - len(section_summaries) - 1} detail chunks")
            
            # Step 6: Store full document markdown (for full-doc extraction)
            # We'll store this separately in a document store (for now, just log it)
            token_count = len(markdown_text.split()) * 1.3  # Rough token estimate
            logger.info(f"Full document token estimate: {token_count:.0f}")
            
            # Step 7: Store chunks in Pinecone
            chunks_stored = 0
            if store_in_pinecone:
                logger.info("Step 4: Storing chunks in Pinecone...")
                doc_summary_text = doc_summary.get("text", "")
                chunks_stored = self.storage.store_chunks(all_chunks, doc_summary=doc_summary_text)
            
            return {
                "tender_id": tender_id,
                "chunks_created": len(all_chunks),
                "chunks_stored": chunks_stored,
                "doc_summary_created": True,
                "section_summaries_created": len(section_summaries),
                "detail_chunks_created": len(all_chunks) - len(section_summaries) - 1,
                "page_count": page_count,
                "table_count": table_count,
                "estimated_tokens": int(token_count),
                "full_markdown": markdown_text,  # Store for full-doc extraction
                "status": "success"
            }
            
        except Exception as e:
            logger.error(f"Ingestion failed: {e}", exc_info=True)
            return {
                "tender_id": tender_id,
                "chunks_created": 0,
                "chunks_stored": 0,
                "status": "error",
                "error": str(e)
            }

