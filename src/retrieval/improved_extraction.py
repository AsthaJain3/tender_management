"""
Improved Extraction with Field-wise QA and Source Attribution

Features:
- Field-specific questions
- Per-field LLM extraction
- Source attribution (page numbers)
- Adaptive strategy (full-doc vs RAG)
"""

import json
import re
from typing import Dict, List, Optional
from openai import OpenAI
from src.pdf_ingestion.improved_storage import ImprovedStorage
from src.retrieval.improved_retriever import ImprovedRetriever
from src.models.tender_details import TenderDetails
from src.utils.logger import setup_logger
from src.config import config

logger = setup_logger(__name__)


# Field definitions with specific questions - Streamlined core fields
FIELD_DEFINITIONS = {
    "scope_of_work": {
        "question": "What is the exact scope of work? Include: service/product description, quantities, locations, specific tasks, installation requirements, and commissioning requirements. If scope is in an attached document, mention the filename.",
        "fallback_sections": ["scope", "description", "overview", "work", "installation", "commissioning"]
    },
    "technical_specification": {
        "question": "What are the technical specifications? Include: item details, model/brand requirements, standards to comply with, specific parameters, equipment type, capacity, model, make, and quantity.",
        "fallback_sections": ["technical", "specification", "requirements", "spec", "equipment", "machine"]
    },
    "eligibility_criteria": {
        "question": "Who can bid? Include: seller type restrictions, experience requirements, certifications needed, financial requirements (turnover, net worth), exemptions available (MSE/Startup), and registration requirements.",
        "fallback_sections": ["eligibility", "qualification", "bidder", "experience", "certification", "financial"]
    },
    "supply_delivery_conditions": {
        "question": "What are the supply and delivery conditions? Include: delivery location, consignee details, timeline/schedule, quantity variations allowed, inspection requirements, logistics responsibilities (packing, forwarding, installation readiness). Do NOT repeat detailed warranty/CMC terms here.",
        "fallback_sections": ["supply", "delivery", "consignee", "shipping", "schedule", "timeline", "inspection"]
    },
    "commercial_terms": {
        "question": "What are the commercial terms? Include: tender price or estimated value, EMD amount and type, payment terms and schedule, payment milestones, contract terms, penalties, guarantees, insurance requirements, and any price format (reverse auction, BOQ, rate contract). Do NOT repeat detailed warranty/CMC terms here.",
        "fallback_sections": ["commercial", "terms", "contract", "conditions", "price", "value", "emd", "payment", "billing", "invoice"]
    },
    "warranty_cmc": {
        "question": "What are the warranty and CMC/AMC terms? Include: warranty period (in years/months), whether warranty is on-site or off-site, what is covered (parts, labour, consumables), response/repair times, CMC/AMC duration after warranty, whether CMC is mandatory or optional, what is covered in CMC/AMC, who provides spares, and any pricing/percentage guidance mentioned.",
        "fallback_sections": ["warranty", "guarantee", "maintenance", "service", "cmc", "amc", "after-sales", "support"]
    },
    "other_details": {
        "question": "What other relevant information is in the tender document? Include: special conditions, deviations policy, contact information, or any other details not covered above.",
        "fallback_sections": ["other", "additional", "miscellaneous", "special", "conditions", "deviations"]
    }
}

# Field batches for efficient LLM calls (not currently used directly but kept for future optimisation)
FIELD_BATCHES = [
    ["scope_of_work", "technical_specification"],
    ["eligibility_criteria", "supply_delivery_conditions"],
    ["commercial_terms", "warranty_cmc"],
    ["other_details"]
]


