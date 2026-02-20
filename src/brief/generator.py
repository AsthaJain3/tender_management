"""Generate structured Tender Brief for Prima Facie Scrutiny decision-making"""

from typing import Optional, Dict
from datetime import datetime
import re
import ast
import json
from openai import OpenAI
from src.models.bid import Bid
from src.models.tender_details import TenderDetails
from src.models.tender_brief import TenderBrief, Recommendation, RiskLevel
from src.config import config
from src.utils.logger import setup_logger
from src.normalization.derive_structured_facts import derive_structured_facts
from src.prima_facie.enhance_extraction import enhance_bid_details_table
from src.brief.prompts import (
    SYSTEM_INSTRUCTIONS,
    build_unified_prompt
)

# ==========================================================
# DETERMINISTIC AUTOpopulation PATCH (ENTERPRISE FINAL)
# ==========================================================

def _normalize_label(label: str) -> str:
    """Normalize table labels for matching"""
    if not label:
        return ""
    label = label.lower()
    label = re.sub(r"[^a-z0-9 ]", " ", label)
    return " ".join(label.split())


def _extract_from_bid_table(details: dict) -> dict:
    """
    Deterministically extract critical structured fields
    from bid_details_table.

    This removes dependency on LLM mapping.
    """

    table = details.get("bid_details_table", [])
    if not table:
        return {}

    extracted = {}

    for row in table:
        label = _normalize_label(row.get("label", ""))
        value = row.get("value", "").strip()

        if not value:
            continue

        # -------- EMD --------
        if "emd" in label or "earnest" in label:
            extracted["emd_amount"] = value

        # -------- Tender Value --------
        if "estimated bid value" in label or "tender value" in label:
            extracted["tender_value"] = value

        # -------- Bid Validity --------
        if "bid validity" in label or "offer validity" in label:
            extracted["bid_validity"] = value

        # -------- Dates --------
        if "bid start" in label:
            extracted["bid_start_date"] = value

        if "bid end" in label:
            extracted["bid_end_date"] = value

        if "opening date" in label:
            extracted["bid_opening_date"] = value

        # -------- Organisation --------
        if "organisation" in label or "department" in label:
            extracted["organisation"] = value

        # -------- MII --------
        if "mii" in label or "make in india" in label or "local content" in label:
            extracted["mii_requirement"] = value

    return extracted


def apply_deterministic_autopopulation(bid: dict, details: dict):
    """
    Inject deterministic values into bid BEFORE prompt generation.
    """

    extracted = _extract_from_bid_table(details)

    if not extracted:
        return bid

    # Merge into bid safely
    bid = dict(bid)

    bid.setdefault("autofill", {})
    bid.setdefault("autofill", {})
    bid["autofill"].update(extracted)

    return bid


