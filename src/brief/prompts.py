"""Prompts for Tender Brief Generation

This file contains all prompts used for generating structured tender briefs.
The brief is generated in two LLM calls:
1. Call 1: Structured Tender Details + Upper sections (understanding)
2. Call 2: Lower sections (analysis & decision)
"""


# System message for Call 1 (Upper Brief)
SYSTEM_MESSAGE_UPPER = """You are a professional tender analyst creating structured tender briefs for Prima Facie Scrutiny.
Your job in this step is to build a FACTUAL understanding of the tender (structured details + sections 1–4).

STRICT RULES (NO HALLUCINATIONS):
- Use ONLY the information from the provided `bid` and `details` JSON.
- Do NOT invent or guess any values (no imaginary departments, prices, clauses, etc.).
- If information is missing or not clearly stated, set the text to "Not found in document" or "Not specified in tender".
- If there is any ambiguity, clearly mention it instead of assuming.

Return ONLY valid JSON in the exact structure requested."""


# System message for Call 2 (Lower Brief)
SYSTEM_MESSAGE_LOWER = """You are a senior tender analyst preparing the DECISION part of a tender brief (sections 5–9).

You are given:
- `bid` and `details` JSON (facts extracted from the tender PDF)
- `upper_brief` JSON (structured details + sections 1–4 already generated)

STRICT RULES (NO HALLUCINATIONS):
- Use ONLY the information from `bid`, `details`, and `upper_brief`.
- DO NOT invent or guess prices, margins, internal strategies, or clauses that are not clearly present.
- If any required information is missing, explicitly write "Not found in document" or "Not specified in tender" or "Requires internal input".
- Distinguish clearly between what is stated in the tender vs what requires internal judgment.

Return ONLY valid JSON in the exact structure requested."""


