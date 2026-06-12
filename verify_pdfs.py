import asyncio
import json
from pathlib import Path
from modules.catalogue.services.pdf.generator import generate_full_catalogue_pdf

async def main():
    hazelnut_company = {
        "company_name": "SARL CEBON",
        "company_country": "Algeria",
        "company_export_years": "10",
        "company_main_activity": "Food Manufacturer",
    }
    hazelnut_product = {
        "product_name_en": "El Mordjene Roasted Hazelnut Chocolate Spread",
        "product_sku": "EL-MORD-01",
        # Intentionally omitting certifications, vision details, photo, and commercial details to test fixes
        "composition": "Sugar, palm oil, hazelnuts (13%), skimmed milk powder, cocoa powder",
        "net_weight": "750g",
    }

    argan_company = {
        "company_name": "Argan pure naturals",
        "company_quality_vision": "100% natural and pure.",
        "company_esg_commitments": "Women empowerment.",
    }
    argan_product = {
        "product_name_en": "Pure Organic Argan Oil",
        "moq": "100 L",
        "lead_time_days": "10",
        "price_indicative": "30",
        "price_currency": "USD",
        "certifications": [{"name": "Ecocert", "certifying_body": "Ecocert", "status": "Active", "valid_until": "2027", "verified": True}]
    }

    print("Generating Hazelnut (Default)...")
    pdf_h = await generate_full_catalogue_pdf(hazelnut_company, [hazelnut_product], {"compliance_score": 80})
    Path("test_hazelnut.pdf").write_bytes(pdf_h)
    print(f"Hazelnut PDF generated: {len(pdf_h)} bytes")

    print("Generating Argan (Compact)...")
    pdf_a_compact = await generate_full_catalogue_pdf(argan_company, [argan_product], {"compliance_score": 50}, template_style="compact")
    Path("test_argan_compact.pdf").write_bytes(pdf_a_compact)
    print(f"Argan PDF (Compact) generated: {len(pdf_a_compact)} bytes")

    print("Generating Argan (Minimal)...")
    pdf_a_minimal = await generate_full_catalogue_pdf(argan_company, [argan_product], {"compliance_score": 90}, template_style="minimal")
    Path("test_argan_minimal.pdf").write_bytes(pdf_a_minimal)
    print(f"Argan PDF (Minimal) generated: {len(pdf_a_minimal)} bytes")

if __name__ == "__main__":
    asyncio.run(main())
