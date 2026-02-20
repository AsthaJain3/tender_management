
import re
from typing import Optional, List, Dict
from src.models.tender_details import TenderDetails
from src.utils.logger import setup_logger

logger = setup_logger(__name__)

def derive_structured_facts(details: TenderDetails) -> Dict[str, str]:
    """
    Derive structured facts from tender details with priority logic.

    Priority:
    1. bid_details_table (Structured)
    2. commercial_terms, other_details (Regex)

    Args:
        details: Extracted TenderDetails object

    Returns:
        dict: Derived facts (e.g., {'bid_validity': '180 days', ...})
    """
    facts = {}
    
    # --- Helper: Find value in table by label keywords ---
    def find_in_table(keywords: List[str]) -> Optional[str]:
        if not details.bid_details_table:
            return None
        for row in details.bid_details_table:
            label = str(row.get('label', '')).lower()
            if any(k in label for k in keywords):
                return str(row.get('value', '')).strip()
        return None

    # --- Helper: Find value via Regex in text fields ---
    def find_in_text(patterns: List[str], sources: List[str]) -> Optional[str]:
        for text in sources:
            if not text:
                continue
            for pattern in patterns:
                match = re.search(pattern, text, re.IGNORECASE)
                if match:
                    return match.group(1).strip()
        return None

    # Sources for regex search (priority order)
    text_sources = [
        details.commercial_terms,
        details.other_details,
        details.scope_of_work,
        details.supply_delivery_conditions
    ]

    # --- 1. Bid Validity ---
    validity = find_in_table(['validity', 'bid offer validity'])
    if not validity:
        validity = find_in_text([
            r'validity\s*[:\-]?\s*(\d+\s*days?)',
            r'bid\s*validity\s*[:\-]?\s*(\d+\s*days?)',
            r'offer\s*validity\s*[:\-]?\s*(\d+\s*days?)'
        ], text_sources)
    if validity:
        facts['bid_validity'] = validity

    # --- 2. Technical Bid Opening Date ---
    tech_open = find_in_table(['bid opening date', 'technical bid opening'])
    if not tech_open:
        tech_open = find_in_text([
            r'technical\s*bid\s*opening\s*[:\-]?\s*(\d{1,2}[\-\./]\d{1,2}[\-\./]\d{2,4})',
            r'bid\s*opening\s*date\s*[:\-]?\s*(\d{1,2}[\-\./]\d{1,2}[\-\./]\d{2,4})'
        ], text_sources)
    if tech_open:
        facts['technical_bid_opening_date'] = tech_open

    # --- 3. Financial Bid Opening Date ---
    fin_open = find_in_table(['financial bid opening', 'financial proposal'])
    if not fin_open:
        fin_open = find_in_text([
            r'financial\s*bid\s*opening\s*[:\-]?\s*(\d{1,2}[\-\./]\d{1,2}[\-\./]\d{2,4})',
            r'price\s*bid\s*opening\s*[:\-]?\s*(\d{1,2}[\-\./]\d{1,2}[\-\./]\d{2,4})'
        ], text_sources)
    if fin_open:
        facts['financial_bid_opening_date'] = fin_open

    # --- 4. EMD Amount ---
    emd = find_in_table(['emd amount', 'earnest money'])
    if not emd:
        emd = find_in_text([
            r'emd\s*amount\s*[:\-]?\s*([₹\d,]+\.?\d*)',
            r'earnest\s*money\s*[:\-]?\s*([₹\d,]+\.?\d*)'
        ], text_sources)
    if emd:
        facts['emd_amount'] = emd

    # --- 5. Tender Value ---
    val = find_in_table(['tender value', 'estimated value', 'project cost'])
    if not val:
        val = find_in_text([
            r'tender\s*value\s*[:\-]?\s*([₹\d,]+\.?\d*)',
            r'estimated\s*cost\s*[:\-]?\s*([₹\d,]+\.?\d*)'
        ], text_sources)
    if val:
        facts['tender_value'] = val

    # --- 6. Warranty Period ---
    warranty = find_in_table(['warranty', 'guarantee period'])
    if not warranty:
        # Check specific warranty field first
        if details.warranty_cmc:
            w_match = find_in_text([
                r'warranty\s*[:\-]?\s*(\d+\s*(?:years?|months?))',
                r'guarantee\s*[:\-]?\s*(\d+\s*(?:years?|months?))'
            ], [details.warranty_cmc])
            if w_match:
                warranty = w_match
        
        if not warranty:
            warranty = find_in_text([
                r'warranty\s*[:\-]?\s*(\d+\s*(?:years?|months?))',
                r'guarantee\s*[:\-]?\s*(\d+\s*(?:years?|months?))'
            ], text_sources)
    if warranty:
        facts['warranty_period'] = warranty

    logger.info(f"Derived facts: {list(facts.keys())}")
    return facts
