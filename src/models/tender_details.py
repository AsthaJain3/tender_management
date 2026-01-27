"""Streamlined tender details for Prima Facie Scrutiny"""

from typing import Optional, List
from pydantic import BaseModel, Field


class TenderDetails(BaseModel):
    """Streamlined tender details for Prima Facie Scrutiny - core fields"""
    
    # Core Prima Facie Scrutiny fields
    scope_of_work: Optional[str] = Field(
        None, 
        description="Scope of work including service/product description, quantities, locations, tasks, and installation/commissioning requirements"
    )
    
    technical_specification: Optional[str] = Field(
        None,
        description="Technical specifications including requirements, standards, parameters, and equipment specifications (type, model, capacity, make)"
    )
    
    eligibility_criteria: Optional[str] = Field(
        None,
        description="Eligibility criteria including seller type, experience requirements, certifications, financial requirements, and exemptions (MSE/Startup)"
    )
    
    supply_delivery_conditions: Optional[str] = Field(
        None,
        description="Supply and delivery conditions including delivery location, timeline/schedule, quantity variations, inspection requirements, and logistics"
    )
    
    commercial_terms: Optional[str] = Field(
        None,
        description="Commercial terms including tender price/estimated value, EMD, payment terms/schedule, contract terms, penalties, guarantees, and insurance"
    )
    
    warranty_cmc: Optional[str] = Field(
        None,
        description="Warranty period and terms, and Comprehensive Maintenance Contract (CMC/AMC) requirements including duration, scope, cost basis, and obligations"
    )
    
    other_details: Optional[str] = Field(
        None,
        description="Any other relevant tender details not covered in the above sections"
    )

    bid_details_table: Optional[List[dict]] = Field(
        default_factory=list,
        description="Structured key-value pairs extracted from the 'Bid Details' table in the PDF"
    )

    derived_facts: Optional[dict] = Field(
        default_factory=dict,
        description="Authoritative facts derived from post-extraction processing"
    )
    
    # Metadata
    extraction_method: str = Field(default="rag", description="Method used for extraction")
    confidence_score: Optional[float] = Field(None, description="Confidence score for extraction (0-1)")
    sections_found: List[str] = Field(default_factory=list, description="List of sections successfully extracted")

