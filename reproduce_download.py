import requests
import json
import time

url = "http://localhost:5001/api/tender-details"
payload = {
    "bid_id": "GEM/2026/B/7089075"
}

print(f"Sending request to {url}...")
start = time.time()
try:
    response = requests.post(url, json=payload, timeout=120)
    print(f"Status Code: {response.status_code}")
    print(f"Time taken: {time.time() - start:.2f}s")
    if response.status_code != 200:
        print("Response Text:", response.text)
    else:
        print("Success! Content length:", len(response.content))
except Exception as e:
    print(f"Request failed: {e}")
