
import httpx

def check_download():
    base_url = "http://localhost:8000"
    job_id = "4973f846-643f-440d-bf2a-3334beed665b"
    url = f"{base_url}/api/v1/jobs/{job_id}/download"
    
    print(f"Checking: {url}")
    try:
        with httpx.Client() as client:
            resp = client.get(url)
            print(f"Status: {resp.status_code}")
            print("Headers:")
            for k, v in resp.headers.items():
                print(f"  {k}: {v}")
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    check_download()
