import asyncio
import json
from pathlib import Path
import sys

from modules.catalogue.services.assembler import assemble_product_sheet_data
from modules.catalogue.services.pdf.generator import generate_product_sheet_pdf
from modules.catalogue.services.compliance.engine import run_compliance_check

# Utility fake class for the assembler
class ObjFromDict:
    def __init__(self, d):
        self.__dict__.update(d)

async def main():
    print("Loading sample data...")
    fixture_path = Path("tests/fixtures/sample_product.json")
    with open(fixture_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    company_dict = data["company"]
    product_dict = data["product"]

    # 1. Run compliance check
    print("Running compliance engine...")
    compliance_result = await run_compliance_check(
        product_data=product_dict,
        target_markets=product_dict.get("target_markets", []),
        certifications=product_dict.get("certifications", [])
    )
    print(f"Compliance Score: {compliance_result['score']}/100")
    
    product_obj = ObjFromDict(product_dict)
    company_obj = ObjFromDict(company_dict)

    # 2. Assemble data
    print("Assembling product data for Jinja2...")
    assembled_data = assemble_product_sheet_data(
        product=product_obj,
        company=company_obj,
        compliance_result=compliance_result
    )

    company_data = {k: v for k, v in assembled_data.items() if k.startswith("company_")}
    company_data.update({
        "generation_timestamp": assembled_data.get("generation_timestamp"),
        "generation_year": assembled_data.get("generation_year"),
        "compliance_score": assembled_data.get("compliance_score"),
        "logo_path": "static/exportconnect_logo.png",
    })

    # 3. Generate PDF
    print("Generating High-Quality PDF Catalogue...")
    try:
        pdf_bytes = await generate_product_sheet_pdf(assembled_data)

        out_path = Path("EXPORTCONNECT_SAMPLE_CATALOGUE.pdf")
        out_path.write_bytes(pdf_bytes)
        print(f"\nSUCCESS! Generated {out_path.absolute()}")

    except Exception as e:
        print(f"\nERROR during PDF Generation: {e}")
        print("Important Note: If you see a GTK/gobject related error, the GTK3 installation needs to complete or PATH needs to be restarted.")

if __name__ == "__main__":
    asyncio.run(main())
