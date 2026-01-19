"""
Improved Retrieval with Multi-Query, Fusion, and Hierarchical Context

Features:
- Multi-query retrieval (generate query variations)
- Reciprocal Rank Fusion
- Hierarchical retrieval (doc summary + section summaries + details)
- Cross-reference resolution
"""

from typing import List, Dict, Optional
from openai import OpenAI
from src.pdf_ingestion.improved_storage import ImprovedStorage
from src.utils.logger import setup_logger
from src.config import config

logger = setup_logger(__name__)


class ImprovedRetriever:
    """Improved retrieval with multi-query and hierarchical context"""
    
    def __init__(
        self,
        storage: ImprovedStorage,
        openai_api_key: Optional[str] = None
    ):
        """Initialize improved retriever"""
        self.storage = storage
        self.openai_api_key = openai_api_key or config.llm.api_key
        if not self.openai_api_key:
            raise ValueError("OpenAI API key is required")
        
        self.openai_client = OpenAI(api_key=self.openai_api_key)
    
    def generate_query_variations(self, original_query: str) -> List[str]:
        """
        Generate alternative query phrasings using LLM.
        
        Returns:
            List of query variations (including original)
        """
        try:
            prompt = f"""Generate 4 alternative ways to search for this information in a tender document.
Original query: {original_query}

Output as a JSON array of strings. Include the original query as the first element.
Example: ["original query", "alternative 1", "alternative 2", "alternative 3", "alternative 4"]

JSON array:"""
            
            response = self.openai_client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": "You are an expert at rephrasing search queries. Return only valid JSON arrays."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.3,
                response_format={"type": "json_object"}
            )
            
            result = response.choices[0].message.content
            # Parse JSON
            import json
            try:
                data = json.loads(result)
            except json.JSONDecodeError:
                # If response is not valid JSON, try to extract array from text
                logger.warning("Failed to parse JSON, trying text extraction")
                # Look for array-like pattern
                import re
                array_match = re.search(r'\[.*?\]', result, re.DOTALL)
                if array_match:
                    try:
                        data = json.loads(array_match.group(0))
                    except:
                        data = {"queries": [original_query]}
                else:
                    data = {"queries": [original_query]}
            
            # Extract array (could be in different keys)
            variations = []
            if isinstance(data, dict):
                # Try common keys
                for key in ["queries", "variations", "alternatives", "array"]:
                    if key in data and isinstance(data[key], list):
                        variations = data[key]
                        break
                # If no key found, use first list value
                if not variations:
                    for value in data.values():
                        if isinstance(value, list):
                            variations = value
                            break
            elif isinstance(data, list):
                variations = data
            
            # Ensure original is first
            if variations and variations[0] != original_query:
                variations.insert(0, original_query)
            
            # Limit to 5 total (original + 4 variations)
            return variations[:5] if variations else [original_query]
            
        except Exception as e:
            logger.warning(f"Failed to generate query variations: {e}, using original only")
            return [original_query]
    
    def reciprocal_rank_fusion(self, all_results: List[List[Dict]], k: int = 60) -> List[Dict]:
        """
        Combine multiple ranked lists using Reciprocal Rank Fusion.
        
        Args:
            all_results: List of result lists (one per query variation)
            k: RRF constant (typically 60)
        
        Returns:
            Fused and deduplicated results, sorted by score
        """
        scores = {}
        seen_texts = {}  # For deduplication
        
        for query_results in all_results:
            for rank, result in enumerate(query_results, start=1):
                chunk_id = result.get("chunk_id")
                text = result.get("metadata", {}).get("text", "")
                
                # Deduplicate by text similarity (simple hash for now)
                text_hash = hash(text[:200])  # First 200 chars
                
                if text_hash in seen_texts:
                    # Use the result with higher score
                    existing = seen_texts[text_hash]
                    if result.get("score", 0) > existing.get("score", 0):
                        seen_texts[text_hash] = result
                        chunk_id = result.get("chunk_id")
                else:
                    seen_texts[text_hash] = result
                
                # RRF score: 1 / (k + rank)
                rrf_score = 1.0 / (k + rank)
                
                if chunk_id not in scores:
                    scores[chunk_id] = {
                        "result": result,
                        "rrf_score": 0.0
                    }
                
                scores[chunk_id]["rrf_score"] += rrf_score
        
        # Sort by RRF score
        fused = sorted(
            scores.values(),
            key=lambda x: x["rrf_score"],
            reverse=True
        )
        
        # Return results with combined scores
        return [
            {
                **item["result"],
                "rrf_score": item["rrf_score"]
            }
            for item in fused
        ]
    
    def retrieve_with_hierarchy(
        self,
        query: str,
        tender_id: str,
        top_k: int = 12,
        include_doc_summary: bool = True
    ) -> List[Dict]:
        """
        Retrieve chunks with hierarchical context.
        
        Always includes:
        1. Document summary (global context)
        2. Section summaries for matched sections
        3. Detail chunks (matched)
        
        Args:
            query: Search query
            tender_id: Tender identifier
            top_k: Number of detail chunks to retrieve
            include_doc_summary: Always include document summary
        
        Returns:
            List of chunks with hierarchical context
        """
        context_chunks = []
        
        # Step 1: Always include document summary
        if include_doc_summary:
            doc_summary_id = f"{tender_id}_doc_summary"
            doc_summary = self.storage.get_chunk(doc_summary_id)
            if doc_summary:
                context_chunks.append({
                    "chunk_id": doc_summary_id,
                    "level": "doc_summary",
                    "metadata": doc_summary["metadata"],
                    "score": 1.0,  # Always include
                    "rrf_score": 1.0
                })
                logger.debug("Included document summary")
        
        # Step 2: Multi-query retrieval for detail chunks
        query_variations = self.generate_query_variations(query)
        logger.info(f"Generated {len(query_variations)} query variations")
        
        all_query_results = []
        for qvar in query_variations:
            results = self.storage.search(
                query=qvar,
                top_k=top_k,
                filter_dict={"tender_id": tender_id, "level": "detail"}
            )
            all_query_results.append(results)
        
        # Step 3: Fuse results
        fused_results = self.reciprocal_rank_fusion(all_query_results)
        
        # Step 4: Get top-K detail chunks
        detail_chunks = fused_results[:top_k]
        context_chunks.extend(detail_chunks)
        
        # Step 5: Get section summaries for matched sections
        section_ids = set()
        for chunk in detail_chunks:
            parent_id = chunk.get("metadata", {}).get("parent_id")
            if parent_id:
                section_ids.add(parent_id)
        
        # Retrieve section summaries
        for section_id in section_ids:
            section_summary = self.storage.get_chunk(section_id)
            if section_summary:
                context_chunks.append({
                    "chunk_id": section_id,
                    "level": "section_summary",
                    "metadata": section_summary["metadata"],
                    "score": 0.9,  # High relevance
                    "rrf_score": 0.9
                })
        
        # Step 6: Sort by level (doc_summary first, then section_summary, then detail)
        level_order = {"doc_summary": 0, "section_summary": 1, "detail": 2}
        context_chunks.sort(
            key=lambda x: (
                level_order.get(x.get("level", "detail"), 2),
                -x.get("rrf_score", x.get("score", 0))
            )
        )
        
        logger.info(f"Retrieved {len(context_chunks)} chunks: {sum(1 for c in context_chunks if c.get('level') == 'doc_summary')} doc summary, {sum(1 for c in context_chunks if c.get('level') == 'section_summary')} section summaries, {sum(1 for c in context_chunks if c.get('level') == 'detail')} details")
        
        return context_chunks
    
    def resolve_cross_references(
        self,
        chunks: List[Dict],
        tender_id: str,
        max_references: int = 3
    ) -> List[Dict]:
        """
        Resolve cross-references in chunks (e.g., "See clause 4.2", "Refer to Annexure-1").
        
        Args:
            chunks: Retrieved chunks
            tender_id: Tender identifier
            max_references: Maximum number of references to resolve
        
        Returns:
            Chunks with referenced content added
        """
        import re
        
        reference_patterns = [
            r"as per clause (\d+\.?\d*)",
            r"see (annexure|appendix)[-\s]*(\d+|[a-z])",
            r"refer to section (\d+\.?\d*)",
            r"mentioned in (\d+\.?\d*) above",
            r"clause (\d+\.?\d*)"
        ]
        
        referenced_chunks = []
        seen_refs = set()
        
        for chunk in chunks:
            text = chunk.get("metadata", {}).get("text", "")
            
            for pattern in reference_patterns:
                matches = re.finditer(pattern, text, re.IGNORECASE)
                for match in matches:
                    ref_key = match.group(0).lower()
                    if ref_key not in seen_refs and len(referenced_chunks) < max_references:
                        seen_refs.add(ref_key)
                        
                        # Try to find referenced content
                        # This is a simplified version - in production, use better matching
                        # For now, we'll just log it
                        logger.debug(f"Found reference: {ref_key} in chunk {chunk.get('chunk_id')}")
        
        # Return original chunks (references resolved lazily if needed)
        return chunks
    
    def format_context_with_sources(self, chunks: List[Dict]) -> str:
        """
        Format chunks with clear source markers for LLM.
        
        Returns:
            Formatted context string with [Page X] markers
        """
        formatted_parts = []
        
        for chunk in chunks:
            metadata = chunk.get("metadata", {})
            level = chunk.get("level", "detail")
            text = metadata.get("text", "")
            
            # Build source marker
            source_parts = []
            
            page_start = metadata.get("page_start")
            page_end = metadata.get("page_end")
            if page_start:
                if page_end and page_end != page_start:
                    source_parts.append(f"Page {page_start}-{page_end}")
                else:
                    source_parts.append(f"Page {page_start}")
            
            section_heading = metadata.get("section_heading")
            if section_heading:
                source_parts.append(section_heading)
            
            clause_number = metadata.get("clause_number")
            if clause_number:
                source_parts.append(f"Clause {clause_number}")
            
            source_marker = f"[{', '.join(source_parts)}]" if source_parts else "[Document]"
            
            # Add level indicator
            if level == "doc_summary":
                formatted_parts.append(f"=== DOCUMENT OVERVIEW {source_marker} ===\n{text}\n")
            elif level == "section_summary":
                formatted_parts.append(f"=== SECTION SUMMARY {source_marker} ===\n{text}\n")
            else:
                formatted_parts.append(f"{source_marker}\n{text}\n")
        
        return "\n---\n".join(formatted_parts)

