"""
ExportConnect - Test with a NEW product (Deglet Nour Dates).
No hardcoded AI content. No fixture file. Fresh data.
"""

import asyncio
import json
import os
import sys
from pathlib import Path
from datetime import datetime, timezone

sys.path.insert(0, str(Path(__file__).parent))

# Load .env
for line in Path(".env").read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, _, v = line.partition("=")
        if k.strip() and v.strip():
            os.environ.setdefault(k.strip(), v.strip())


class _Obj:
    def __init__(self, d):
        self.__dict__.update(d)


def _p(msg):
    try:
        print(msg)
    except UnicodeEncodeError:
        print(msg.encode("ascii", errors="replace").decode())


# ---- A completely different product ----
COMPANY = {
    "id": "dz-dates-001",
    "name": "Dattes de Tolga SARL",
    "country": "Algeria",
    "address": "Zone Industrielle, Tolga, Biskra, Algeria",
    "tagline": "Premium Saharan Dates Since 1995",
    "main_activity": "Cultivation, processing and export of premium Algerian dates",
    "export_years": 22,
    "served_markets": ["EU", "Gulf", "North America", "Japan"],
    "industrial_capacity": "800 tonnes/year, 3 packaging lines",
    "quality_certifications_company": "ISO 9001, BRC Food Safety, HACCP",
    "number_of_employees": 120,
}

PRODUCT = {
    "id": "prod-dates-001",
    "company_id": "dz-dates-001",
    "generation_status": "draft",
    "product_name_fr": "Dattes Deglet Nour - Branchees Extra",
    "product_name_en": "Deglet Nour Dates - Branch Premium",
    "product_sku": "DT-DN-BR-1KG",
    "brand": "Sahara Gold",
    "hs_code": "0804.10",
    "country_of_origin": "Algeria (Tolga, Biskra - Ziban Oasis)",
    "composition": "100% natural Deglet Nour dates, branch-attached, no additives, no sugar added, no preservatives",
    "net_weight": "1 kg",
    "gross_weight": "1.15 kg",
    "dimensions": "30cm x 20cm x 8cm",
    "shelf_life": "18 months from packaging date at ambient temperature",
    "storage_conditions": "Store in cool, dry place between 5-18C. Avoid direct sunlight.",
    "description_fr": "Deglet Nour branchees de qualite Extra, cueillies a maturite optimale dans les oasis du Ziban. Texture fondante, couleur ambre translucide, gout de miel caracteristique.",
    "description_en": "Premium branch-attached Deglet Nour dates handpicked at optimal maturity from the Ziban oases. Translucent amber color, melt-in-mouth texture, characteristic honey flavor.",
    "quality_norms": "Codex Alimentarius STAN 143-1985, UNECE DDP-08, EU Reg 1881/2006 (contaminants)",
    "applicable_norms": "EU organic regulation 2018/848, USDA NOP 7 CFR 205, JAS Organic",
    "certifications": [
        {"name": "BRC Food Safety", "certifying_body": "SGS", "valid_until": "2027-03-15"},
        {"name": "HACCP", "certifying_body": "Bureau Veritas", "valid_until": "2026-12-01"},
        {"name": "USDA Organic", "certifying_body": "Ecocert ICO", "valid_until": "2027-06-30"},
        {"name": "Halal", "certifying_body": "IMANOR", "valid_until": "2027-01-15"},
    ],
    "target_markets": ["EU", "Gulf", "North America", "Japan"],
    "regulatory_compliance_eu": "Compliant with EU Reg 1881/2006, EU Reg 396/2005 (pesticide MRLs), EU Reg 2018/848 (organic)",
    "regulatory_compliance_usa": "FDA 21 CFR 101, USDA NOP certified, FSVP compliant",
    "regulatory_compliance_other": "Gulf Standards GSO 1016, Japanese Agricultural Standard (JAS)",
    "packaging_type": "1kg kraft window box, MAP (Modified Atmosphere Packaging) for freshness",
    "packaging_description": "Premium kraft cardboard box with transparent window, food-grade inner tray, MAP sealed",
    "units_per_carton": 12,
    "cartons_per_pallet": 80,
    "cbm_volume": "0.042 m3 per carton",
    "incoterms_available": ["FOB", "CIF", "DAP"],
    "departure_ports": ["Algiers", "Skikda"],
    "batch_traceability": "Full palm-to-pack traceability with QR code linking to grove, harvest date, and lab certificate",
    "raw_material_origin": "Tolga palm groves, Ziban oasis region, Biskra province - UNESCO-recognized traditional farming area",
    "environmental_impact": "Drip irrigation reducing water use by 40%, solar-powered sorting facility, 100% biodegradable packaging",
    "social_commitments": "Direct partnerships with 350 smallholder palm farmers, guaranteed minimum price, harvest season employment for 400+ seasonal workers",
    "tests_performed": "Moisture content, sugar profile, pesticide residues (EU MRLs), heavy metals, microbiological (Salmonella, E.coli, molds)",
    # Sensitive fields (will be stripped by sanitizer)
    "monthly_capacity": "65 tonnes",
    "moq": "1 full pallet (960 kg)",
    "lead_time_days": 14,
    "price_currency": "USD",
    "price_indicative": "4.80/kg FOB",
    "payment_conditions": "30% advance, 70% against B/L",
    "volume_discounts": "5% for 5+ pallets, 10% for full container",
    "volume_flexibility": "Can scale to 120 tonnes/month during harvest (Oct-Dec)",
    "commercial_contact_email": "export@dattestolga.dz",
    "commercial_contact_phone": "+213 33 XX XX XX",
    "quality_contact_email": "quality@dattestolga.dz",
    "commercial_contact_name": "Karim Benali",
    "quality_contact_name": "Dr. Amina Khelif",
}


