"""
ExportConnect — Full API Integration Test Script.
Executes a complete multipart/form-data POST to /api/v1/generate,
polls the job status, downloads the PDF, and verifies the pipeline.

Usage:
    python api_test.py

Requirements:
    - FastAPI server running on localhost:8000
    - Redis + Celery worker running (for async generation)
    - Or: test will detect synchronous fallback
"""

import json
import os
import sys
import time
import tempfile
from pathlib import Path
from datetime import datetime

import httpx

# ── Configuration ─────────────────────────────────────────────────────────
BASE_URL = os.environ.get("API_BASE_URL", "http://localhost:8000")
API_PREFIX = "/api/v1"
TIMEOUT = 30.0
POLL_INTERVAL = 2.0  # seconds between status checks
MAX_POLL_ATTEMPTS = 90  # max 3 minutes of polling


def _color(text: str, code: int) -> str:
    """ANSI color wrapper."""
    return f"\033[{code}m{text}\033[0m"


def _ok(msg: str):
    print(f"  {_color('✓', 32)} {msg}")


def _fail(msg: str):
    print(f"  {_color('✕', 31)} {msg}")


def _info(msg: str):
    print(f"  {_color('→', 36)} {msg}")


def _header(msg: str):
    print(f"\n{'═' * 70}")
    print(f"  {_color(msg, 1)}")
    print(f"{'═' * 70}")


def _create_mock_image(path: str):
    """Create a minimal valid JPEG file for testing."""
    # Minimal JPEG: SOI + APP0 + EOI
    jpeg_bytes = bytes([
        0xFF, 0xD8,  # SOI
        0xFF, 0xE0,  # APP0
        0x00, 0x10,  # Length
        0x4A, 0x46, 0x49, 0x46, 0x00,  # JFIF identifier
        0x01, 0x01,  # Version
        0x00,        # Units
        0x00, 0x01, 0x00, 0x01,  # Density
        0x00, 0x00,  # Thumbnail
        0xFF, 0xD9,  # EOI
    ])
    Path(path).write_bytes(jpeg_bytes)


def _create_mock_pdf(path: str):
    """Create a minimal valid PDF file for cert document testing."""
    pdf_content = b"""%PDF-1.4
1 0 obj
<< /Type /Catalog /Pages 2 0 R >>
endobj
2 0 obj
<< /Type /Pages /Kids [3 0 R] /Count 1 >>
endobj
3 0 obj
<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] >>
endobj
xref
0 4
0000000000 65535 f 
0000000009 00000 n 
0000000058 00000 n 
0000000115 00000 n 
trailer
<< /Size 4 /Root 1 0 R >>
startxref
206
%%EOF"""
    Path(path).write_bytes(pdf_content)


# ── Sample Data (mirrors tests/fixtures/sample_product.json) ──────────────
COMPANY_DATA = {
    "company_name": "Huileries du Tell",
    "company_country": "Algeria",
    "company_tagline": "Pure Algerian Excellence — Since 1982",
    "company_history": (
        "Founded in 1982 in Kabylie, Huileries du Tell has grown from a "
        "family-owned olive mill into one of Algeria's premier producers of "
        "extra-virgin olive oil. With over 40 years of expertise, we source "
        "olives exclusively from the fertile Tell Atlas region."
    ),
    "company_main_activity": (
        "Production and export of premium extra-virgin olive oil and "
        "olive-based products"
    ),
    "company_export_years": "15",
    "company_served_markets": json.dumps(["EU", "Gulf", "Africa"]),
    "company_industrial_capacity": (
        "Modern cold-press facility with 5,000 tonnes annual crushing capacity, "
        "ISO-certified laboratory, and temperature-controlled storage for 2,000 tonnes."
    ),
    "company_quality_vision": (
        "Our quality commitment is anchored in full traceability from grove to bottle."
    ),
    "company_esg_commitments": (
        "We invest in sustainable agriculture by supporting 200+ family-owned "
        "olive groves with organic transition programs."
    ),
}

