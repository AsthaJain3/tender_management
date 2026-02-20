import requests
import json

url = "http://localhost:5001/api/search"
payload = {
    "query": "laptop",
    "type": "natural"
}
headers = {'Content-Type': 'application/json'}

try:
    response = requests.post(url, json=payload, headers=headers)
    print(f"Status Code: {response.status_code}")
    print(f"Response: {response.text}")
except Exception as e:
    print(f"Error: {e}")