def autopopulate_structured_fields(brief_json: dict, details: dict):
    """
    Deterministically populate missing structured fields from available data sources.
    Run this AFTER LLM generation to fix "Not specified" values.
    """
    if "tender_details_structured" not in brief_json:
        brief_json["tender_details_structured"] = {}
    
    ts = brief_json["tender_details_structured"]
    
    if "bid_timeline" not in ts:
        ts["bid_timeline"] = {}
        
    if "commercial_analysis" not in brief_json:
        brief_json["commercial_analysis"] = {}
        
    # --- Source Data ---
    bid_details_table = details.get("bid_details_table", [])
    commercial_text = details.get("commercial_terms", "")
    other_text = details.get("other_details", "")
    
    # Combined text for regex
    full_text = f"{commercial_text} \n {other_text}"
    
    # --- Helper: Find value in Table ---
    def find_in_table(keys):
        for row in bid_details_table:
            lbl = _normalize_label(row.get("label", ""))
            if any(k in lbl for k in keys):
                return row.get("value", "").strip()
        return None

    # --- Helper: Find value via Regex ---
    def find_via_regex(pattern):
        m = re.search(pattern, full_text, re.IGNORECASE)
        return m.group(1).strip() if m else None

    # -------------------------------------------------------
    # 1. Bid Validity
    # -------------------------------------------------------
    val = ts["bid_timeline"].get("bid_validity")
    if not val or val.lower() in ["not specified", "not available", "none", ""]:
        # Try table
        found = find_in_table(["bid validity", "offer validity"])
        # Try regex
        if not found:
            found = find_via_regex(r"Bid Offer Validity\s*[:|-]?\s*(\d+\s*(?:day|days|month|months)?)")
        
        if found:
            ts["bid_timeline"]["bid_validity"] = found
            # Also update snapshot
            if "executive_bid_snapshot" in brief_json:
                brief_json["executive_bid_snapshot"]["bid_validity"] = found

    # -------------------------------------------------------
    # 2. Contract Period / Duration
    # -------------------------------------------------------
    val = brief_json.get("executive_bid_snapshot", {}).get("contract_duration")
    if not val or val.lower() in ["not specified", "not available", "none", ""]:
        # Try table
        found = find_in_table(["contract period", "contract duration"])
        # Try regex
        if not found:
            found = find_via_regex(r"Contract Period\s*[:|-]?\s*(\d+\s*(?:month|months|year|years)?)")
            
        if found and "executive_bid_snapshot" in brief_json:
            brief_json["executive_bid_snapshot"]["contract_duration"] = found

    # -------------------------------------------------------
    # 3. EMD Amount
    # -------------------------------------------------------
    val = brief_json.get("commercial_analysis", {}).get("emd_requirements")
    if not val or val.lower() in ["not specified", "not available", "none", ""]:
        # Try table
        found = find_in_table(["emd amount", "earnest money"])
        # Try regex
        if not found:
             found = find_via_regex(r"EMD Amount\s*[:|-]?\s*([\d,]+)")
        
        if found:
            brief_json["commercial_analysis"]["emd_requirements"] = found
            if "executive_bid_snapshot" in brief_json:
                brief_json["executive_bid_snapshot"]["emd_summary"] = found

    # -------------------------------------------------------
    # 4. Tender Value
    # -------------------------------------------------------
    val = brief_json.get("commercial_analysis", {}).get("estimated_value")
    if not val or val.lower() in ["not specified", "not available", "none", ""]:
        found = find_in_table(["estimated bid value", "tender value"])
        if found:
            brief_json["commercial_analysis"]["estimated_value"] = found
            if "executive_bid_snapshot" in brief_json:
                brief_json["executive_bid_snapshot"]["tender_value"] = found

    # -------------------------------------------------------
    # 5. ePBG Percentage
    # -------------------------------------------------------
    # Add to commercial analysis if missing
    if "guarantees" not in brief_json["commercial_analysis"]:
         brief_json["commercial_analysis"]["guarantees"] = "Not specified"
         
    val = brief_json["commercial_analysis"]["guarantees"]
    if val.lower() in ["not specified", "not available", "none", ""]:
        found = find_via_regex(r"(ePBG Percentage\s*[:|-]?\s*\d+\.?\d*\s*%)")
        if found:
            brief_json["commercial_analysis"]["guarantees"] = found

    # -------------------------------------------------------
    # 6. MSE Exemption
    # -------------------------------------------------------
    if "exemptions_and_relaxations" not in brief_json.get("compliance_analysis", {}):
         if "compliance_analysis" not in brief_json: brief_json["compliance_analysis"] = {}
         brief_json["compliance_analysis"]["exemptions_and_relaxations"] = "Not specified"

    val = brief_json["compliance_analysis"]["exemptions_and_relaxations"]
    if val.lower() in ["not specified", "not available", "none", ""]:
         found = find_via_regex(r"(MSE Exemption\s*for\s*(?:Years of Experience|Turnover).*?Yes)")
         if not found:
             found = find_via_regex(r"(MSE Exemption.*?Yes)")
             
         if found:
             brief_json["compliance_analysis"]["exemptions_and_relaxations"] = found

    return brief_json


    return brief_json