PRODUCT_DATA = {
    "product_name_fr": "Huile d'Olive Extra Vierge — Récolte Précoce",
    "product_name_en": "Extra-Virgin Olive Oil — Early Harvest",
    "product_sku": "HVOO-EH-500",
    "hs_code": "1509.10",
    "brand": "Tell Gold",
    "country_of_origin": "Algeria",
    "composition": (
        "100% Extra-virgin olive oil. Single origin: Chemlal and Azeradj "
        "olive varieties from Tell Atlas region."
    ),
    "dimensions": "Bottle: 70mm diameter × 250mm height",
    "net_weight": "500 mL (458 g)",
    "gross_weight": "850 g (including glass bottle and cap)",
    "tolerances": "Net volume: ±1.5% as per EU Regulation 76/211/EEC",
    "applicable_norms": "Codex Alimentarius STAN 33-1981, EU Regulation 29/2012, IOC Trade Standard",
    "shelf_life": "24 months from bottling date",
    "storage_conditions": "Store in a cool, dry place. Optimal: 14–18°C.",
    "quality_norms": "Acidity ≤ 0.3%, Peroxide value ≤ 12 meq O2/kg",
    "regulatory_compliance_eu": (
        "Compliant with EU Regulation 29/2012 on marketing standards for olive oil."
    ),
    "regulatory_compliance_usa": "FDA registered facility. Compliant with 21 CFR Part 101.",
    "regulatory_compliance_other": "IANOR NF EN ISO standards. Gulf Standards GSO 498.",
    "tests_performed": (
        "Full physicochemical analysis per IOC methods. Organoleptic panel testing."
    ),
    "certifications": json.dumps([
        {
            "name": "Ecocert",
            "certifying_body": "Ecocert SA",
            "status": "Active",
            "valid_until": "2027-03-15",
            "document_path": "",
            "verified": False,
        },
        {
            "name": "ISO 22000",
            "certifying_body": "Bureau Veritas",
            "status": "Active",
            "valid_until": "2027-06-30",
            "document_path": "",
            "verified": False,
        },
    ]),
    "packaging_type": "Glass bottle with anti-drip pourer cap",
    "packaging_description": (
        "500mL dark glass bottle (UV protection), anti-drip pourer insert."
    ),
    "units_per_carton": "12",
    "cartons_per_pallet": "80",
    "cbm_volume": "0.018 CBM per carton",
    "pallet_weight": "780 kg (full Euro pallet)",
    "incoterms_available": json.dumps(["EXW", "FOB", "CIF"]),
    "departure_ports": json.dumps(["Algiers", "Oran"]),
    "monthly_capacity": "40,000 bottles (20 tonnes)",
    "moq": "500 cartons (6,000 bottles)",
    "lead_time_days": "14–21 days from order confirmation",
    "volume_flexibility": "Flexible up to 80,000 bottles/month during harvest season.",
    "price_currency": "USD",
    "price_indicative": "12.50 USD/bottle FOB Algiers (500mL)",
    "payment_conditions": (
        "30% advance on order confirmation, 70% against copy of B/L."
    ),
    "volume_discounts": "5% discount on orders ≥2,000 cartons.",
    "raw_material_origin": (
        "Olives sourced from 200+ family-owned groves in Tizi Ouzou and "
        "Béjaïa provinces, Tell Atlas region."
    ),
    "batch_traceability": (
        "Full lot traceability from grove to bottle. Each bottle carries a "
        "unique batch code."
    ),
    "environmental_impact": (
        "Carbon footprint: 0.8 kg CO2e per bottle. 40% solar-powered facility."
    ),
    "social_commitments": (
        "Fair pricing guarantee for olive growers (15% above market average)."
    ),
    "commercial_contact_name": "Karim Bouzid",
    "commercial_contact_email": "export@huileriesdutell.dz",
    "commercial_contact_phone": "+213 555 123 456",
    "quality_contact_name": "Dr. Amina Ferhat",
    "quality_contact_email": "quality@huileriesdutell.dz",
    "description_fr": (
        "Notre huile d'olive extra vierge récolte précoce est le fleuron de "
        "notre gamme. Pressée à froid dans les 6 heures suivant la cueillette."
    ),
    "description_en": (
        "Our early harvest extra-virgin olive oil is the flagship of our range. "
        "Cold-pressed within 6 hours of picking."
    ),
    "buyer_benefits_fr": json.dumps([
        "Acidité ultra-basse ≤ 0.3%",
        "Traçabilité complète du verger à la bouteille",
        "Certifications BIO (Ecocert) et ISO 22000",
        "Capacité de private label et packaging personnalisé",
    ]),
    "buyer_benefits_en": json.dumps([
        "Ultra-low acidity ≤ 0.3%",
        "Full traceability from grove to bottle",
        "Organic (Ecocert) and ISO 22000 certified",
        "Private label and custom packaging capability",
    ]),
    "export_arguments_fr": json.dumps([
        "Prix compétitif par rapport aux huiles italiennes",
        "Proximité géographique de l'UE",
        "Capacité de production flexible",
    ]),
    "export_arguments_en": json.dumps([
        "Competitive pricing versus Italian and Spanish oils",
        "Geographical proximity to EU — 3–5 day sea transit",
        "Flexible production capacity with seasonal peaks",
    ]),
    "esg_statement_fr": (
        "Huileries du Tell s'engage pour une agriculture durable et responsable."
    ),
    "esg_statement_en": (
        "Huileries du Tell is committed to sustainable and responsible agriculture."
    ),
    "target_markets": json.dumps(["EU", "Gulf"]),
    "target_languages": json.dumps(["FR", "EN"]),
}