class ImprovedExtraction:
    """Improved extraction with field-wise QA and source attribution"""
    
    def __init__(
        self,
        storage: ImprovedStorage,
        retriever: ImprovedRetriever,
        openai_api_key: Optional[str] = None
    ):
        """Initialize improved extraction"""
        self.storage = storage
        self.retriever = retriever
        self.openai_api_key = openai_api_key or config.llm.api_key
        if not self.openai_api_key:
            raise ValueError("OpenAI API key is required")
        
        self.openai_client = OpenAI(api_key=self.openai_api_key)
    
    def _extract_bid_details_table(self, markdown_text: str) -> List[Dict[str, str]]:
        """
        Extract key-value pairs from the 'Bid Details' table in a deterministic way.
        Focuses on two-column tables with potentially bilingual labels.
        """
        if not markdown_text:
            return []

        extracted_rows = []
        
        # Keys commonly found in the Bid Details table (to identify the correct table)
        known_keys = [
            "Bid Number", "Bid Validity", "Bid Opening", "Offer Validity", 
            "Department Name", "Organisation Name", "Ministry Name",
            "Item Category", "Project Experience", "Turnover", "EMD"
        ]
        
        # We process the text line by line to find markdown tables
        lines = markdown_text.split('\n')
        
        # Group valid 2-column rows into "tables" (consecutive rows)
        captured_tables = []
        current_table = []
        
        for line in lines:
            line = line.strip()
            # Check for table row (must start and end with pipe, or similar markdown table structure)
            if not line.startswith('|'):
                if current_table:
                    captured_tables.append(current_table)
                    current_table = []
                continue
            
            # Split by pipe
            cells = [c.strip() for c in line.split('|')]
            
            # Standard markdown table row: | col1 | col2 | -> ['', 'col1', 'col2', ''] (length 4 minimum)
            if len(cells) < 3: 
                continue
                
            # Assume Col 1 = Label, Col 2 = Value. 
            # Note: cells[0] is empty string if line starts with |
            # cells[1] is first column content
            # cells[2] is second column content
            
            # Adjust index if necessary based on split result
            if cells[0] == '':
                if len(cells) < 3: continue # minimal | c1 | c2 is 3 parts (allows missing trailing pipe)
                raw_label = cells[1]
                raw_value = cells[2]
            else:
                # Case: col1 | col2 
                raw_label = cells[0]
                raw_value = cells[1]

            # Skip separator lines |---|---|
            if '---' in raw_label:
                continue
            
            # Skip empty labels
            if not raw_label.replace('*','').strip():
                continue

            current_table.append((raw_label, raw_value))
            
        if current_table:
            captured_tables.append(current_table)
            
        # Find the best table (most matches with known keys)
        best_table = []
        max_matches = 0
        
        for table in captured_tables:
            matches = 0
            temp_rows = []
            for label, value in table:
                # Clean label - extract English part if bilingual (e.g. "Hindi / English")
                clean_label = label
                if '/' in label:
                    # Take the last part as it's usually the English one in GeM documents
                    parts = label.split('/')
                    clean_label = parts[-1].strip()
                
                # Remove markdown bold/italic
                clean_label = clean_label.replace('**', '').replace('*', '').strip()
                clean_value = value.replace('**', '').replace('*', '').strip()
                
                # Check if this looks like a known key
                if any(k.lower() in clean_label.lower() for k in known_keys):
                    matches += 1
                
                temp_rows.append({"label": clean_label, "value": clean_value})
            
            if matches > max_matches:
                max_matches = matches
                best_table = temp_rows

        # Threshold: Table must have at least 1 known key to be considered the "Bid Details" table
        if max_matches >= 1:
            return best_table
            
        return []

    def extract_field_full_doc(
        self,
        full_markdown: str,
        field_name: str,
        field_config: Dict
    ) -> Dict:
        """
        Extract field using full document (for documents < 80K tokens).
        
        Returns:
            Dictionary with answer and sources
        """
        try:
            question = field_config["question"]
            
            prompt = f"""You are extracting specific information from a tender document.

DOCUMENT:
{full_markdown[:60000]}

TASK: Extract the following field.

FIELD: {field_name}
QUESTION: {question}

RULES:
1. Extract ONLY information relevant to this specific field
2. Be concrete and specific - include numbers, names, dates, locations
3. If the information is in an attached/referenced document, say: "Details in attached document: [filename]"
4. If genuinely not present, return null
5. Ignore generic policy text unless it directly answers the question
6. Format as bullet points for multiple items
7. After each fact, cite the source in brackets: [Page X] or [Section: Y] if you can infer it

ANSWER:"""
            
            response = self.openai_client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {
                        "role": "system",
                        "content": "You are an expert at extracting structured information from tender documents. Return clean, concise answers with source citations."
                    },
                    {"role": "user", "content": prompt}
                ],
                temperature=0.0
            )
            
            answer = response.choices[0].message.content.strip()
            
            return {
                "answer": answer if answer.lower() not in ["null", "not found", "not specified"] else None,
                "method": "full_doc",
                "sources": []  # Full doc doesn't have granular sources
            }
            
        except Exception as e:
            logger.error(f"Full-doc extraction failed for {field_name}: {e}", exc_info=True)
            return {"answer": None, "method": "full_doc", "error": str(e)}
    
    def extract_field_rag(
        self,
        query: str,
        tender_id: str,
        field_name: str,
        field_config: Dict,
        top_k: int = 15
    ) -> Dict:
        """
        Extract field using RAG retrieval.
        
        Returns:
            Dictionary with answer, sources, and method
        """
        try:
            # Retrieve with hierarchy
            chunks = self.retriever.retrieve_with_hierarchy(
                query=query,
                tender_id=tender_id,
                top_k=top_k
            )
            
            if not chunks:
                return {"answer": None, "method": "rag", "sources": []}
            
            # Format context with sources
            context = self.retriever.format_context_with_sources(chunks)
            
            # Extract sources
            sources = []
            for chunk in chunks:
                metadata = chunk.get("metadata", {})
                page_start = metadata.get("page_start")
                section_heading = metadata.get("section_heading")
                
                if page_start:
                    sources.append({
                        "page": page_start,
                        "section": section_heading,
                        "clause": metadata.get("clause_number")
                    })
            
            # LLM extraction
            question = field_config["question"]
            
            prompt = f"""You are extracting specific information from a tender document.

CONTEXT (with source references):
{context}

QUESTION: {question}

INSTRUCTIONS:
1. Answer the question based ONLY on the provided context
2. After each fact, cite the source in brackets: [Page X] or [Section: Y]
3. If information is not in the context, return null
4. Be concrete and specific - include numbers, names, dates, locations
5. Format as bullet points for multiple items
6. Ignore generic policy text unless it directly answers the question

ANSWER:"""
            
            response = self.openai_client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {
                        "role": "system",
                        "content": "You are an expert at extracting structured information from tender documents. Return clean, concise answers with source citations."
                    },
                    {"role": "user", "content": prompt}
                ],
                temperature=0.0
            )
            
            answer = response.choices[0].message.content.strip()
            
            return {
                "answer": answer if answer.lower() not in ["null", "not found", "not specified"] else None,
                "method": "rag",
                "sources": sources
            }
            
        except Exception as e:
            logger.error(f"RAG extraction failed for {field_name}: {e}", exc_info=True)
            return {"answer": None, "method": "rag", "error": str(e)}
    
    def extract_all_fields(
        self,
        tender_id: str,
        use_full_doc: bool = True
    ) -> TenderDetails:
        """
        Extract all fields using adaptive strategy.
        
        Args:
            tender_id: Tender identifier
            use_full_doc: Whether to try full-doc extraction first
        
        Returns:
            TenderDetails object
        """
        # Check if we have full document
        doc = self.storage.get_document(tender_id)
        full_markdown = None
        token_count = None
        
        if doc:
            full_markdown = doc.get("full_markdown")
            token_count = doc.get("token_count", 0)
        
        # Decide strategy
        use_full_doc_strategy = (
            use_full_doc and
            full_markdown and
            token_count and
            token_count < 80000  # ~80K tokens threshold
        )
        
        if use_full_doc_strategy:
            logger.info(f"Using full-doc extraction (token_count: {token_count:.0f})")
        else:
            logger.info(f"Using RAG extraction (token_count: {token_count or 'unknown'})")
        
        # Extract fields
        all_answers = {}
        all_sources = {}
        sections_found = []
        
        for field_name, field_config in FIELD_DEFINITIONS.items():
            try:
                query = f"What is the {field_name.replace('_', ' ')}?"
                
                if use_full_doc_strategy and full_markdown:
                    result = self.extract_field_full_doc(
                        full_markdown=full_markdown,
                        field_name=field_name,
                        field_config=field_config
                    )
                else:
                    result = self.extract_field_rag(
                        query=query,
                        tender_id=tender_id,
                        field_name=field_name,
                        field_config=field_config
                    )
                
                if result.get("answer"):
                    all_answers[field_name] = result["answer"]
                    all_sources[field_name] = result.get("sources", [])
                    sections_found.append(field_name)
                    logger.info(f"✓ Extracted {field_name} using {result.get('method', 'unknown')}")
                
            except Exception as e:
                logger.warning(f"Failed to extract {field_name}: {e}", exc_info=True)
                continue
        
        # Determine extraction method
        extraction_method = "full_doc" if use_full_doc_strategy else "rag"
        if not all_answers:
            extraction_method = "error"
        
        # Custom Extraction: Bid Details Table (Deterministic)
        if full_markdown:
            bid_details_table = self._extract_bid_details_table(full_markdown)
            if bid_details_table:
                all_answers['bid_details_table'] = bid_details_table
                logger.info(f"✓ Extracted {len(bid_details_table)} rows from Bid Details table")

        # Migrate old field names to new streamlined structure

        all_answers = self._migrate_old_fields(all_answers)
        
        # Build TenderDetails
        return TenderDetails(
            **all_answers,
            extraction_method=extraction_method,
            sections_found=sections_found
        )
    
    def _migrate_old_fields(self, answers: Dict) -> Dict:
        """Migrate old field names to new streamlined structure for backward compatibility"""
        
        migrated = {}
        
        # Scope of Work: Combine scope_of_work + installation_requirements
        scope_parts = []
        if answers.get('scope_of_work'):
            scope_parts.append(answers['scope_of_work'])
        if answers.get('installation_requirements'):
            scope_parts.append(f"\n\nInstallation Requirements:\n{answers['installation_requirements']}")
        if scope_parts:
            migrated['scope_of_work'] = '\n\n'.join(scope_parts)
        
        # Technical Specification: Combine technical_specification + equipment_technical_specification
        tech_parts = []
        if answers.get('technical_specification'):
            tech_parts.append(answers['technical_specification'])
        if answers.get('equipment_technical_specification'):
            tech_parts.append(f"\n\nEquipment Specifications:\n{answers['equipment_technical_specification']}")
        if tech_parts:
            migrated['technical_specification'] = '\n\n'.join(tech_parts)
        
        # Eligibility Criteria: Keep as is
        if answers.get('eligibility_criteria'):
            migrated['eligibility_criteria'] = answers['eligibility_criteria']
        
        # Supply & Delivery: Combine supply_condition + delivery_schedule
        supply_parts = []
        if answers.get('supply_condition'):
            supply_parts.append(answers['supply_condition'])
        if answers.get('delivery_schedule'):
            supply_parts.append(f"\n\nDelivery Schedule:\n{answers['delivery_schedule']}")
        # Also handle old field name
        if answers.get('supply_delivery_conditions'):
            supply_parts.append(answers['supply_delivery_conditions'])
        if supply_parts:
            migrated['supply_delivery_conditions'] = '\n\n'.join(supply_parts)
        
        # Commercial Terms: Combine tender_price + payment_terms + commercial_terms
        commercial_parts = []
        if answers.get('tender_price'):
            commercial_parts.append(f"Tender Price/Estimated Value:\n{answers['tender_price']}")
        if answers.get('payment_terms'):
            commercial_parts.append(f"\n\nPayment Terms:\n{answers['payment_terms']}")
        if answers.get('commercial_terms'):
            commercial_parts.append(f"\n\nCommercial Terms:\n{answers['commercial_terms']}")
        if commercial_parts:
            migrated['commercial_terms'] = '\n\n'.join(commercial_parts)
        
        # Warranty & CMC/AMC: Combine warranty_period and any maintenance fields
        warranty_parts = []
        if answers.get('warranty_period'):
            warranty_parts.append(f"Warranty Period:\n{answers['warranty_period']}")
        if answers.get('warranty_terms'):
            warranty_parts.append(f"\n\nWarranty Terms:\n{answers['warranty_terms']}")
        if answers.get('cmc_amc'):
            warranty_parts.append(f"\n\nCMC/AMC Details:\n{answers['cmc_amc']}")
        if answers.get('warranty_cmc'):
            warranty_parts.append(answers['warranty_cmc'])
        if warranty_parts:
            migrated['warranty_cmc'] = '\n\n'.join(warranty_parts)
        
        # Other Details: Keep as is
        if answers.get('other_details'):
            migrated['other_details'] = answers['other_details']
        
        # Persist extracted table
        if answers.get('bid_details_table'):
            migrated['bid_details_table'] = answers['bid_details_table']
        
        return migrated