def build_structured_snapshot(bid: dict, details: dict) -> dict:
    """
    Build a STRICT HARD-LOCKED snapshot of factual data.
    Source: Bid Details Table + Regex on Text + Autofill.
    
    This snapshot is passed to LLM as the AUTHORITATIVE source.
    """
    snapshot = {
        "bid_validity": "Information not found in tender clauses",
        "contract_period": "Information not found in tender clauses",
        "emd_amount": "Information not found in tender clauses",
        "tender_value": "Information not found in tender clauses",
        "bid_type": "Information not found in tender clauses",
        "epbg_details": "Information not found in tender clauses",
        "mse_details": "Information not found in tender clauses",
        "advisory_bank": "Information not found in tender clauses"
    }

    # 1. Start with Autofill (from Table)
    autofill = bid.get("autofill", {})
    
    if autofill.get("bid_validity"): snapshot["bid_validity"] = autofill["bid_validity"]
    if autofill.get("contract_duration"): snapshot["contract_period"] = autofill["contract_duration"]
    if autofill.get("emd_amount"): snapshot["emd_amount"] = autofill["emd_amount"]
    if autofill.get("tender_value"): snapshot["tender_value"] = autofill["tender_value"]
    if autofill.get("mii_requirement"): snapshot["mse_details"] = autofill["mii_requirement"] # Initial guess

    # 2. Regex Fallback (Same logic as autopopulate)
    bid_details_table = details.get("bid_details_table", [])
    commercial_text = details.get("commercial_terms", "")
    other_text = details.get("other_details", "")
    full_text = f"{commercial_text} \n {other_text}"

    def find_via_regex(pattern):
        m = re.search(pattern, full_text, re.IGNORECASE)
        return m.group(1).strip() if m else None

    # Bid Validity
    if snapshot["bid_validity"].startswith("Information not"):
        val = find_via_regex(r"Bid Offer Validity\s*[:|-]?\s*(\d+\s*(?:day|days|month|months)?)")
        if val: snapshot["bid_validity"] = val

    # Contract Period
    if snapshot["contract_period"].startswith("Information not"):
        val = find_via_regex(r"Contract Period\s*[:|-]?\s*(\d+\s*(?:month|months|year|years)?)")
        if val: snapshot["contract_period"] = val

    # EMD
    if snapshot["emd_amount"].startswith("Information not"):
        val = find_via_regex(r"EMD Amount\s*[:|-]?\s*([\d,]+)")
        if val: snapshot["emd_amount"] = val

    # ePBG
    val = find_via_regex(r"(ePBG Percentage\s*[:|-]?\s*\d+\.?\d*\s*%)")
    if val: snapshot["epbg_details"] = val

    # MSE
    val = find_via_regex(r"(MSE Exemption\s*for\s*(?:Years of Experience|Turnover).*?Yes)")
    if not val: val = find_via_regex(r"(MSE Exemption.*?Yes)")
    if val: snapshot["mse_details"] = val

    # Advisory Bank
    val = find_via_regex(r"Advisory Bank\s*[:|-]?\s*(.+)")
    if val: snapshot["advisory_bank"] = val

    return snapshot


logger = setup_logger(__name__)


