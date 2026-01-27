"""Generate structured Tender Brief for Prima Facie Scrutiny decision-making"""

from typing import Optional, Dict
from datetime import datetime
from openai import OpenAI
from src.models.bid import Bid
from src.models.tender_details import TenderDetails
from src.models.tender_brief import TenderBrief, Recommendation, RiskLevel
from src.config import config
from src.utils.logger import setup_logger
from src.brief.prompts import (
    SYSTEM_MESSAGE_UPPER,
    SYSTEM_MESSAGE_LOWER,
    build_upper_prompt,
    build_lower_prompt
)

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
        
        # Combine bid and details data
        combined_data = self._combine_data(bid, details)
        
        # Generate brief using LLM
        brief_dict = self._generate_with_llm(combined_data)
        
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
    
    def _generate_with_llm(self, data: dict) -> dict:
        """Generate brief using GPT-4o-mini with **two** structured calls.
        
        Call 1: Upper brief (understanding) – sections 1–4
            - executive_summary
            - tender_info
            - scope_analysis
            - eligibility_assessment
            - technical_feasibility
        
        Call 2: Lower brief (analysis & decision) – sections 5–9
            - key_concerns
            - commercial_analysis
            - risk_assessment
            - recommendation
            - action_items
        
        Both calls are explicitly instructed to:
            - Use ONLY information present in the provided bid/details data
            - Avoid hallucinations and NEVER invent values
            - If something is not present, respond with "Not found in document" or "Not specified in tender"
        """
        try:
            # First call: generate upper sections (understanding)
            upper_brief = self._generate_upper_brief(data)
            
            # Second call: generate lower sections (analysis & decision), using upper_brief as context
            lower_brief = self._generate_lower_brief(data, upper_brief)
            
            # Merge both parts into a single dict
            brief_dict = {**upper_brief, **lower_brief}
            
            # Validate and normalize the response
            return self._normalize_brief(brief_dict)
        
        except Exception as e:
            logger.error(f"Failed to generate brief with two-call strategy: {e}", exc_info=True)
            # Fallback to basic single-call brief
            return self._generate_fallback_brief(data)
    
    def _generate_upper_brief(self, data: dict) -> dict:
        """First LLM call – generate structured tender details + upper sections (1–4)."""
        import json
        
        bid = data["bid"]
        details = data["details"]
        
        print("===== DETAILS SENT TO TENDER BRIEF =====")
        print(details.keys())
        print(details.get("commercial_terms", "")[:500])
        print(details.get("other_details", "")[:500])

        prompt = build_upper_prompt(bid, details)
        
        response = self.client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {
                    "role": "system",
                    "content": SYSTEM_MESSAGE_UPPER
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            temperature=0.1,
            max_tokens=3000,  # Increased for structured details
            response_format={"type": "json_object"}
        )
        
        upper_brief = json.loads(response.choices[0].message.content)
        return upper_brief
    
    def _generate_lower_brief(self, data: dict, upper_brief: dict) -> dict:
        """Second LLM call – generate lower sections (5–9) using upper_brief as context."""
        import json
        
        bid = data["bid"]
        details = data["details"]
        prompt = build_lower_prompt(bid, details, upper_brief)
        
        response = self.client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {
                    "role": "system",
                    "content": SYSTEM_MESSAGE_LOWER
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            temperature=0.1,
            max_tokens=2500,
            response_format={"type": "json_object"}
        )
        
        lower_brief = json.loads(response.choices[0].message.content)
        return lower_brief
    
    
    def _normalize_brief(self, brief_dict: dict) -> dict:
        """Normalize and validate brief dictionary"""
        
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

