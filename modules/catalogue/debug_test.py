"""Quick debug test to identify PDF generation failure."""
import httpx
import time
import json

BASE = "http://127.0.0.1:8000"

# Submit generation
data = {
    "company_name": "Test Company",
    "company_country": "Algeria",
    "product_name_fr": "Huile d olive vierge",
    "product_sku": "TEST-001",
    "country_of_origin": "Algeria",
    "target_markets": json.dumps(["EU"]),
    "certifications": json.dumps([]),
}

print("=== Submitting generation request ===")
r = httpx.post(f"{BASE}/api/v1/generate", data=data, timeout=30)
print(f"POST status: {r.status_code}")
result = r.json()
print(f"Result: {json.dumps(result, indent=2)}")

if r.status_code == 202:
    job_id = result["job_id"]
    for i in range(30):
        time.sleep(3)
        poll = httpx.get(f"{BASE}/api/v1/jobs/{job_id}", timeout=10)
        status = poll.json()
        s = status["status"]
        p = status["progress"]
        step = status.get("current_step", "")
        print(f"Poll {i+1}: status={s} progress={p} step={step}")
        if s in ("completed", "failed"):
            if status.get("error_message"):
                print(f"\n=== ERROR ===\n{status['error_message'][:2000]}")
            if status.get("download_url"):
                print(f"\nDownload: {status['download_url']}")
            break
    else:
        print("\nTIMEOUT: Job did not complete within 90 seconds")
