
import sys
import os
print("Started script")
from io import BytesIO
from unittest.mock import MagicMock

# Add src to path
sys.path.append(os.getcwd())
print("Added to path")

try:
    from src.models.bid import Bid
    print("Imported Bid")
    from src.web.app import create_tender_brief_pdf_bytes
    print("Imported create_tender_brief_pdf_bytes")
except ImportError as e:
    print(f"Import Error: {e}")
    sys.exit(1)
except Exception as e:
    print(f"General Error during import: {e}")
    sys.exit(1)


def verify_pdf_generation():
    print("Verifying PDF Generation...")
    
    # Dummy Data
    try:
        print("Creating Bid object...")
        bid = Bid(bid_number="GEM/2025/B/TEST", items="Test Item", quantity="100")
        print(f"Bid created: {bid}")
    except Exception as e:
        print(f"Error creating Bid: {e}")
        import traceback
        traceback.print_exc()
        return False

    brief = {
        "tender_details_structured": {
            "tender_title": "Test Tender",
            "project_details": {"department": "Test Dept", "period": "1 Year"},
            "reference_numbers": {"tender_id": "GEM/2025/B/TEST", "rfp_reference": "REF-123"},
            "bid_timeline": {
                "rfp_publish_date": "2025-01-01",
                "bid_submission_end": "2025-02-01",
                "technical_proposal_opening": "2025-02-02",
                "bid_validity": "180 Days"
            }
        },
        "commercial_analysis": {
            "emd_requirements": "None",
            "estimated_value": "100000"
        },
        "executive_summary": "This is a test summary.",
        "scope_analysis": "Scope includes testing.",
        "eligibility_assessment": {"summary": "Eligible"},
        "key_concerns": ["None"],
        "recommendation": "GO",
        "action_items": ["Proceed"]
    }
    details = {}
    
    try:
        pdf_bytes = create_tender_brief_pdf_bytes(bid, brief, details)
        
        # Check if bytes were returned
        if not pdf_bytes:
             print("FAILURE: No bytes returned")
             return False
             
        # Check size
        size = pdf_bytes.getbuffer().nbytes
        print(f"PDF Generated. Size: {size} bytes")
        
        if size < 1000:
             print("WARNING: PDF size seems too small")
             
        # Save for manual inspection if needed
        with open("test_brief.pdf", "wb") as f:
            f.write(pdf_bytes.getvalue())
            
        print("SUCCESS: PDF generated and saved to test_brief.pdf")
        return True
        
    except Exception as e:
        print(f"FAILURE: Exception during generation: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    if verify_pdf_generation():
        sys.exit(0)
    else:
        sys.exit(1)