def test_health_check(client: httpx.Client) -> bool:
    """Test the health endpoint."""
    _header("STEP 1 — Health Check")
    try:
        resp = client.get(f"{API_PREFIX}/health")
        if resp.status_code == 200:
            data = resp.json()
            _ok(f"Health OK — Status: {data.get('status', 'unknown')}")
            return True
        else:
            _fail(f"Health check failed — HTTP {resp.status_code}")
            return False
    except Exception as e:
        _fail(f"Cannot reach server: {e}")
        return False


def test_generate_catalogue(client: httpx.Client, tmp_dir: str) -> dict | None:
    """Submit a full multipart/form-data POST to /generate."""
    _header("STEP 2 — Submit Generation Request")

    # Create mock files
    photo_path = os.path.join(tmp_dir, "test_photo.jpg")
    cert_path = os.path.join(tmp_dir, "test_cert.pdf")
    _create_mock_image(photo_path)
    _create_mock_pdf(cert_path)
    _info(f"Created mock photo: {photo_path}")
    _info(f"Created mock cert: {cert_path}")

    # Build form data
    form_data = {**COMPANY_DATA, **PRODUCT_DATA}

    # Prepare files
    files = [
        ("product_photos", ("olive_oil_test.jpg", open(photo_path, "rb"), "image/jpeg")),
        ("cert_documents", ("ecocert.pdf", open(cert_path, "rb"), "application/pdf")),
    ]

    try:
        _info("Sending multipart POST to /api/v1/generate ...")
        resp = client.post(
            f"{API_PREFIX}/generate",
            data=form_data,
            files=files,
            timeout=TIMEOUT,
        )

        if resp.status_code == 202:
            data = resp.json()
            _ok(f"Job created — ID: {data.get('job_id')}")
            _ok(f"Status: {data.get('status')}")
            _ok(f"Poll URL: {data.get('poll_url')}")
            return data
        else:
            _fail(f"Unexpected status: HTTP {resp.status_code}")
            _fail(f"Response: {resp.text[:500]}")
            return None
    except Exception as e:
        _fail(f"Generation request failed: {e}")
        return None
    finally:
        # Close file handles
        for _, file_tuple in files:
            file_tuple[1].close()


def test_poll_job(client: httpx.Client, job_id: str) -> dict | None:
    """Poll the job status until completion or failure."""
    _header("STEP 3 — Poll Job Status")

    for attempt in range(1, MAX_POLL_ATTEMPTS + 1):
        try:
            resp = client.get(f"{API_PREFIX}/jobs/{job_id}")
            if resp.status_code != 200:
                _fail(f"Poll failed — HTTP {resp.status_code}")
                return None

            data = resp.json()
            status = data.get("status", "unknown")
            progress = data.get("progress", 0)
            step = data.get("current_step", "")

            _info(f"[{attempt}/{MAX_POLL_ATTEMPTS}] Status: {status} | "
                  f"Progress: {progress}% | Step: {step}")

            if status == "completed":
                _ok(f"Job completed! Download URL: {data.get('download_url')}")
                return data
            elif status == "failed":
                error = data.get("error_message", "No error message")
                _fail(f"Job FAILED: {error[:200]}")
                return data
            elif status in ("queued", "processing"):
                time.sleep(POLL_INTERVAL)
            else:
                _fail(f"Unknown status: {status}")
                return data

        except Exception as e:
            _fail(f"Poll error: {e}")
            time.sleep(POLL_INTERVAL)

    _fail(f"Timed out after {MAX_POLL_ATTEMPTS * POLL_INTERVAL}s")
    return None


