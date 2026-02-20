"""Generate concise 1-2 page tender summary for applicants"""

from typing import Optional
from openai import OpenAI
from src.models.bid import Bid
from src.models.tender_details import TenderDetails
from src.config import config
from src.utils.logger import setup_logger

logger = setup_logger(__name__)


class TenderSummaryGenerator:
    """Generate applicant-friendly tender summary using LLM"""
    
    def __init__(self, openai_api_key: Optional[str] = None):
        """Initialize summary generator
        
        Args:
            openai_api_key: OpenAI API key (defaults to config)
        """
        self.openai_api_key = openai_api_key or config.llm.api_key
        if not self.openai_api_key:
            raise ValueError("OpenAI API key is required. Set OPENAI_API_KEY environment variable.")
        self.client = OpenAI(api_key=self.openai_api_key)
    
    def generate_summary(
        self,
        bid: Bid,
        details: TenderDetails
    ) -> str:
        """
        Generate a concise 1-2 page summary for applicants.
        
        Args:
            bid: Bid information from search
            details: Extracted tender details from PDF
            
        Returns:
            Formatted summary text (HTML or Markdown)
        """
        logger.info(f"Generating summary for tender: {bid.bid_number}")
        
        # Combine bid and details data into structured input
        combined_data = self._combine_data(bid, details)
        
        # Generate summary using LLM
        summary = self._generate_with_llm(combined_data)
        
        logger.info("Summary generated successfully")
        return summary
    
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
    
    def _generate_with_llm(self, data: dict) -> str:
        """Generate summary using GPT-4o-mini"""
        
        prompt = self._build_prompt(data)
        
        try:
            response = self.client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {
                        "role": "system",
                        "content": """You are a professional tender analyst creating concise, applicant-friendly summaries.
Your summaries help bidders quickly understand:
- Whether they're eligible
- What they're bidding for
- Commercial terms
- How to submit

Be clear, concise, and prioritize critical information (deadlines, eligibility, value).

MANDATORY ANALYTICAL DEPTH REQUIREMENT:

For these sections:
- Executive Summary
- EMD Analysis
- MII / Compliance Analysis
- Eligibility Assessment
- Commercial Analysis
- Key Concerns

Each section MUST include:

1. Clause:
   What the tender states (include numbers where available).

2. Impact:
   Operational or financial effect on the bidder.

3. Decision Implication:
   How this affects bidding strategy, competition, or GO/NO-GO decision.

Each section must contain at least 4–6 full sentences.
Short summaries or single-line statements are INVALID.

CRITICAL FACTUAL SAFETY RULE:

All analysis must be strictly derived from information explicitly present in the provided bid and details data.

You may explain implications of existing clauses, but you MUST NOT:
- invent numbers
- assume policies not mentioned
- infer unstated requirements
- introduce external market assumptions.

If data is insufficient, explicitly state:
"Impact cannot be fully assessed from available document information."
"""
                    },
                    {
                        "role": "user",
                        "content": prompt
                    }
                ],
                temperature=0.3,
                max_tokens=4000  # Enough for detailed summary
            )
            
            summary = response.choices[0].message.content.strip()
            return summary
            
        except Exception as e:
            logger.error(f"Failed to generate summary: {e}", exc_info=True)
            # Fallback to template-based summary
            return self._generate_fallback_summary(data)
    
    def _build_prompt(self, data: dict) -> str:
        """Build LLM prompt from combined data"""
        
        bid = data["bid"]
        details = data["details"]
        
        prompt = f"""Create a 1-2 page tender summary for applicants. Use the following information:

═══════════════════════════════════════════════════════
BASIC TENDER INFORMATION
═══════════════════════════════════════════════════════
Tender ID: {bid.get('bid_number', 'N/A')}
RA Number: {bid.get('ra_number', 'N/A') if bid.get('ra_number') else 'N/A'}
Organization: {bid.get('organization', 'N/A')}
Department: {bid.get('department', 'N/A')}
Bid Type: {bid.get('bid_type', 'N/A')}
Status: {bid.get('status', 'N/A')}
Start Date: {bid.get('start_date', 'N/A')}
End Date: {bid.get('end_date', 'N/A')}
Items: {bid.get('items', 'N/A')}
Quantity: {bid.get('quantity', 'N/A') if bid.get('quantity') else 'N/A'}

Document Links:
- Bid Document: {bid.get('bid_document_url', 'N/A') if bid.get('bid_document_url') else 'N/A'}
- RA Document: {bid.get('ra_document_url', 'N/A') if bid.get('ra_document_url') else 'N/A'}
- Corrigendum: {bid.get('corrigendum_url', 'N/A') if bid.get('corrigendum_url') else 'N/A'}

═══════════════════════════════════════════════════════
EXTRACTED TENDER DETAILS
═══════════════════════════════════════════════════════
"""
        
        # Add extracted details (only non-empty fields)
        if details.get('scope_of_work'):
            prompt += f"\nSCOPE OF WORK:\n{details['scope_of_work']}\n"
        
        if details.get('technical_specification'):
            prompt += f"\nTECHNICAL SPECIFICATION:\n{details['technical_specification']}\n"
        
        if details.get('equipment_technical_specification'):
            prompt += f"\nEQUIPMENT SPECIFICATION:\n{details['equipment_technical_specification']}\n"
        
        if details.get('eligibility_criteria'):
            prompt += f"\nELIGIBILITY CRITERIA:\n{details['eligibility_criteria']}\n"
        
        if details.get('tender_price'):
            prompt += f"\nTENDER PRICE/VALUE:\n{details['tender_price']}\n"
        
        if details.get('payment_terms'):
            prompt += f"\nPAYMENT TERMS:\n{details['payment_terms']}\n"
        
        if details.get('commercial_terms'):
            prompt += f"\nCOMMERCIAL TERMS:\n{details['commercial_terms']}\n"
        
        if details.get('supply_condition'):
            prompt += f"\nSUPPLY CONDITIONS:\n{details['supply_condition']}\n"
        
        if details.get('delivery_schedule'):
            prompt += f"\nDELIVERY SCHEDULE:\n{details['delivery_schedule']}\n"
        
        if details.get('warranty_period'):
            prompt += f"\nWARRANTY PERIOD:\n{details['warranty_period']}\n"
        
        if details.get('installation_requirements'):
            prompt += f"\nINSTALLATION REQUIREMENTS:\n{details['installation_requirements']}\n"
        
        if details.get('other_details'):
            prompt += f"\nOTHER DETAILS:\n{details['other_details']}\n"
        
        prompt += """
═══════════════════════════════════════════════════════
INSTRUCTIONS
═══════════════════════════════════════════════════════

Create a well-structured 1-2 page summary with the following sections:

1. HEADER SECTION
   - Tender ID, Organization, Department
   - Bid Type, Status
   - Key Dates (Start, End) - HIGHLIGHT DEADLINES
   - Items and Quantity

2. ELIGIBILITY CHECK (Critical for applicants)
   - Who can apply
   - Required certifications/licenses
   - EMD/ePBG requirements (if mentioned)
   - MSE/Startup benefits (if applicable)
   - Make this section prominent - applicants need this first

3. WHAT YOU'RE BIDDING FOR
   - Scope of work (concise)
   - Technical specifications (key points only)
   - Equipment specs (if applicable)
   - Keep this practical and clear

4. COMMERCIAL TERMS
   - Tender price/value (or note if reverse auction)
   - Payment terms
   - Delivery schedule
   - Warranty period
   - Installation requirements (if any)

5. SUBMISSION REQUIREMENTS
   - Required documents checklist
   - Submission method
   - Document links (if available)
   - Contact information (if available)

6. IMPORTANT NOTES
   - Special conditions
   - Deviations policy
   - Other critical information

FORMATTING REQUIREMENTS:
- Use clear section headers with separators (━━━)
- Use bullet points (•) for lists
- **Bold** critical information (deadlines, eligibility, value)
- Keep paragraphs short and scannable
- Omit sections if data is not available
- Be concise but comprehensive
- Target 1 page for simple tenders, 2 pages max for complex ones

OUTPUT FORMAT: Plain text with markdown-style formatting (use ** for bold, • for bullets, ━ for separators)
"""
        
        return prompt
    
    def _generate_fallback_summary(self, data: dict) -> str:
        """Generate a basic template-based summary if LLM fails"""
        
        bid = data["bid"]
        details = data["details"]
        
        summary = f"""
═══════════════════════════════════════════════════════
TENDER SUMMARY: {bid.get('bid_number', 'N/A')}
═══════════════════════════════════════════════════════

ORGANIZATION: {bid.get('organization', 'N/A')} | DEPARTMENT: {bid.get('department', 'N/A')}
BID TYPE: {bid.get('bid_type', 'N/A')} | STATUS: {bid.get('status', 'N/A')}
START DATE: {bid.get('start_date', 'N/A')} | END DATE: {bid.get('end_date', 'N/A')}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
ITEMS
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
{bid.get('items', 'N/A')}
Quantity: {bid.get('quantity', 'N/A') if bid.get('quantity') else 'Not specified'}

"""
        
        if details.get('eligibility_criteria'):
            summary += f"""
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
ELIGIBILITY CRITERIA
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
{details['eligibility_criteria']}

"""
        
        if details.get('scope_of_work'):
            summary += f"""
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
SCOPE OF WORK
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
{details['scope_of_work']}

"""
        
        if details.get('tender_price'):
            summary += f"""
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
TENDER PRICE
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
{details['tender_price']}

"""
        
        summary += """
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
DOCUMENT LINKS
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""
        
        if bid.get('bid_document_url'):
            summary += f"Bid Document: {bid['bid_document_url']}\n"
        if bid.get('ra_document_url'):
            summary += f"RA Document: {bid['ra_document_url']}\n"
        if bid.get('corrigendum_url'):
            summary += f"Corrigendum: {bid['corrigendum_url']}\n"
        
        return summary.strip()

