"""Parser for extracting bid information from GEM website"""

import re
from datetime import datetime
from typing import List, Optional, Dict, Any, Tuple
from src.models.bid import Bid, BidStatus, BidType
from src.utils.exceptions import ExtractionError
from src.utils.logger import setup_logger

logger = setup_logger(__name__)


class BidParser:
    """Parse bid information from GEM website HTML/snapshot data"""
    
    DATE_FORMAT = "%d-%m-%Y %I:%M %p"
    
    @staticmethod
    def parse_bid_from_snapshot(snapshot_data: Dict[str, Any]) -> Optional[Bid]:
        """
        Parse a single bid from browser snapshot data
        
        Args:
            snapshot_data: Browser snapshot data containing bid information
        
        Returns:
            Bid object if parsing successful, None otherwise
        """
        try:
            # Extract bid number
            bid_number = BidParser._extract_bid_number(snapshot_data)
            if not bid_number:
                return None
            
            # Extract other fields
            ra_number = BidParser._extract_ra_number(snapshot_data)
            items = BidParser._extract_items(snapshot_data)
            quantity = BidParser._extract_quantity(snapshot_data)
            department, organization = BidParser._extract_department(snapshot_data)
            start_date, end_date = BidParser._extract_dates(snapshot_data)
            bid_doc_url, ra_doc_url, corrigendum_url = BidParser._extract_urls(snapshot_data)
            
            # Determine bid status based on end date
            status = BidParser._determine_status(end_date)
            
            return Bid(
                bid_number=bid_number,
                ra_number=ra_number,
                items=items or "N/A",
                quantity=quantity,
                department=department,
                organization=organization,
                start_date=start_date,
                end_date=end_date,
                status=status,
                bid_document_url=bid_doc_url,
                ra_document_url=ra_doc_url,
                corrigendum_url=corrigendum_url
            )
        except Exception as e:
            logger.error(f"Error parsing bid: {e}", exc_info=True)
            raise ExtractionError(f"Failed to parse bid: {e}") from e
    
    @staticmethod
    def _extract_bid_number(data: Dict[str, Any]) -> Optional[str]:
        """Extract bid number from snapshot data"""
        # Look for patterns like "GEM/2025/B/6794118"
        text = str(data).lower()
        pattern = r'gem/\d{4}/[b]/?\d+'
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return match.group(0).upper()
        return None
    
    @staticmethod
    def _extract_ra_number(data: Dict[str, Any]) -> Optional[str]:
        """Extract RA number from snapshot data"""
        text = str(data).lower()
        pattern = r'gem/\d{4}/r/?\d+'
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return match.group(0).upper()
        return None
    
    @staticmethod
    def _extract_items(data: Dict[str, Any]) -> Optional[str]:
        """Extract items/description from snapshot data"""
        # Look for "Items:" label followed by text
        text = str(data)
        pattern = r'items[:\s]+([^:]+?)(?:\n|quantity|department|$)'
        match = re.search(pattern, text, re.IGNORECASE | re.DOTALL)
        if match:
            return match.group(1).strip()
        return None
    
    @staticmethod
    def _extract_quantity(data: Dict[str, Any]) -> Optional[str]:
        """Extract quantity from snapshot data"""
        text = str(data)
        pattern = r'quantity[:\s]+(\d+)'
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return match.group(1)
        return None
    
    @staticmethod
    def _extract_department(data: Dict[str, Any]) -> Tuple[Optional[str], Optional[str]]:
        """Extract department and organization from snapshot data"""
        text = str(data)
        # Look for "Department Name And Address:" pattern
        pattern = r'department\s+name\s+and\s+address[:\s]+([^\n]+?)(?:\n|start\s+date|$)'
        match = re.search(pattern, text, re.IGNORECASE | re.DOTALL)
        if match:
            dept_text = match.group(1).strip()
            # Try to split department and organization
            parts = [p.strip() for p in dept_text.split('\n') if p.strip()]
            if len(parts) >= 2:
                return parts[0], parts[1]
            elif len(parts) == 1:
                return parts[0], None
        return None, None
    
    @staticmethod
    def _extract_dates(data: Dict[str, Any]) -> Tuple[Optional[datetime], Optional[datetime]]:
        """Extract start and end dates from snapshot data"""
        text = str(data)
        start_date = None
        end_date = None
        
        # Extract start date
        start_pattern = r'start\s+date[:\s]+(\d{2}-\d{2}-\d{4}\s+\d{1,2}:\d{2}\s+(?:am|pm))'
        match = re.search(start_pattern, text, re.IGNORECASE)
        if match:
            try:
                start_date = datetime.strptime(match.group(1), BidParser.DATE_FORMAT)
            except ValueError:
                logger.warning(f"Could not parse start date: {match.group(1)}")
        
        # Extract end date
        end_pattern = r'end\s+date[:\s]+(\d{2}-\d{2}-\d{4}\s+\d{1,2}:\d{2}\s+(?:am|pm))'
        match = re.search(end_pattern, text, re.IGNORECASE)
        if match:
            try:
                end_date = datetime.strptime(match.group(1), BidParser.DATE_FORMAT)
            except ValueError:
                logger.warning(f"Could not parse end date: {match.group(1)}")
        
        return start_date, end_date
    
    @staticmethod
    def _extract_urls(data: Dict[str, Any]) -> Tuple[Optional[str], Optional[str], Optional[str]]:
        """Extract document URLs from snapshot data"""
        # This is a placeholder - actual URL extraction would depend on
        # the structure of the browser snapshot
        # URLs are typically in href attributes or link elements
        bid_doc_url = None
        ra_doc_url = None
        corrigendum_url = None
        
        text = str(data)
        
        # Look for showbidDocument URLs
        bid_pattern = r'showbiddocument/(\d+)'
        match = re.search(bid_pattern, text, re.IGNORECASE)
        if match:
            bid_doc_url = f"https://bidplus.gem.gov.in/showbidDocument/{match.group(1)}"
        
        # Look for RA document URLs
        ra_pattern = r'showradocumentpdf/(\d+)'
        match = re.search(ra_pattern, text, re.IGNORECASE)
        if match:
            ra_doc_url = f"https://bidplus.gem.gov.in/showradocumentPdf/{match.group(1)}"
        
        return bid_doc_url, ra_doc_url, corrigendum_url
    
    @staticmethod
    def _determine_status(end_date: Optional[datetime]) -> BidStatus:
        """Determine bid status based on end date"""
        if not end_date:
            return BidStatus.UNKNOWN
        
        now = datetime.now()
        if end_date < now:
            return BidStatus.CLOSED
        else:
            return BidStatus.ONGOING
    
    @staticmethod
    def parse_multiple_bids(snapshot_data: List[Dict[str, Any]]) -> List[Bid]:
        """
        Parse multiple bids from snapshot data
        
        Args:
            snapshot_data: List of browser snapshot data
        
        Returns:
            List of Bid objects
        """
        bids = []
        for data in snapshot_data:
            try:
                bid = BidParser.parse_bid_from_snapshot(data)
                if bid:
                    bids.append(bid)
            except ExtractionError as e:
                logger.warning(f"Skipping bid due to parsing error: {e}")
                continue
        
        return bids

