"""Tender Brief model for Prima Facie Scrutiny decision-making"""

from typing import Optional, List, Dict
from pydantic import BaseModel, Field
from enum import Enum


class Recommendation(str, Enum):
    """Tender recommendation decision"""
    GO = "GO"
    NO_GO = "NO-GO"
    CONDITIONAL = "CONDITIONAL"


class RiskLevel(str, Enum):
    """Risk level assessment"""
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


class TenderBrief(BaseModel):
    """Structured tender brief for Prima Facie Scrutiny"""
    
    # Executive Summary
    executive_summary: str = Field(..., description="2-3 sentence overview of the tender")
    recommendation: Recommendation = Field(..., description="GO/NO-GO/CONDITIONAL recommendation")
    key_concerns: List[str] = Field(default_factory=list, description="3-5 key concerns or issues")
    
    # Tender Information
    tender_info: Dict = Field(default_factory=dict, description="Tender ID, organization, dates, etc.")
    tender_details_structured: Dict = Field(default_factory=dict, description="Detailed structured extraction (reference numbers, timeline, etc.)")
    
    # Detailed Analysis Sections
    scope_analysis: str = Field(..., description="Detailed scope of work analysis")
    eligibility_assessment: Dict = Field(default_factory=dict, description="Structured eligibility assessment")
    technical_feasibility: Dict = Field(default_factory=dict, description="Technical feasibility analysis")
    commercial_analysis: Dict = Field(default_factory=dict, description="Commercial and financial analysis")
    risk_assessment: Dict = Field(default_factory=dict, description="Risk assessment with levels")
    
    # Action Items
    action_items: List[str] = Field(default_factory=list, description="Action items if GO or CONDITIONAL")
    
    # Metadata
    generated_at: Optional[str] = Field(None, description="Timestamp when brief was generated")
    tender_id: Optional[str] = Field(None, description="Tender ID this brief is for")