async def main():
    _p("=" * 65)
    _p("  EXPORTCONNECT - NEW PRODUCT TEST (Deglet Nour Dates)")
    _p("=" * 65)

    _p(f"\n  Product: {PRODUCT['product_name_en']}")
    _p(f"  Company: {COMPANY['name']}")
    _p(f"  Using: Groq (llama-3.3-70b)")

    # Sanitize
    _p("\n> Sanitizing data...")
    from modules.catalogue.services.sanitizer import build_safe_prompt_context
    safe_ctx = build_safe_prompt_context(PRODUCT)
    _p(f"  Removed {len(PRODUCT) - len(safe_ctx)} sensitive fields")

    # Real AI generation
    _p("\n> Calling Groq API (6 tasks sequentially)...\n")
    from modules.catalogue.services.ai.nlp_engine import (
        generate_commercial_description,
        generate_buyer_benefits,
        generate_export_arguments,
        generate_esg_statement,
        generate_product_name_en,
        suggest_hs_code,
    )

    DELAY = 3

    _p("  [1/6] Product name...")
    ai_name = await generate_product_name_en(safe_ctx)
    _p(f"         -> {ai_name}")
    await asyncio.sleep(DELAY)

    _p("  [2/6] Commercial description...")
    ai_desc = await generate_commercial_description(safe_ctx)
    _p(f"         -> {len(ai_desc)} chars generated")
    await asyncio.sleep(DELAY)

    _p("  [3/6] Buyer benefits...")
    ai_benefits = await generate_buyer_benefits(safe_ctx)
    for i, b in enumerate(ai_benefits, 1):
        _p(f"         {i}. {b}")
    await asyncio.sleep(DELAY)

    _p("  [4/6] Export arguments...")
    ai_args = await generate_export_arguments(safe_ctx)
    for i, a in enumerate(ai_args, 1):
        _p(f"         {i}. {a}")
    await asyncio.sleep(DELAY)

    _p("  [5/6] ESG statement...")
    ai_esg = await generate_esg_statement(safe_ctx)
    _p(f"         -> {len(ai_esg)} chars generated")
    await asyncio.sleep(DELAY)

    _p("  [6/6] HS code verification...")
    ai_hs = await suggest_hs_code(safe_ctx)
    _p(f"         -> {ai_hs}")

    _p("\n  All 6 tasks done!")

    # Print full content
    _p("\n" + "=" * 65)
    _p("  FULL AI-GENERATED CONTENT")
    _p("=" * 65)
    _p(f"\n  NAME: {ai_name}")
    _p(f"\n  DESCRIPTION:\n  {ai_desc}")
    _p(f"\n  ESG:\n  {ai_esg}")
    _p(f"\n  HS CODE: {ai_hs}")

    # Build PDF
    _p("\n> Generating PDF...")
    ai_context = {
        "ai_commercial_description": ai_desc,
        "ai_buyer_benefits": ai_benefits,
        "ai_export_arguments": ai_args,
        "ai_esg_statement": ai_esg,
        "ai_product_name_en": ai_name,
        "ai_hs_code_suggestion": ai_hs,
        "ai_photo_analyses": [],
        "ai_action_log": {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "nlp_tasks_count": 6, "errors": [], "status": "completed", "provider": "groq",
        },
    }

    compliance = {
        "score": 91,
        "passed": True,
        "flags": ["Halal certificate expires in 9 months - plan renewal"],
        "blocking_issues": [],
        "market_gaps": {},
        "cert_verification_results": [
            {"cert_name": "BRC", "verified": True, "reason": "Document valid"},
            {"cert_name": "HACCP", "verified": True, "reason": "Document valid"},
            {"cert_name": "USDA Organic", "verified": True, "reason": "Document valid"},
            {"cert_name": "Halal", "verified": True, "reason": "Document valid"},
        ],
    }

    from modules.catalogue.services.assembler import assemble_product_sheet_data
    assembled = assemble_product_sheet_data(
        product=_Obj(PRODUCT),
        company=_Obj(COMPANY),
        compliance_result=compliance,
        ai_context=ai_context,
    )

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
        overall_compliance=compliance,
    )

    out = Path("outputs/test")
    out.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = out / f"dates_catalogue_{ts}.pdf"
    path.write_bytes(pdf_bytes)

    _p(f"\n{'=' * 65}")
    _p(f"  PDF SAVED: {path.resolve()}")
    _p(f"  Size: {len(pdf_bytes):,} bytes")
    _p(f"  Product: Deglet Nour Dates (NOT olive oil)")
    _p(f"  AI: Groq llama-3.3-70b (REAL API)")
    _p(f"{'=' * 65}")


if __name__ == "__main__":
    asyncio.run(main())
