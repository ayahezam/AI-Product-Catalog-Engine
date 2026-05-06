
import httpx
import os

def test_latest():
    base_url = "http://localhost:8000"
    job_id = "3af877db-8821-4c02-a811-57f663d0fc6c"
    
    try:
        url = f"{base_url}/api/v1/jobs/{job_id}/download"
        print(f"Requesting: {url}")
        
        with httpx.Client() as client:
            resp = client.get(url)
            
            print(f"Status: {resp.status_code}")
            print(f"Headers:")
            for k, v in resp.headers.items():
                print(f"  {k}: {v}")
            
            if resp.status_code == 200:
                print(f"Success! Content length: {len(resp.content)} bytes")
                # Save locally to ensure it can be opened
                with open("debug_downloaded.pdf", "wb") as f:
                    f.write(resp.content)
                print("Saved debug_downloaded.pdf")
            else:
                print(f"Error detail: {resp.text}")
                
    except Exception as e:
        print(f"Failed: {e}")

if __name__ == "__main__":
    test_latest()
