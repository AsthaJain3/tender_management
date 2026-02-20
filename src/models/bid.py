"""Bid data models"""

from datetime import datetime
from enum import Enum
from typing import Optional, List
from pydantic import BaseModel, Field


class BidStatus(str, Enum):
    """Bid status enumeration"""
    ONGOING = "ongoing"
    CLOSED = "closed"
    CANCELLED = "cancelled"
    UNKNOWN = "unknown"


class BidType(str, Enum):
    """Bid type enumeration"""
    PRODUCT = "product"
    SERVICE = "service"
    CUSTOM = "custom"
    BID_TO_RA = "bid_to_ra"
    BOQ = "boq"
    RATE_CONTRACT = "rate_contract"
    ALL = "all"


class Bid(BaseModel):
    """Bid information model"""
    bid_number: str = Field(..., description="Unique bid number (e.g., GEM/2025/B/6794118)")
    ra_number: Optional[str] = Field(None, description="Request for Auction number")
    items: str = Field(..., description="Items or description of the bid")
    quantity: Optional[str] = Field(None, description="Quantity required")
    department: Optional[str] = Field(None, description="Department name")
    organization: Optional[str] = Field(None, description="Organization name")
    # Keep dates as raw strings because GeM uses mixed formats (e.g. '21-12-2025 5:00 PM' or '13-12-2025 18:24'). These
    # can be parsed into datetime objects later if needed, but we don't want to reject valid data at this stage.
    start_date: Optional[str] = Field(None, description="Bid start date and time as displayed on the site")
    end_date: Optional[str] = Field(None, description="Bid end date and time as displayed on the site")
    bid_type: Optional[BidType] = Field(default=None, description="Type of bid")
    status: BidStatus = Field(default=BidStatus.UNKNOWN, description="Bid status")
    # URLs may be absolute or relative paths; store them as strings and let callers normalize as needed.
    bid_document_url: Optional[str] = Field(None, description="URL or path to bid document")
    ra_document_url: Optional[str] = Field(None, description="URL or path to RA document")
    corrigendum_url: Optional[str] = Field(None, description="URL or path to corrigendum/representation")
    extracted_at: datetime = Field(default_factory=datetime.now, description="When this data was extracted")
    
    class Config:
        use_enum_values = True
        json_encoders = {
            datetime: lambda v: v.isoformat(),
        }


class BidResponse(BaseModel):
    """Response model containing a list of bids for structured output"""
    bids: List[Bid] = Field(..., description="List of bid information extracted from the page")

