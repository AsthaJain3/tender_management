
import requests
import json
import os

url = "http://localhost:5000/api/tender-brief-pdf"

# Mock data usually returned by generate_tender_brief
# We need 'brief', 'bid', and 'details'
mock_data = {
    "bid": {
        "bid_number": "GEM/2025/B/9999999",
        "items": "Test Item",
        "quantity": "100",
        "department": "Test Dept",
        "organization": "Test Org",
        "start_date": "2025-01-01",
        "end_date": "2025-01-31"
    },
    "details": {
        "scope_of_work": "Test Scope",
        "eligibility_criteria": "Test Eligibility",
        "technical_specification": "Test Specs",
        "commercial_terms": "Test Terms",
        "sections_found": ["scope_of_work"]
    },
    "brief": {
        "recommendation": "GO",
        "executive_summary": "This is a test summary.",
        "scope_analysis": "Scope is clear.",
        "eligibility_assessment": {"summary": "Eligible", "feasibility": "HIGH"},
        "technical_feasibility": {"summary": "Feasible", "feasibility": "HIGH"},
        "commercial_analysis": {"summary": "Good terms", "feasibility": "HIGH"},
        "risk_assessment": {"compliance_risk": "LOW", "overall_risk": "LOW"},
        "tender_info": {"tender_id": "GEM/2025/B/9999999"}
    }
}

print(f"Sending POST request to {url}...")
try:
    response = requests.post(url, json=mock_data)
    print(f"Status Code: {response.status_code}")
    print(f"Content-Type: {response.headers.get('Content-Type')}")
    print(f"Content-Disposition: {response.headers.get('Content-Disposition')}")
    print(f"Content Length: {len(response.content)}")
    
    if response.status_code == 200:
        with open("test_brief.pdf", "wb") as f:
            f.write(response.content)
        print("Saved to test_brief.pdf")
        
        # Check file header
        with open("test_brief.pdf", "rb") as f:
            header = f.read(5)
        print(f"File Header: {header}")
    else:
        print("Response Text:", response.text[:500])

except Exception as e:
    print(f"Request failed: {e}")
