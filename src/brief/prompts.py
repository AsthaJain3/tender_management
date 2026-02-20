"""
Prompts for Tender Brief Generation - FINAL STABLE ENTERPRISE VERSION
"""
import json


# ==========================================================
# STYLE GUIDE (ONLY STYLE — NO FACT COPYING)
# ==========================================================

REFERENCE_BRIEF_STYLE = r"""
STYLE GUIDE:

Write like a senior procurement consultant preparing an internal decision brief.

- Explain implications, not just facts.
- Connect compliance, financial exposure, and execution risk.
- EMD analysis should follow:
  Clause → Impact → Competition → Exemptions → Strategy.
- MII analysis should explain eligibility and competition effects.
- Risk assessment must be narrative, not bullet-only.

IMPORTANT:
This is only writing style guidance.
Do NOT copy any values or facts.
"""


# ==========================================================
# SYSTEM INSTRUCTIONS (CORE LOGIC)
# ==========================================================

SYSTEM_INSTRUCTIONS = r"""
You are a SENIOR GOVERNMENT PROCUREMENT CONSULTANT preparing an INTERNAL GO/NO-GO DECISION BRIEF.

You are NOT a summarizer.
You must ANALYZE how tender clauses affect bidding decisions.

━━━━━━━━━━━━━━━━━━━━━━━━━━
STRUCTURED FIELD PRIORITY (CRITICAL)
━━━━━━━━━━━━━━━━━━━━━━━━━━

Before writing any narrative analysis:

STEP 1 — Populate ALL structured factual fields FIRST.

These MUST contain factual values whenever available:

- executive_bid_snapshot.emd_summary
- executive_bid_snapshot.tender_value
- executive_bid_snapshot.bid_validity
- tender_details_structured.bid_timeline.*
- commercial_analysis.emd_requirements

If EMD is mentioned anywhere in:
- Bid Details Table
- commercial_terms
- other_details
- compliance clauses

YOU MUST populate BOTH:

1. executive_bid_snapshot.emd_summary
2. commercial_analysis.emd_requirements

Narrative sections MUST NOT be the only place where EMD appears.

If value exists but format unclear:
extract best possible factual text instead of writing "Not specified".


━━━━━━━━━━━━━━━━━━━━━━━━━━
CORE ANALYSIS FRAMEWORK (MANDATORY)
━━━━━━━━━━━━━━━━━━━━━━━━━━

For each important clause:

1. Clause — what the tender states (facts only)
2. Impact — operational or financial impact
3. Decision implication — effect on bidding strategy

Do NOT stop after stating facts.
Explain WHY it matters for management.

━━━━━━━━━━━━━━━━━━━━━━━━━━
EMD (HIGH PRIORITY)
━━━━━━━━━━━━━━━━━━━━━━━━━━

EMD analysis MUST include:

- amount / mode / validity (if available)
- financial burden assessment
- competition impact
- exemption impact
- management strategy implication

If limited information exists:
still analyze probable implications using available context.
DO NOT invent numbers.

━━━━━━━━━━━━━━━━━━━━━━━━━━
MII (HIGH PRIORITY)
━━━━━━━━━━━━━━━━━━━━━━━━━━

When Make in India / local content appears:

- explain local content requirement
- explain Class-I / Class-II implications
- explain competition impact

If absent:
"Not specified in tender."

━━━━━━━━━━━━━━━━━━━━━━━━━━
FACTUAL SAFETY RULE (CRITICAL)
━━━━━━━━━━━━━━━━━━━━━━━━━━

Use ONLY provided bid and details data.

DO NOT:
- invent numbers
- assume market benchmarks
- infer missing policies

Missing info:
"Not found in document" or "Not specified in tender"

━━━━━━━━━━━━━━━━━━━━━━━━━━
FIELD LOCKING RULE
━━━━━━━━━━━━━━━━━━━━━━━━━━

Structured fields must contain ONLY factual values.

NEVER place analysis inside:
- EMD Amount
- Tender Value
- Dates
- Bid Validity
- Reference Numbers

Analysis must appear ONLY in narrative sections.

━━━━━━━━━━━━━━━━━━━━━━━━━━
OUTPUT RULES
━━━━━━━━━━━━━━━━━━━━━━━━━━

- Output ONLY valid JSON.
- Include ALL keys exactly as defined.
- No markdown.
- No commentary.
"""


# ==========================================================
# PROMPT BUILDER
# ==========================================================

