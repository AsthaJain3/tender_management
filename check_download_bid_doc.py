
import requests
import json
import os

url = "http://localhost:5000/api/download-bid-document"
bid_number = "GEM/2026/B/7089075" # The problematic bid

payload = {
    "bid_number": bid_number,
    "pdf_url": f"https://bidplus.gem.gov.in/showbidDocument/{bid_number.split('/')[-1]}"
}

print(f"Sending POST request to {url} for bid {bid_number}...")
try:
    response = requests.post(url, json=payload)
    print(f"Status Code: {response.status_code}")
    print(f"Content-Type: {response.headers.get('Content-Type')}")
    print(f"Content-Disposition: {response.headers.get('Content-Disposition')}")
    
    content_len = len(response.content)
    print(f"Content Length: {content_len} bytes")
    
    if content_len > 0:
        filename = "downloaded_bid_doc.pdf"
        with open(filename, "wb") as f:
            f.write(response.content)
        print(f"Saved to {filename}")
        
        # Analyze content
        with open(filename, "rb") as f:
            header = f.read(20)
        print(f"File Header (hex): {header.hex()}")
        print(f"File Header (text): {header}")
        
        # Check if it looks like a PDF
        if b'%PDF-' in header:
            print("Verdict: Valid PDF signature found.")
        else:
            print("Verdict: NO PDF signature found.")
            # Print text preview
            try:
                print(f"Text preview: {header.decode('utf-8', errors='ignore')}")
            except:
                pass

except Exception as e:
    print(f"Request failed: {e}")