def build_upper_prompt(bid: dict, details: dict) -> str:
    """Build prompt for Call 1: Structured Tender Details + Upper sections (1-4).
    
    Returns:
        Complete prompt string for the first LLM call
    """
    import json
    bid_json = json.dumps(bid, indent=2, default=str)
    details_json = json.dumps(details, indent=2, default=str)
    
    prompt = f"""You are preparing the FIRST HALF of a tender brief for Prima Facie Scrutiny.

You are given structured data:

TENDER (bid) JSON:
{bid_json}

EXTRACTED TENDER DETAILS (details) JSON:
{details_json}

CRITICAL: The bid JSON contains search results from GeM website with fields like bid_number, items, department, organization, start_date, end_date, ra_number.
The details JSON contains extracted information from the PDF document.

Use ONLY these fields. Extract ALL available information comprehensively. Do not invent any new data.

Create a JSON object with EXACTLY these keys:
- "tender_details_structured": object (NEW - structured format for PDF display)
- "executive_summary": string
- "scope_analysis": string
- "eligibility_assessment": object
- "technical_feasibility": object

═══════════════════════════════════════════════════════
1. TENDER DETAILS STRUCTURED (NEW SECTION)
═══════════════════════════════════════════════════════

This section will be displayed FIRST in the PDF. Extract and structure as follows:

"tender_details_structured": {{
  "tender_title": string,
    - Format: "Tender Brief [Project Name/Items]"
    - CRITICAL: Extract from bid.items FIRST (check if bid.items exists and is not null/empty)
    - If bid.items exists, use first 50-100 chars: "Tender Brief " + bid.items
    - If bid.items is null/empty, use first line/sentence from details.scope_of_work
    - Example: If bid.items = "CO2 Incubator", use "Tender Brief CO2 Incubator"
    - Example: If bid.items = "Hydraulic testing", use "Tender Brief Hydraulic Testing"
    - If neither available, use: "Tender Brief " + bid.bid_number (bid.bid_number is always available)
  
  "project_details": {{
    "project": string,
      - CRITICAL: Extract from details.scope_of_work FIRST if it exists and is not null/empty
      - If details.scope_of_work exists, use first 2-3 sentences or main description
      - If details.scope_of_work is null/empty, then use bid.items
      - Include complete description of what is being procured
      - DO NOT leave empty - always provide a value from available sources
    
    "department": string,
      - CRITICAL: Extract from bid.department FIRST if it exists and is not null/empty
      - If bid.department is null/empty, use bid.organization
      - Extract department name clearly
      - DO NOT leave empty - always provide a value from available sources
    
    "period": string,
      - CONTRACT DURATION (IMPORTANT): This field should capture the contract period/duration, NOT specific calendar dates or timestamps.
      - Extract explicitly from details.commercial_terms or details.supply_delivery_conditions where the tender states contract length.
      - Look for phrases like: "5 years", "3 months", "1 year (extendable by 2 years)", "contract period: 60 months", "period of contract: 1 month".
      - Preferred format examples: "5 years", "1 year (extendable by 2 years)", "6 months"
      - Do NOT populate this field with publish/submission dates or timestamps. If the document only contains dates (e.g., publish or submission dates) but no contract duration, set this to "Not found in document".
  }},
  
  "reference_numbers": {{
    "rfp_reference": string,
      - CRITICAL: Extract from bid.ra_number FIRST if it exists and is not null/empty
      - If bid.ra_number is null/empty, search in details.other_details for "RFP", "Reference", "RFP No"
      - Format: Keep as found (e.g., "S.N/ NHM/Store/2025/3834")
      - If not found, write "Not found in document"
    
    "tender_id": string,
      - CRITICAL: ALWAYS extract from bid.bid_number (this field is always available)
      - Format: Keep as found (e.g., "GEM/2025/B/1234567" or "2025_DHS_465316_1")
      - This field MUST always have a value from bid.bid_number
  }},
  
  "bid_timeline": {{
    "rfp_publish_date": string,
      - CRITICAL: Extract from bid.start_date and convert to "DD MMM YYYY" format
      - Parse the date: if format is "DD-MM-YYYY" or "DD/MM/YYYY", convert to "DD MMM YYYY"
      - Example: "22-12-2025" → "22 Dec 2025", "2025-12-22" → "22 Dec 2025"
      - Month abbreviations: Jan, Feb, Mar, Apr, May, Jun, Jul, Aug, Sep, Oct, Nov, Dec
      - If bid.start_date is null/empty/missing, write "Not found in document"
    
    "document_download_ends": string,
      - CRITICAL: Extract from bid.end_date FIRST and convert to "DD MMM YYYY" format
      - Parse date same way as rfp_publish_date above
      - If bid.end_date is null/empty, search details.other_details for "download", "document download"
      - Format: "DD MMM YYYY"
      - If not found, write "Not found in document"
    
    "pre_bid_meeting": string,
      - Extract from details.other_details or details.commercial_terms
      - Look for: "pre-bid", "pre bid meeting", "clarification meeting"
      - Format: "DD MMM YYYY, HH:MM AM/PM (Online/Offline)" if time/venue mentioned
      - Or just "DD MMM YYYY" if only date
      - If not found, write "Not found in document"
    
    "bid_submission_start": string,
      - CRITICAL: Extract from bid.start_date and convert to "DD MMM YYYY" format
      - Parse date same way as rfp_publish_date (convert to "DD MMM YYYY")
      - Format: "DD MMM YYYY" (e.g., "22 Dec 2025")
      - If bid.start_date is null/empty/missing, write "Not found in document"
    
    "bid_submission_end": string,
      - CRITICAL: Extract from bid.end_date and convert to "DD MMM YYYY" format
      - Parse date same way as rfp_publish_date (convert to "DD MMM YYYY")
      - Format: "DD MMM YYYY" (e.g., "13 Jan 2026")
      - If bid.end_date is null/empty/missing, write "Not found in document"
    
    "technical_proposal_opening": string,
      - Extract from details.other_details or details.commercial_terms
      - Look for: "technical", "technical bid opening", "technical evaluation"
      - Format: "DD MMM YYYY"
      - If not found, write "Not found in document"
    
    "financial_proposal_opening": string,
      - Extract from details.other_details or details.commercial_terms
      - Look for: "financial", "price bid opening", "commercial bid opening"
      - Format: "DD MMM YYYY" or "To be communicated" if mentioned
      - If not found, write "Not found in document"
    
    "bid_validity": string,
      - Extract from details.commercial_terms
      - Look for: "validity", "valid for", "days", "months"
      - Format: "X days" or "X months" (e.g., "180 days")
      - If not found, write "Not found in document"
  }}
}}

═══════════════════════════════════════════════════════
2. EXECUTIVE SUMMARY
═══════════════════════════════════════════════════════

"executive_summary": string
- 2–3 sentences summarising what is being procured, from whom, key dates, and any obvious constraints.
- Base it ONLY on `bid` and `details`. If unsure, say "Not found in document".

═══════════════════════════════════════════════════════
3. SCOPE ANALYSIS
═══════════════════════════════════════════════════════

"scope_analysis": string
- COMPREHENSIVE narrative summary of the scope of work based on details.scope_of_work.
- Include ALL details: supply description, quantities, locations, tasks, installation requirements, commissioning requirements.
- Extract specific numbers, locations, and deliverables mentioned.
- Format with clear subsections if multiple aspects are present.
- If nothing is clear, write "Not found in document".

═══════════════════════════════════════════════════════
4. ELIGIBILITY ASSESSMENT
═══════════════════════════════════════════════════════

"eligibility_assessment": object with:
- "summary": string - Detailed summary including all extracted eligibility criteria
- "company_requirements": string - Company age, registration type, blacklisting clauses
- "certifications_required": array of strings - ALL certifications, licenses, ISO standards, BIS marks
- "financial_requirements": string - ALL financial thresholds, solvency requirements, bank guarantees
- "exemptions_available": string - MSE/Startup/other exemptions with conditions
- "feasibility": string - "HIGH", "MEDIUM", or "LOW"

Extract ALL information from details.eligibility_criteria comprehensively.
Break down: who can bid, experience requirements (years, projects, value), certifications/licenses needed, financial thresholds (turnover, net worth, working capital), MSE/Startup exemptions.
For any missing element, use "Not found in document".

═══════════════════════════════════════════════════════
5. TECHNICAL FEASIBILITY
═══════════════════════════════════════════════════════

"technical_feasibility": object with:
- "summary": string - ALL technical requirements, standards, parameters, equipment specifications
- "mandatory_requirements": array of strings - ALL mandatory technical requirements, specifications, performance parameters
- "compliance_standards": array of strings - ALL standards mentioned (BIS, ISO, IEC, etc.)
- "equipment_specs": string - ALL equipment details: type, model, capacity, make, brand requirements, accessories
- "feasibility": string - "HIGH", "MEDIUM", or "LOW"

Extract ALL information from details.technical_specification comprehensively.
If specific items are not described, set them to "Not found in document".

═══════════════════════════════════════════════════════
CRITICAL CONSTRAINTS:
═══════════════════════════════════════════════════════
- Extract EVERY detail present in the provided JSON. Do not summarize too much - include specifics.
- Do NOT use any external knowledge or assumptions – ONLY the provided JSON.
- If something is not clearly present, respond with "Not found in document" or "Not specified in tender".
- Return ONLY the JSON object described above, no additional commentary."""
    
    return prompt


