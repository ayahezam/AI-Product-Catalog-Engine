import sys
from pathlib import Path
import asyncio
from fastapi.testclient import TestClient
from main import app

with TestClient(app) as client:
    print("Registered routes:")
    for route in app.routes:
        print(f"  {route.path}")
        
    print("\nMaking request to /api/v1/catalogue/demo/coconut-oil")
    response = client.get("/api/v1/catalogue/demo/coconut-oil")
    print(f"Status: {response.status_code}")
    if response.status_code != 200:
        print(f"Error Body: {response.text}")
    else:
        print(f"Body: {response.json()}")

job_id = response.json().get("job_id")

import time
if job_id:
    for i in range(20):
        print(f"Checking job {job_id}...")
        res = client.get(f"/api/v1/catalogue/jobs/{job_id}")
        data = res.json()
        print(data)
        if data.get("status") == "completed":
            print("Finished!")
            break
        elif data.get("status") == "failed":
            print("Failed!")
            break
        time.sleep(2)
