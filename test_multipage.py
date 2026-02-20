
import sys
import os
from io import BytesIO
from unittest.mock import MagicMock

# Add src to path
sys.path.append(os.getcwd())

try:
    from src.models.bid import Bid
    from src.web.app import create_tender_brief_pdf_bytes
except ImportError as e:
    print(f"Import Error: {e}")
    sys.exit(1)

def verify_multipage():
    print("Verifying Multi-page Capability...")
    
    # Dummy Data with HUGE Scope
    huge_text = "This is a repeated sentence to simulate a very long scope of work. " * 500  # ~6000 words? No, 13 words * 500 = 6500 words. Should be several pages.
    
    bid = Bid(bid_number="GEM/2025/B/MULTIPAGE", items="MultiPage Test", quantity="1")
    brief = {
        "tender_details_structured": {
            "tender_title": "Multi-Page Test Tender",
            "project_details": {"department": "Test Dept", "period": "1 Year"},
            "reference_numbers": {"tender_id": "GEM/2025/B/MULTIPAGE", "rfp_reference": "REF-MULTI"},
            "bid_timeline": {}
        },
        "executive_summary": "Short summary.",
        "scope_analysis": huge_text, # <--- The stress test
        "commercial_analysis": {},
        "eligibility_assessment": "Eligible",
        "key_concerns": ["None"],
        "recommendation": "GO",
        "action_items": ["Proceed"]
    }
    details = {}
    
    try:
        print(f"Generating PDF with Scope length: {len(huge_text)} chars...")
        pdf_bytes = create_tender_brief_pdf_bytes(bid, brief, details)
        
        with open("test_multipage.pdf", "wb") as f:
            f.write(pdf_bytes.getvalue())
            
        print("SUCCESS: PDF generated and saved to test_multipage.pdf")
        
    except Exception as e:
        print(f"FAILURE: {e}")
        # import traceback
        # traceback.print_exc()

if __name__ == "__main__":
    verify_multipage()