class TenderBriefGenerator:
    """Generate structured tender brief for internal decision-making"""
    
    def __init__(self, openai_api_key: Optional[str] = None):
        """Initialize brief generator
        
        Args:
            openai_api_key: OpenAI API key (defaults to config)
        """
        self.openai_api_key = openai_api_key or config.llm.api_key
        if not self.openai_api_key:
            raise ValueError("OpenAI API key is required. Set OPENAI_API_KEY environment variable.")
        self.client = OpenAI(api_key=self.openai_api_key)
    
    def generate_brief(
        self,
        bid: Bid,
        details: TenderDetails
    ) -> TenderBrief:
        """
        Generate structured tender brief for Prima Facie Scrutiny.
        
        Args:
            bid: Bid information from search
            details: Extracted tender details from PDF
            
        Returns:
            TenderBrief object with analysis and recommendation
        """
        logger.info(f"Generating tender brief for: {bid.bid_number}")
        
        # VALIDATION: Check for data integrity (SSOT check)
        # If the bid_details_table was extracted but is missing here, it means we have a breakage in the pipeline
        if details.bid_details_table and len(details.bid_details_table) > 0:
             logger.info(f"Brief Generator: Found {len(details.bid_details_table)} rows in bid_details_table.")
        else:
             logger.warning(f"Brief Generator: bid_details_table is empty/missing for {bid.bid_number}. This might indicate data loss or extraction failure.")
             
        # Check critical fields to ensure we aren't working with a hollow object
        if not details.commercial_terms and not details.other_details:
             logger.warning("Brief Generator: Critical fields (commercial_terms, other_details) are empty. The brief may be incomplete.")
        
        # Combine bid and details data
        # --- Inject Derived Facts ---
        details.derived_facts = derive_structured_facts(details)
        
        # --- Enhance sparse details (GeM standards) ---
        details = enhance_bid_details_table(details)
        
        combined_data = self._combine_data(bid, details)
        
        # Generate brief using LLM
        brief_dict = self._generate_with_llm_unified(combined_data)
        
        # Add metadata
        brief_dict['tender_id'] = bid.bid_number
        brief_dict['generated_at'] = datetime.now().isoformat()
        
        # Convert to TenderBrief model
        brief = TenderBrief(**brief_dict)
        
        logger.info(f"Brief generated successfully. Recommendation: {brief.recommendation.value}")
        return brief
    
    def _combine_data(self, bid: Bid, details: TenderDetails) -> dict:
        """Combine Bid and TenderDetails into structured data"""
        
        # Convert bid to dict (handle enums)
        bid_dict = bid.model_dump()
        if hasattr(bid.status, 'value'):
            bid_dict['status'] = bid.status.value
        if bid.bid_type and hasattr(bid.bid_type, 'value'):
            bid_dict['bid_type'] = bid.bid_type.value
        
        # Convert details to dict
        details_dict = details.model_dump()
        
        return {
            "bid": bid_dict,
            "details": details_dict
        }
    
    def _generate_with_llm_unified(self, data: dict) -> dict:
        """Generate brief using GPT-4o-mini with a SINGLE structured call for speed."""
        try:
            # Generate unified brief in one shot
            brief_dict = self._generate_unified_brief(data)
            
            # Normalize first
            brief_dict = self._normalize_brief(brief_dict)
            
            # Inject RA number if missing (using the text details from input data)
            brief_dict = self._inject_ra_number_if_missing(brief_dict, data["details"])
            
            # --- Inject Derived Facts into Brief ---
            if 'derived_facts' in data['details']:
                derived = data['details']['derived_facts']
                
                # Update tender_info with correct timeline/commercials
                if 'tender_info' not in brief_dict:
                    brief_dict['tender_info'] = {}

                # Dates
                if derived.get('technical_bid_opening_date'):
                    brief_dict['tender_info']['technical_opening_date'] = derived['technical_bid_opening_date']
                if derived.get('financial_bid_opening_date'):
                    brief_dict['tender_info']['financial_opening_date'] = derived['financial_bid_opening_date']
                
                # Commercials
                if 'commercial_analysis' not in brief_dict:
                    brief_dict['commercial_analysis'] = {}
                if isinstance(brief_dict['commercial_analysis'], dict):
                    if derived.get('emd_amount'):
                        brief_dict['commercial_analysis']['emd_amount'] = derived['emd_amount']
                    if derived.get('tender_value'):
                        brief_dict['commercial_analysis']['tender_value'] = derived['tender_value']
                
                # Timeline / Validity
                if 'tender_details_structured' not in brief_dict:
                    brief_dict['tender_details_structured'] = {}
                if 'bid_timeline' not in brief_dict['tender_details_structured']:
                    brief_dict['tender_details_structured']['bid_timeline'] = {}
                
                if derived.get('bid_validity'):
                    brief_dict['tender_details_structured']['bid_timeline']['bid_validity'] = derived['bid_validity']

            return brief_dict
        
        except Exception as e:
            logger.error(f"Failed to generate unified brief: {e}", exc_info=True)
            # Fallback to basic brief
            return self._generate_fallback_brief(data)
    
    def _generate_unified_brief(self, data: dict) -> dict:
        """Single LLM call – generate ALL sections (1-10) at once."""
        bid = data["bid"]
        details = data["details"]
        
        logger.info(f"Generating unified brief for {bid.get('bid_number')}")

        # --- Deterministic Autopopulation ---
        bid = apply_deterministic_autopopulation(bid, details)
        
        # --- BUILD HARD-LOCKED SNAPSHOT ---
        snapshot = build_structured_snapshot(bid, details)
        # ------------------------------------

        prompt = build_unified_prompt(bid, details, snapshot)
        
        response = self.client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {
                    "role": "system",
                    "content": "You are a SENIOR GeM TENDER ANALYST. Extract factual data with extreme precision. Return pure JSON."
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            temperature=0.1,
            max_tokens=6000,
            response_format={"type": "json_object"}
        )
        
        brief = json.loads(response.choices[0].message.content)
        
        # --- ENTERPRISE POST-PROCESSING PATCH ---
        # Apply the snapshot values to the brief (Strict Consistency)
        if snapshot["bid_validity"] != "Information not found in tender clauses":
             if "tender_details_structured" not in brief: brief["tender_details_structured"] = {}
             if "bid_timeline" not in brief["tender_details_structured"]: brief["tender_details_structured"]["bid_timeline"] = {}
             brief["tender_details_structured"]["bid_timeline"]["bid_validity"] = snapshot["bid_validity"]
             
             if "executive_bid_snapshot" not in brief: brief["executive_bid_snapshot"] = {}
             brief["executive_bid_snapshot"]["bid_validity"] = snapshot["bid_validity"]
             
        if snapshot["contract_period"] != "Information not found in tender clauses":
             if "executive_bid_snapshot" not in brief: brief["executive_bid_snapshot"] = {}
             brief["executive_bid_snapshot"]["contract_duration"] = snapshot["contract_period"]

        if snapshot["emd_amount"] != "Information not found in tender clauses":
             if "commercial_analysis" not in brief: brief["commercial_analysis"] = {}
             brief["commercial_analysis"]["emd_requirements"] = snapshot["emd_amount"]
             
             if "executive_bid_snapshot" not in brief: brief["executive_bid_snapshot"] = {}
             brief["executive_bid_snapshot"]["emd_summary"] = snapshot["emd_amount"]

        # Run legacy autopopulate as a safety net for things not in snapshot
        brief = autopopulate_structured_fields(brief, details)
        # ----------------------------------------
        
        return brief
    
    def _inject_ra_number_if_missing(self, brief_dict: dict, details_dict: dict) -> dict:
        """
        Robustly find RA Number in text details if missing in structured brief.
        Strategies:
        1. Check 'RA Number' in commercial_terms/other_details via Regex
        2. Inject into brief_dict['tender_details_structured']['reference_numbers']['rfp_reference']
        """
        import re
        
        # 1. Get current value
        ts = brief_dict.get('tender_details_structured', {})
        refs = ts.get('reference_numbers', {})
        current_ref = refs.get('rfp_reference')
        
        # 2. If already valid RA number, skip
        if current_ref and 'GEM/' in str(current_ref) and '/R/' in str(current_ref):
            return brief_dict

        # 3. Search in text details
        # Pattern: GEM/YYYY/R/NUMBER
        ra_pattern = r'(GEM/\d{4}/R/\d+)'
        
        candidates = []
        # Check specific locations
        sources = [
            details_dict.get('commercial_terms'),
            details_dict.get('other_details'),
            str(details_dict.get('bid_details_table', ''))
        ]
        
        for text in sources:
            if not text: continue
            match = re.search(ra_pattern, str(text))
            if match:
                candidates.append(match.group(1))
        
        # 4. Update if found
        if candidates:
            # Use the first match
            ra_number = candidates[0]
            logger.info(f"Regex extracted RA Number from text: {ra_number}")
            
            # Ensure structure exists
            if 'tender_details_structured' not in brief_dict:
                brief_dict['tender_details_structured'] = {}
            if 'reference_numbers' not in brief_dict['tender_details_structured']:
                 brief_dict['tender_details_structured']['reference_numbers'] = {}
            
            # Set it
            brief_dict['tender_details_structured']['reference_numbers']['rfp_reference'] = ra_number
            
            # Also update tender_info for good measure (used by some views)
            if 'tender_info' not in brief_dict:
                brief_dict['tender_info'] = {}
            brief_dict['tender_info']['ra_number'] = ra_number

        return brief_dict

        return brief_dict

    def _clean_embedded_json(self, data: dict) -> dict:
        """
        Recursively find and format embedded JSON/Dict strings in the brief.
        Targeting e.g. "{'amount': '40000', ...}" -> "• amount: 40000..."
        """
        import re
        import ast
        import json

        for key, value in data.items():
            if isinstance(value, dict):
                data[key] = self._clean_embedded_json(value)
            elif isinstance(value, list):
                # Process list items
                new_list = []
                for item in value:
                    if isinstance(item, dict):
                        new_list.append(self._clean_embedded_json(item))
                    elif isinstance(item, str):
                        # Clean string items in list too
                        new_list.append(self._format_string_value(item))
                    else:
                        new_list.append(item)
                data[key] = new_list
            elif isinstance(value, str):
                data[key] = self._format_string_value(value)
        
        return data

    def _format_string_value(self, value: str) -> str:
        """Helper to format a single string value if it looks like a dict"""
        import re
        import ast
        import json

        # Pre-process: Sanitize smart quotes to standard quotes
        # This is critical because PDFs often use fancy unicode quotes
        value_sanitized = value.replace('‘', "'").replace('’', "'").replace('“', '"').replace('”', '"')

        # Fix embedded python-dict strings (e.g. EMD details)
        # Matches { ... } spanning lines, non-greedy
        dict_pattern = r"(\{[\s\S]+?\})"
        # Use sanitized string for matching
        matches = re.findall(dict_pattern, value_sanitized)
        
        for dict_str in matches:
            # Quick check to see if it looks like a dict
            if ':' not in dict_str:
                continue
                
            try:
                parsed = None
                # Try literal_eval
                try:
                    parsed = ast.literal_eval(dict_str)
                except (ValueError, SyntaxError):
                    # Try json.loads
                    try:
                        parsed = json.loads(dict_str)
                    except json.JSONDecodeError:
                        pass
                
                if isinstance(parsed, dict):
                    formatted_str = "\n".join([f"• {k}: {v}" for k, v in parsed.items() if v])
                    # Replace in the ORIGINAL value (we need to be careful with matching)
                    # But since we sanitized for matching, the match might differ from original.
                    # Simplest strategy: replace in the sanitized version and return that, 
                    # assuming the quote change is desirable anyway.
                    value_sanitized = value_sanitized.replace(dict_str, formatted_str)
            except:
                pass
        
        value = value_sanitized       
 
        # Check for full-string JSON/Dict (fallback for the whole string being a dict)
        value_stripped = value.strip()
        if (value_stripped.startswith('{') and value_stripped.endswith('}')) or \
           (value_stripped.startswith('[') and value_stripped.endswith(']')):
            try:
                parsed = None
                try:
                    parsed = json.loads(value_stripped)
                except json.JSONDecodeError:
                    try:
                        parsed = ast.literal_eval(value_stripped)
                    except (ValueError, SyntaxError):
                        pass
                
                if parsed:
                    if isinstance(parsed, dict):
                        lines = [f"• {k}: {v}" for k, v in parsed.items() if v]
                        return "\n".join(lines)
                    elif isinstance(parsed, list):
                        items = []
                        for item in parsed:
                            if isinstance(item, dict):
                                items.append(" | ".join(f"{k}: {v}" for k, v in item.items() if v))
                            else:
                                items.append(f"• {str(item)}")
                        return "\n".join(items)
            except:
                pass
                
        return value

    def _normalize_brief(self, brief_dict: dict) -> dict:
        """Normalize and validate brief dictionary"""
        
        # Clean up any embedded JSON/Dict strings across the whole brief
        brief_dict = self._clean_embedded_json(brief_dict)
        
        # Ensure recommendation is valid
        rec = brief_dict.get('recommendation', 'CONDITIONAL').upper()

        if rec not in ['GO', 'NO-GO', 'CONDITIONAL']:
            rec = 'CONDITIONAL'
        brief_dict['recommendation'] = rec
        
        # Ensure lists exist
        if 'key_concerns' not in brief_dict:
            brief_dict['key_concerns'] = []
        if 'action_items' not in brief_dict:
            brief_dict['action_items'] = []
        
        # Ensure dicts exist (including new tender_details_structured)
        for key in ['tender_details_structured', 'eligibility_assessment', 'technical_feasibility', 'commercial_analysis', 'risk_assessment']:
            if key not in brief_dict:
                brief_dict[key] = {}
        
        # Ensure nested structures in tender_details_structured
        if 'tender_details_structured' in brief_dict:
            ts = brief_dict['tender_details_structured']
            if 'project_details' not in ts:
                ts['project_details'] = {}
            if 'reference_numbers' not in ts:
                ts['reference_numbers'] = {}
            if 'bid_timeline' not in ts:
                ts['bid_timeline'] = {}
        
        return brief_dict
    
    def _generate_fallback_brief(self, data: dict) -> dict:
        """Generate a basic brief if LLM fails"""
        
        bid = data["bid"]
        details = data["details"]
        
        return {
            "executive_summary": f"Tender {bid.get('bid_number', 'N/A')} from {bid.get('organization', 'N/A')}. Requires detailed analysis.",
            "recommendation": "CONDITIONAL",
            "key_concerns": ["Detailed analysis required", "Review all requirements carefully"],
            "tender_info": {
                "tender_id": bid.get('bid_number', 'N/A'),
                "organization": bid.get('organization', 'N/A'),
                "department": bid.get('department', 'N/A'),
                "bid_type": bid.get('bid_type', 'N/A'),
                "status": bid.get('status', 'N/A'),
                "start_date": bid.get('start_date', 'N/A'),
                "end_date": bid.get('end_date', 'N/A'),
                "items": bid.get('items', 'N/A'),
                "quantity": bid.get('quantity', 'N/A')
            },
            "scope_analysis": details.get('scope_of_work', 'Not available'),
            "eligibility_assessment": {
                "summary": details.get('eligibility_criteria', 'Not available'),
                "feasibility": "MEDIUM"
            },
            "technical_feasibility": {
                "summary": details.get('technical_specification', 'Not available'),
                "feasibility": "MEDIUM"
            },
            "commercial_analysis": {
                "summary": details.get('commercial_terms', 'Not available'),
                "feasibility": "MEDIUM"
            },
            "risk_assessment": {
                "compliance_risk": "MEDIUM",
                "timeline_risk": "MEDIUM",
                "commercial_risk": "MEDIUM",
                "technical_risk": "MEDIUM",
                "overall_risk": "MEDIUM",
                "risk_details": "Requires detailed review"
            },
            "action_items": ["Review tender document in detail", "Assess eligibility requirements", "Evaluate technical feasibility"]
        }