def build_lower_prompt(bid: dict, details: dict, upper_brief: dict) -> str:
    """Build prompt for Call 2: Lower sections (5-9) - Analysis & Decision.
    
    Returns:
        Complete prompt string for the second LLM call
    """
    prompt = f"""You are preparing the SECOND HALF (sections 5–9) of a tender brief for Prima Facie Scrutiny.

You are given:

TENDER (bid) JSON:
{bid}

EXTRACTED TENDER DETAILS (details) JSON:
{details}

UPPER BRIEF (structured details + sections 1–4) JSON:
{upper_brief}

Use ONLY this information. Extract ALL available information comprehensively. Do not invent any new values.

Create a JSON object with EXACTLY these keys:
- "key_concerns": array of strings
- "commercial_analysis": object
- "risk_assessment": object
- "recommendation": string ("GO", "NO-GO", or "CONDITIONAL")
- "action_items": array of strings

═══════════════════════════════════════════════════════
DETAILED INSTRUCTIONS:
═══════════════════════════════════════════════════════

- key_concerns:
  - 3–7 bullet points (strings) capturing the most important issues from a decision perspective.
  - Focus on feasibility, eligibility, technical complexity, commercial exposure, and timelines.
  - Extract specific concerns from the tender details (e.g., "High EMD requirement of X amount", "Tight delivery timeline of Y days").
  - If no clear concerns exist, return an empty array.

- commercial_analysis:
  - JSON object with: summary, estimated_value, emd_requirements, payment_terms, price_reasonableness, contract_terms, penalties, guarantees, insurance, feasibility.
  - Extract ALL information from details.commercial_terms and details.supply_delivery_conditions comprehensively.
  - summary: Comprehensive analysis including tender price/estimated value, payment structure, contract duration, penalties, guarantees.
  - estimated_value: Extract exact tender value/estimated value if mentioned. If reverse auction, state that.
  - emd_requirements: Extract EMD amount, type (cash/BG), validity period, refund conditions.
  - payment_terms: Extract ALL payment details: advance payment, milestone payments, retention amount, payment schedule, payment method.
  - contract_terms: Extract contract period, renewal options, termination clauses.
  - penalties: Extract liquidated damages, penalty clauses, performance guarantees.
  - guarantees: Extract performance bank guarantee (PBG), warranty period, guarantee terms.
  - insurance: Extract insurance requirements if mentioned.
  - price_reasonableness: Assessment based on available information.
  - feasibility must be one of "HIGH", "MEDIUM", "LOW". If unclear, pick "MEDIUM" and explain in summary.
  - If a field is missing, set it to "Not found in document".

- risk_assessment:
  - JSON object with: compliance_risk, timeline_risk, commercial_risk, technical_risk, operational_risk, overall_risk, risk_details.
  - Extract risks from ALL sections: eligibility gaps, technical complexity, tight timelines, commercial exposure, delivery challenges.
  - Each *_risk must be "HIGH", "MEDIUM", or "LOW".
  - risk_details: Comprehensive narrative explaining ALL major risks identified, with specific examples from the tender.
  - Include risks from: eligibility compliance, technical specifications, delivery timelines, payment terms, penalties, warranty obligations.

- recommendation:
  - One of "GO", "NO-GO", or "CONDITIONAL".
  - Base this ONLY on the information in `bid`, `details`, and `upper_brief`.
  - If there are serious eligibility or feasibility gaps, consider "NO-GO" or "CONDITIONAL" and explain via key_concerns and action_items.

- action_items:
  - 5–15 clear, actionable next steps (strings).
  - Include: clarifications needed from buyer, internal approvals required, technical validations, financial assessments, document preparation.
  - Separate buyer clarifications vs internal actions where possible.
  - Be specific: "Seek clarification on X", "Obtain approval for Y", "Validate technical specification Z".
  - If information is missing to define an action, set a generic item like "Review full tender document manually" or "Seek clarification from buyer on X".

═══════════════════════════════════════════════════════
CRITICAL CONSTRAINTS:
═══════════════════════════════════════════════════════
- Extract EVERY detail present in the provided JSON. Do not summarize too much - include specifics.
- Do NOT hallucinate or make up concrete numbers/clauses that are not present.
- If information is missing, explicitly say "Not found in document" / "Not specified in tender" / "Requires internal input".
- Return ONLY the JSON object described above, no additional commentary."""
    
    return prompt

