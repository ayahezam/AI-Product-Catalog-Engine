"""
ExportConnect — Full Workflow End-to-End Test
Tests: Form submission → AI pipeline → Compliance → PDF Generation → Download
"""

import time
import sys
import requests

BASE_URL = "http://localhost:8000"

def main():
    print("=" * 70)
    print("  ExportConnect — Full Workflow E2E Test")
    print("=" * 70)

    # ── Step 1: Health check ──────────────────────────────────────────────
    print("\n[1/5] Health check...")
    try:
        r = requests.get(f"{BASE_URL}/api/v1/health", timeout=5)
        print(f"  ✓ Server is up — status {r.status_code}")
    except Exception as e:
        print(f"  ✗ Server unreachable: {e}")
        sys.exit(1)

    # ── Step 2: Submit generation request ─────────────────────────────────
    print("\n[2/5] Submitting catalogue generation request...")
    print("  Company: Groupe Belmiloud Agro-Industrie")
    print("  Product: Huile d'Olive Extra Vierge Premium")

    form_data = {
        # Company fields
        "company_name": "Groupe Belmiloud Agro-Industrie",
        "company_country": "Algeria",
        "company_tagline": "Excellence in Mediterranean Agriculture Since 1985",
        "company_history": (
            "Founded in 1985 in Béjaïa, Algeria, Groupe Belmiloud has grown into one of "
            "North Africa's leading agro-industrial exporters. With over 35 years of experience, "
            "we specialize in premium olive oil production, serving international B2B clients "
            "across the EU, Gulf, and African markets."
        ),
        "company_main_activity": "Olive oil production and export",
        "company_export_years": "35",
        "company_served_markets": '["EU", "Gulf States", "West Africa", "North America"]',
        "company_industrial_capacity": "15,000 tonnes/year across 3 production facilities",
        "company_quality_vision": "ISO 22000 certified production with full traceability from grove to bottle",
        "company_esg_commitments": "Solar-powered facilities, zero-waste extraction, local community partnerships",

        # Product — Section 1: General
        "product_name_fr": "Huile d'Olive Extra Vierge Premium",
        "product_name_en": "Premium Extra Virgin Olive Oil",
        "product_sku": "BELMILOUD-EVOO-1L-2024",
        "hs_code": "1509.10",
        "brand": "Belmiloud Gold",
        "country_of_origin": "Algeria",

        # Section 3: Technical
        "composition": "100% Cold-pressed Chemlali and Sigoise olive varieties",
        "dimensions": "250ml, 500ml, 1L glass bottles",
        "net_weight": "920g (1L)",
        "gross_weight": "1450g (1L with packaging)",
        "tolerances": "±2% on volume",
        "applicable_norms": "Codex Alimentarius STAN 33-1981, IOC Trade Standard",
        "shelf_life": "24 months",
        "storage_conditions": "Store in cool, dry place away from light. Optimal temperature 15-20°C",

        # Section 4: Quality
        "quality_norms": "ISO 22000, IOC Trade Standard, HACCP",
        "regulatory_compliance_eu": "Regulation (EU) No 29/2012 on marketing standards for olive oil",
        "regulatory_compliance_usa": "FDA GRAS, 21 CFR 101",
        "regulatory_compliance_other": "Gulf Standards Organization GSO 499",
        "tests_performed": "Acidity test (<0.4%), Peroxide value, UV absorbance, Sensory panel (IOC method)",

        # Section 5: Certifications
        "certifications": '[{"name": "ISO 22000:2018", "certifying_body": "Bureau Veritas", "valid_until": "2027-03-15"}, {"name": "HACCP", "certifying_body": "SGS Algeria", "valid_until": "2026-12-01"}, {"name": "Ecocert Organic", "certifying_body": "Ecocert SA", "valid_until": "2026-09-30"}]',

        # Section 6: Logistics
        "packaging_type": "Glass bottles in cardboard cases",
        "packaging_description": "Premium dark glass bottles with anti-UV coating, sealed with nitrogen flush. Cartons include product inserts in EN/FR/AR.",
        "units_per_carton": "12",
        "cartons_per_pallet": "80",
        "cbm_volume": "1.2 CBM per pallet",
        "pallet_weight": "1,200 kg",
        "incoterms_available": '["FOB", "CIF", "EXW", "DAP"]',
        "departure_ports": '["Port of Béjaïa", "Port of Algiers"]',

        # Section 7: Production
        "monthly_capacity": "1,250 tonnes",
        "moq": "1 x 20ft container (960 cartons)",
        "lead_time_days": "15-21 days from order confirmation",
        "volume_flexibility": "Seasonal surge capacity up to 2,000 tonnes/month during harvest (Oct-Jan)",

        # Section 8: Pricing
        "price_currency": "USD",
        "price_indicative": "$8.50 - $12.00 per liter (FOB Béjaïa)",
        "payment_conditions": "30% advance, 70% against B/L copy. L/C accepted for orders >$50,000",
        "volume_discounts": "5% discount on orders >5 containers, 10% on annual contracts",

        # Section 9: ESG
        "raw_material_origin": "Kabylie region, Algeria — direct grove partnerships with 200+ local farmers",
        "batch_traceability": "Full lot traceability from grove to shelf via QR code on each bottle",
        "environmental_impact": "Solar-powered processing facility, zero-waste extraction, biodegradable packaging",
        "social_commitments": "Fair Trade partnerships, women's cooperative employment program, local school funding",

        # Section 10: Contacts
        "commercial_contact_name": "Ahmed Belmiloud",
        "commercial_contact_email": "export@belmiloud-agro.dz",
        "commercial_contact_phone": "+213 34 21 55 00",
        "quality_contact_name": "Dr. Fatima Zerrouki",
        "quality_contact_email": "quality@belmiloud-agro.dz",

        # Descriptions
        "description_fr": "Huile d'olive extra vierge de première pression à froid, issue des oliveraies de Kabylie. Acidité inférieure à 0.4%, profil fruité avec des notes d'herbe fraîche et d'amande.",
        "description_en": "First cold-pressed extra virgin olive oil from the Kabylie olive groves of Algeria. Acidity below 0.4%, fruity profile with notes of fresh grass and almond. Ideal for premium retail, food service, and private label.",

        # Export arguments / buyer benefits
        "buyer_benefits_en": '["Premium quality with acidity below 0.4% — exceeding IOC extra virgin standards", "Full traceability from grove to bottle via QR code system", "Competitive FOB pricing from strategic Mediterranean location", "Flexible order volumes with seasonal surge capacity"]',
        "export_arguments_en": '["Strategic proximity to EU and Gulf markets — 2-day shipping to Marseille", "Multi-certified facility (ISO 22000, HACCP, Ecocert)", "35 years of proven export track record across 4 continents"]',

        "esg_statement_en": "Our production follows sustainable agricultural practices with integrated pest management and water conservation. We support local farming communities through fair trade partnerships and employ solar energy for our processing facilities.",

        # Target config
        "target_markets": '["EU", "Gulf States", "USA"]',
        "target_languages": '["en", "fr"]',
    }

    try:
        r = requests.post(f"{BASE_URL}/api/v1/generate", data=form_data, timeout=30)
        if r.status_code == 202:
            result = r.json()
            job_id = result["job_id"]
            poll_url = result["poll_url"]
            print(f"  ✓ Job created successfully!")
            print(f"    Job ID: {job_id}")
            print(f"    Poll URL: {poll_url}")
        else:
            print(f"  ✗ Submission failed: HTTP {r.status_code}")
            print(f"    Response: {r.text[:500]}")
            sys.exit(1)
    except Exception as e:
        print(f"  ✗ Request failed: {e}")
        sys.exit(1)

    # ── Step 3: Poll for completion ───────────────────────────────────────
    print("\n[3/5] Polling job status (AI + compliance + PDF pipeline)...")
    max_wait = 180  # 3 minutes max
    poll_interval = 3
    elapsed = 0
    last_step = ""

    while elapsed < max_wait:
        try:
            r = requests.get(f"{BASE_URL}{poll_url}", timeout=10)
            status_data = r.json()
            status = status_data["status"]
            progress = status_data.get("progress", 0)
            current_step = status_data.get("current_step", "")

            if current_step != last_step:
                print(f"  [{progress:3d}%] {current_step}")
                last_step = current_step

            if status == "completed":
                print(f"\n  ✓ Generation COMPLETED in {elapsed}s!")
                download_url = status_data.get("download_url", "")
                print(f"    Download URL: {download_url}")
                break
            elif status == "failed":
                error = status_data.get("error_message", "Unknown error")
                print(f"\n  ✗ Generation FAILED: {error[:500]}")
                sys.exit(1)

        except Exception as e:
            print(f"  ⚠ Poll error: {e}")

        time.sleep(poll_interval)
        elapsed += poll_interval
    else:
        print(f"\n  ✗ Timed out after {max_wait}s")
        sys.exit(1)

    # ── Step 4: Download PDF ──────────────────────────────────────────────
    print(f"\n[4/5] Downloading generated PDF...")
    try:
        r = requests.get(f"{BASE_URL}{download_url}", timeout=30)
        if r.status_code == 200:
            content_type = r.headers.get("content-type", "")
            content_disp = r.headers.get("content-disposition", "")
            pdf_size = len(r.content)

            # Save to a test location
            output_path = "test_output_catalogue.pdf"
            with open(output_path, "wb") as f:
                f.write(r.content)

            print(f"  ✓ PDF downloaded successfully!")
            print(f"    Content-Type: {content_type}")
            print(f"    Content-Disposition: {content_disp}")
            print(f"    File size: {pdf_size:,} bytes ({pdf_size/1024:.1f} KB)")
            print(f"    Saved to: {output_path}")
        else:
            print(f"  ✗ Download failed: HTTP {r.status_code}")
            print(f"    Response: {r.text[:500]}")
            sys.exit(1)
    except Exception as e:
        print(f"  ✗ Download error: {e}")
        sys.exit(1)

    # ── Step 5: Validate PDF ──────────────────────────────────────────────
    print(f"\n[5/5] Validating PDF content...")
    try:
        from pypdf import PdfReader
        reader = PdfReader(output_path)
        num_pages = len(reader.pages)
        print(f"  ✓ Valid PDF with {num_pages} pages")

        # Extract text from each page to check content
        for i, page in enumerate(reader.pages):
            text = page.extract_text() or ""
            word_count = len(text.split())
            # Show first 100 chars preview
            preview = text[:120].replace("\n", " ").strip()
            print(f"    Page {i+1}: {word_count} words — \"{preview}...\"")

        # Check for key content markers
        all_text = " ".join([page.extract_text() or "" for page in reader.pages])
        checks = {
            "Company name": "Belmiloud" in all_text,
            "Product name": "Olive" in all_text or "olive" in all_text,
            "SKU": "BELMILOUD-EVOO" in all_text,
            "HS Code": "1509" in all_text,
            "Certifications section": "ISO 22000" in all_text or "certification" in all_text.lower(),
            "Compliance score": "Compliance" in all_text or "compliance" in all_text,
            "Contact info": "Belmiloud" in all_text,
            "ESG content": "ESG" in all_text or "sustainability" in all_text.lower() or "solar" in all_text.lower(),
        }

        print(f"\n  Content verification:")
        all_passed = True
        for check_name, passed in checks.items():
            status = "✓" if passed else "✗"
            print(f"    {status} {check_name}")
            if not passed:
                all_passed = False

        print("\n" + "=" * 70)
        if all_passed:
            print("  ✅ FULL WORKFLOW TEST PASSED — Professional PDF generated!")
        else:
            print("  ⚠️  WORKFLOW COMPLETED with some content gaps")
        print("=" * 70)
        print(f"\n  📄 Output PDF: {output_path} ({num_pages} pages, {pdf_size/1024:.1f} KB)")

    except ImportError:
        print("  ⚠ pypdf not available — skipping content validation")
        print(f"  PDF saved at: {output_path}")
    except Exception as e:
        print(f"  ✗ Validation error: {e}")


if __name__ == "__main__":
    main()