def test_download_pdf(client: httpx.Client, job_id: str, tmp_dir: str) -> bool:
    """Download the generated PDF and verify it's valid."""
    _header("STEP 4 — Download PDF")

    try:
        resp = client.get(
            f"{API_PREFIX}/jobs/{job_id}/download",
            timeout=TIMEOUT,
        )

        if resp.status_code == 200:
            content_type = resp.headers.get("content-type", "")
            content_disp = resp.headers.get("content-disposition", "")
            pdf_bytes = resp.content

            _ok(f"PDF downloaded — {len(pdf_bytes):,} bytes")
            _ok(f"Content-Type: {content_type}")
            _ok(f"Content-Disposition: {content_disp}")

            # Verify it's a valid PDF (starts with %PDF)
            if pdf_bytes[:4] == b"%PDF":
                _ok("PDF header valid (%PDF magic bytes confirmed)")
            else:
                _fail("WARNING: File does not start with %PDF header")

            # Save to tmp for inspection
            output_path = os.path.join(tmp_dir, "downloaded_catalogue.pdf")
            Path(output_path).write_bytes(pdf_bytes)
            _ok(f"Saved to: {output_path}")

            return True
        elif resp.status_code == 404:
            _fail(f"PDF not found — {resp.json().get('detail', '')}")
            return False
        elif resp.status_code == 403:
            _fail(f"PDF blocked (strict mode) — {resp.json().get('detail', '')}")
            return False
        else:
            _fail(f"Download failed — HTTP {resp.status_code}")
            return False

    except Exception as e:
        _fail(f"Download error: {e}")
        return False


def test_verify_db_state(client: httpx.Client, job_id: str) -> bool:
    """Verify the job state in DB is consistent."""
    _header("STEP 5 — Verify Database State")

    try:
        resp = client.get(f"{API_PREFIX}/jobs/{job_id}")
        if resp.status_code != 200:
            _fail(f"Cannot read job state — HTTP {resp.status_code}")
            return False

        data = resp.json()
        status = data.get("status")
        progress = data.get("progress")
        error = data.get("error_message")

        _info(f"Final status: {status}")
        _info(f"Final progress: {progress}%")

        if status == "completed":
            if progress == 100:
                _ok("DB state consistent: completed + 100%")
            else:
                _fail(f"Inconsistent: completed but progress={progress}")
            if error:
                _fail(f"Warning: error_message present on completed job: {error[:100]}")
            return True

        elif status == "failed":
            _info(f"Error message: {error[:300] if error else 'None'}")
            _ok("DB state consistent: failure recorded properly")
            return True

        else:
            _fail(f"Job stuck in '{status}' state — potential Celery issue")
            return False

    except Exception as e:
        _fail(f"DB verification error: {e}")
        return False


def main():
    """Run the full API test suite."""
    print(f"\n{'═' * 70}")
    print(f"  {_color('EXPORTCONNECT — FULL API INTEGRATION TEST', 1)}")
    print(f"  Target: {BASE_URL}")
    print(f"  Time: {datetime.now().isoformat()}")
    print(f"{'═' * 70}")

    results = {}

    with httpx.Client(base_url=BASE_URL, timeout=TIMEOUT) as client:
        # Create temp directory for test artifacts
        with tempfile.TemporaryDirectory(prefix="exportconnect_test_") as tmp_dir:
            _info(f"Temp directory: {tmp_dir}")

            # Step 1: Health check
            results["health"] = test_health_check(client)
            if not results["health"]:
                _fail("Server unreachable — aborting tests")
                sys.exit(1)

            # Step 2: Submit generation
            gen_result = test_generate_catalogue(client, tmp_dir)
            results["generate"] = gen_result is not None

            if gen_result:
                job_id = gen_result["job_id"]

                # Step 3: Poll until completion
                poll_result = test_poll_job(client, job_id)
                results["poll"] = poll_result is not None

                if poll_result and poll_result.get("status") == "completed":
                    # Step 4: Download PDF
                    results["download"] = test_download_pdf(client, job_id, tmp_dir)
                else:
                    _info("Skipping download — job did not complete")
                    results["download"] = False

                # Step 5: Verify DB state
                results["db_state"] = test_verify_db_state(client, job_id)
            else:
                results["poll"] = False
                results["download"] = False
                results["db_state"] = False

    # ── Summary ───────────────────────────────────────────────────────────
    _header("TEST RESULTS SUMMARY")
    total = len(results)
    passed = sum(1 for v in results.values() if v)
    failed = total - passed

    for name, passed_flag in results.items():
        status = _color("PASS", 32) if passed_flag else _color("FAIL", 31)
        print(f"  {status}  {name}")

    print(f"\n  Total: {total} | Passed: {_color(str(passed), 32)} | "
          f"Failed: {_color(str(failed), 31 if failed else 32)}")

    if failed > 0:
        print(f"\n  {_color('Some tests failed. Check logs above.', 33)}")
        sys.exit(1)
    else:
        print(f"\n  {_color('All tests passed!', 32)}")
        sys.exit(0)


if __name__ == "__main__":
    main()
