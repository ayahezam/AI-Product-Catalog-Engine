import httpx
import sys

try:
    resp = httpx.get("http://localhost:8000/api/v1/health")
    print(f"Status Code: {resp.status_code}")
    print(f"Response: {resp.json()}")
except Exception as e:
    print(f"Error: {e}")
    sys.exit(1)