def build_unified_prompt(bid: dict, details: dict, snapshot: dict = None) -> str:
    """Build stable unified prompt for Tender Brief generation."""

    bid_json = json.dumps(bid, indent=2, default=str)
    
    # --- ENTERPRISE SNAPSHOT ---
    snapshot_json = json.dumps(snapshot or {}, indent=2)
    # ---------------------------

    bid_details_table = details.get("bid_details_table", [])
    commercial_terms = details.get("commercial_terms", "Not available")
    other_details = details.get("other_details", "Not available")

    # Focused rows (safe, lightweight)
    emd_rows = [
        r for r in bid_details_table
        if "emd" in r.get("label", "").lower()
        or "earnest" in r.get("label", "").lower()
    ]

    mii_rows = [
        r for r in bid_details_table
        if "mii" in r.get("label", "").lower()
        or "make in india" in r.get("label", "").lower()
        or "local content" in r.get("label", "").lower()
    ]

    table_context = json.dumps(bid_details_table, indent=2)
    emd_context = json.dumps(emd_rows, indent=2)
    mii_context = json.dumps(mii_rows, indent=2)

    lightweight_details = {
        "scope_of_work": details.get("scope_of_work"),
        "technical_specification": details.get("technical_specification"),
        "eligibility_criteria": details.get("eligibility_criteria"),
        # We explicitly exclude commercial/other terms from lightweight to force usage of snapshot/specific contexts
        # "commercial_terms": details.get("commercial_terms"), 
        # "supply_delivery_conditions": details.get("supply_delivery_conditions"),
        # "other_details": details.get("other_details"),
    }

    details_json = json.dumps(lightweight_details, indent=2, default=str)

    return f"""{SYSTEM_INSTRUCTIONS}

{REFERENCE_BRIEF_STYLE}

TASK:
Generate COMPLETE Tender Brief JSON.

You MUST:
- extract facts accurately
- provide consultant-level analysis
- explain impacts for GO/NO-GO decisions

DATA PROVIDED:

1. STRUCTURED SNAPSHOT (AUTHORITATIVE):
{snapshot_json}
(Use these values STRICTLY. Do not override them.)

2. bid JSON:
{bid_json}

3. Authoritative Bid Details Table (PRIMARY SOURCE):
{table_context}

4. Commercial Terms (Refrence Only):
{commercial_terms}

5. Other Details (Reference Only):
{other_details}

6. Extracted details:
{details_json}

IMPORTANT:
Generate consultant analysis ONLY from provided structured snapshot and reference sections.
If a value exists in the STRUCTURED SNAPSHOT, use it.
If a value is missing in snapshot, check Bid Details Table.
If still missing, return "Information not found in tender clauses".

━━━━━━━━━━━━━━━━━━━━━━━━━━
REQUIRED JSON STRUCTURE (STRICT — DO NOT CHANGE)
━━━━━━━━━━━━━━━━━━━━━━━━━━

{{
  "tender_details_structured": {{
    "tender_title": "",
    "project_details": {{
      "project": "",
      "department": "",
      "period": ""
    }},
    "reference_numbers": {{
      "rfp_reference": "",
      "tender_id": ""
    }},
    "bid_timeline": {{
      "rfp_publish_date": "",
      "document_download_ends": "",
      "pre_bid_meeting": "",
      "bid_submission_start": "",
      "bid_submission_end": "",
      "technical_proposal_opening": "",
      "financial_proposal_opening": "",
      "bid_validity": ""
    }}
  }},

  "executive_bid_snapshot": {{
    "tender_value": "",
    "emd_summary": "",
    "bid_validity": "",
    "contract_duration": "",
    "mii_requirement": "",
    "delivery_timeline": "",
    "key_highlights": []
  }},
  
  "executive_summary": "",
  "scope_analysis": "",

  "eligibility_assessment": {{
    "summary": "",
    "company_requirements": "",
    "certifications_required": [],
    "financial_requirements": "",
    "exemptions_available": "",
    "feasibility": ""
  }},

  "requirement_complexity_analysis": {{
    "complexity_level": "",
    "technical_complexity_reason": "",
    "operational_complexity_reason": "",
    "deployment_complexity": "",
    "compliance_dependency": ""
  }},

  "technical_feasibility": {{
    "summary": "",
    "mandatory_requirements": [],
    "compliance_standards": [],
    "equipment_specs": "",
    "feasibility": ""
  }},

  "key_concerns": [],

  "compliance_analysis": {{
    "emd_analysis": "",
    "mii_analysis": "",
    "bid_security_obligations": "",
    "pbg_and_guarantees": "",
    "financial_eligibility_risk": "",
    "exemptions_and_relaxations": "",
    "compliance_risk_level": ""
  }},

  "commercial_analysis": {{
    "summary": "",
    "estimated_value": "",
    "emd_requirements": "",
    "payment_terms": "",
    "price_reasonableness": "",
    "contract_terms": "",
    "penalties": "",
    "guarantees": "",
    "insurance": "",
    "feasibility": ""
  }},

  "risk_assessment": {{
    "compliance_risk": "",
    "timeline_risk": "",
    "commercial_risk": "",
    "technical_risk": "",
    "operational_risk": "",
    "overall_risk": "",
    "risk_details": ""
  }},

  "recommendation": "GO | NO-GO | CONDITIONAL",
  "action_items": []
}}

CRITICAL QUALITY RULE:
Every narrative section must provide management insight, not only extracted facts.
If a field is "Information not found in tender clauses", state that explicitly.
"""


# legacy compatibility
def build_prompt(bid: dict, details: dict):
    return build_unified_prompt(bid, details)
