"""
Direct PDF generation test - bypasses Celery/Redis.
Loads sample_product.json, runs assembler, generates PDF.
"""

import asyncio
import json
import sys
from pathlib import Path
from datetime import datetime, timezone

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))


class _ObjFromDict:
    """Makes a dict accessible via attribute access."""
    def __init__(self, d):
        self.__dict__.update(d)


async def main():
    print("=" * 60)
    print("  EXPORTCONNECT - Direct PDF Generation Test")
    print("=" * 60)

    # -- 1. Load sample data ---
    fixture_path = Path("tests/fixtures/sample_product.json")
    print(f"\n> Loading sample data from: {fixture_path}")
    
    with open(fixture_path, "r", encoding="utf-8") as f:
        sample = json.load(f)

    company_data = sample["company"]
    product_data = sample["product"]

    print(f"  Company: {company_data['name']}")
    print(f"  Product: {product_data['product_name_en']}")
    print(f"  SKU: {product_data['product_sku']}")

    # -- 2. Build mock objects ---
    company_data["id"] = "test-company-001"
    product_data["id"] = "test-product-001"
    product_data["company_id"] = "test-company-001"
    product_data["generation_status"] = "draft"

    company_obj = _ObjFromDict(company_data)
    product_obj = _ObjFromDict(product_data)

    # -- 3. Mock compliance result ---
    compliance_result = {
        "score": 82,
        "passed": True,
        "flags": [
            "Ecocert certificate not verified (no document uploaded)",
            "ISO 22000 certificate not verified (no document uploaded)",
        ],
        "blocking_issues": [],
        "market_gaps": {
            "Gulf": ["halal_certification"],
        },
        "cert_verification_results": [
            {"cert_name": "Ecocert", "verified": False, "reason": "No document"},
            {"cert_name": "ISO 22000", "verified": False, "reason": "No document"},
        ],
    }

    print(f"  Compliance Score: {compliance_result['score']}")

    # -- 4. Build AI context (professional B2B content) ---
    print("\n> Building AI context (professional B2B content)...")
    
    ai_context = {
        "ai_commercial_description": (
            "Tell Gold (by Huileries du Tell) represents the pinnacle of Algerian olive oil "
            "production, combining traditional early-harvest methods with modern organic standards. "
            "This premium extra-virgin olive oil (EVOO) is cold-pressed exclusively from Chemlal "
            "and Azeradj olive varieties cultivated at 400-800m altitude in the Tell Atlas region. "
            "Harvested at the point of veraison, the oil delivers a naturally low acidity "
            "of 0.3% or less, significantly below the 0.8% EU threshold for extra-virgin "
            "classification. The product is celebrated for its high polyphenol content and has "
            "earned recognition for its exceptional sensory profile and purity. Ecocert-certified "
            "organic and ISO 22000 compliant, Tell Gold is positioned as a premium finishing oil "
            "ideal for high-end retail, gourmet hospitality, and health-conscious B2B importers "
            "targeting the EU, Gulf, and African markets."
        ),
        "ai_buyer_benefits": [
            "Ultra-low acidity (typically < 0.3%, Standard EVOO is 0.4-0.6%) with naturally high polyphenol and antioxidant levels",
            "Dual-certified: Ecocert organic (TN 99-30, USDA NOP, EU) and ISO 22000 (Bureau Veritas / FSSC 22000) food safety management",
            "Complete grove-to-bottle traceability with unique batch codes linking to harvest date, grove GPS, pressing date, and lab analysis",
            "Competitive FOB Algiers pricing with private labeling capability and custom packaging (2,400 bottles/hour automated line)",
        ],
        "ai_export_arguments": [
            "Geographic advantage: Algiers-to-EU maritime transit in 3-5 days, significantly faster than competing Mediterranean origins",
            "Price-quality positioning: premium cold-pressed quality at competitive rates versus equivalent Italian and Spanish oils",
            "Scalable supply: 40,000 bottles/month baseline, expandable to 80,000 during harvest season (October-January)",
            "Market-ready regulatory compliance: EU Reg. 29/2012, FDA 21 CFR Part 101, IOC Trade Standard, and Gulf Standards GSO 498 documentation in place",
        ],
        "ai_esg_statement": (
            "Huileries du Tell is committed to sustainable and responsible agriculture. "
            "The company supports over 200 family-owned olive groves in their organic transition "
            "through the Ecocert certification program. The production facility operates on 40% "
            "solar energy and maintains a zero-waste policy: olive pomace is converted to biomass "
            "fuel and wastewater to biogas, achieving a carbon footprint of 0.8 kg CO2e per bottle "
            "from farm to port. Social impact programs include fair pricing guarantees for growers "
            "(15% above market average), annual agricultural scholarships in Tizi Ouzou province, "
            "and a women's cooperative partnership for hand-picked premium lots."
        ),
        "ai_product_name_en": "Tell Gold Extra-Virgin Olive Oil - Early Harvest",
        "ai_hs_code_suggestion": "1509.10 - Virgin olive oil and fractions, not chemically modified",
        "ai_photo_analyses": [],
        "ai_action_log": {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "nlp_tasks_count": 6,
            "vision_tasks_count": 0,
            "errors": [],
            "status": "completed (professional content)",
        },
    }

    print("  [OK] Professional B2B content built (6 sections)")

    # -- 5. Run assembler ---
    print("\n> Running assembler...")
    
    from modules.catalogue.services.assembler import assemble_product_sheet_data
    assembled = assemble_product_sheet_data(
        product=product_obj,
        company=company_obj,
        compliance_result=compliance_result,
        ai_context=ai_context,
    )

    print(f"  [OK] Assembled {len(assembled)} template variables")

    # -- 6. Generate PDF ---
    print("\n> Generating PDF via WeasyPrint...")
    
    from modules.catalogue.services.pdf.generator import generate_full_catalogue_pdf

    company_render = {k: v for k, v in assembled.items() if k.startswith("company_")}
    company_render.update({
        "generation_timestamp": assembled.get("generation_timestamp"),
        "generation_year": assembled.get("generation_year"),
        "compliance_score": assembled.get("compliance_score"),
        "logo_path": "",
    })

    pdf_bytes = await generate_full_catalogue_pdf(
        company_data=company_render,
        products_data=[assembled],
        overall_compliance=compliance_result,
    )

    print(f"  [OK] PDF generated - {len(pdf_bytes):,} bytes")

    # -- 7. Save PDF ---
    output_dir = Path("outputs/test")
    output_dir.mkdir(parents=True, exist_ok=True)
    
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = output_dir / f"test_catalogue_{timestamp}.pdf"
    output_path.write_bytes(pdf_bytes)

    print(f"\n{'=' * 60}")
    print(f"  [OK] PDF SAVED: {output_path.resolve()}")
    print(f"  [OK] File size: {len(pdf_bytes):,} bytes")
    print(f"{'=' * 60}")
    
    return str(output_path.resolve())


if __name__ == "__main__":
    result = asyncio.run(main())
