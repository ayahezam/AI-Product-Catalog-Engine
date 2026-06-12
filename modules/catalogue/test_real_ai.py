"""
ExportConnect - Real AI Generation Test (Sequential).
Calls Gemini/Groq APIs ONE AT A TIME to avoid rate limits.

Usage:
    1. Set GROQ_API_KEY and/or GEMINI_API_KEY in .env
    2. Run: .\venv\Scripts\python.exe test_real_ai.py
"""

import asyncio
import json
import os
import sys
from pathlib import Path
from datetime import datetime, timezone

sys.path.insert(0, str(Path(__file__).parent))

# Load .env manually
env_path = Path(".env")
if env_path.exists():
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            key = key.strip()
            value = value.strip()
            if key and value:
                os.environ.setdefault(key, value)


class _ObjFromDict:
    def __init__(self, d):
        self.__dict__.update(d)


def _p(msg: str):
    try:
        print(msg)
    except UnicodeEncodeError:
        print(msg.encode("ascii", errors="replace").decode())


async def main():
    _p("=" * 65)
    _p("  EXPORTCONNECT - REAL AI GENERATION TEST")
    _p("=" * 65)

    groq_key = os.environ.get("GROQ_API_KEY", "")
    gemini_key = os.environ.get("GEMINI_API_KEY", "")

    _p(f"\n  Groq API Key:   {'SET (' + groq_key[:8] + '...)' if groq_key else 'NOT SET'}")
    _p(f"  Gemini API Key: {'SET (' + gemini_key[:8] + '...)' if gemini_key else 'NOT SET'}")

    if not groq_key and not gemini_key:
        _p("\n  ERROR: No API keys found!")
        _p("  Get free keys:")
        _p("  - Groq:   https://console.groq.com")
        _p("  - Gemini: https://aistudio.google.com/apikey")
        sys.exit(1)

    provider = "Groq" if groq_key else "Gemini"
    _p(f"  Using: {provider}")

    # -- Load sample data --
    _p("\n> Loading sample product data...")
    with open("tests/fixtures/sample_product.json", "r", encoding="utf-8") as f:
        sample = json.load(f)

    product_data = sample["product"]
    company_data = sample["company"]
    _p(f"  Product: {product_data['product_name_en']}")
    _p(f"  Company: {company_data['name']}")

    # -- Step 1: Sanitize --
    _p("\n> STEP 1: Sanitizing data...")
    from modules.catalogue.services.sanitizer import build_safe_prompt_context
    safe_ctx = build_safe_prompt_context(product_data)
    _p(f"  Removed {len(product_data) - len(safe_ctx)} sensitive fields")

    # -- Step 2: Call AI SEQUENTIALLY (avoid rate limits) --
    _p(f"\n> STEP 2: Calling {provider} API for text generation...")
    _p("  Running 6 tasks SEQUENTIALLY (2s delay between each)...\n")

    from modules.catalogue.services.ai.nlp_engine import (
        generate_commercial_description,
        generate_buyer_benefits,
        generate_export_arguments,
        generate_esg_statement,
        generate_product_name_en,
        suggest_hs_code,
    )

    DELAY = 4  # seconds between API calls (Gemini free: 15 req/min)

    # Task 1: Product name
    _p("  [1/6] Generating product name...")
    ai_name = await generate_product_name_en(safe_ctx)
    _p(f"         -> {ai_name}")
    await asyncio.sleep(DELAY)

    # Task 2: Commercial description
    _p("  [2/6] Generating commercial description...")
    ai_description = await generate_commercial_description(safe_ctx)
    _p(f"         -> {len(ai_description)} chars")
    await asyncio.sleep(DELAY)

    # Task 3: Buyer benefits
    _p("  [3/6] Generating buyer benefits...")
    ai_benefits = await generate_buyer_benefits(safe_ctx)
    for i, b in enumerate(ai_benefits, 1):
        _p(f"         {i}. {b}")
    await asyncio.sleep(DELAY)

    # Task 4: Export arguments
    _p("  [4/6] Generating export arguments...")
    ai_arguments = await generate_export_arguments(safe_ctx)
    for i, a in enumerate(ai_arguments, 1):
        _p(f"         {i}. {a}")
    await asyncio.sleep(DELAY)

    # Task 5: ESG statement
    _p("  [5/6] Generating ESG statement...")
    ai_esg = await generate_esg_statement(safe_ctx)
    _p(f"         -> {len(ai_esg)} chars")
    await asyncio.sleep(DELAY)

    # Task 6: HS code
    _p("  [6/6] Verifying HS code...")
    ai_hs = await suggest_hs_code(safe_ctx)
    _p(f"         -> {ai_hs}")

    _p(f"\n  All 6 AI tasks completed via {provider}!")

    # -- Print full AI content --
    _p("\n" + "=" * 65)
    _p("  GENERATED AI CONTENT")
    _p("=" * 65)

    _p(f"\n  PRODUCT NAME: {ai_name}")
    _p(f"\n  COMMERCIAL DESCRIPTION:\n  {ai_description}")
    _p(f"\n  ESG STATEMENT:\n  {ai_esg}")
    _p(f"\n  HS CODE: {ai_hs}")

    # -- Step 3: Build context + PDF --
    _p(f"\n> STEP 3: Assembling + generating PDF...")

    ai_context = {
        "ai_commercial_description": ai_description,
        "ai_buyer_benefits": ai_benefits if isinstance(ai_benefits, list) else [],
        "ai_export_arguments": ai_arguments if isinstance(ai_arguments, list) else [],
        "ai_esg_statement": ai_esg,
        "ai_product_name_en": ai_name,
        "ai_hs_code_suggestion": ai_hs,
        "ai_photo_analyses": [],
        "ai_action_log": {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "nlp_tasks_count": 6,
            "vision_tasks_count": 0,
            "errors": [],
            "status": "completed",
            "provider": provider.lower(),
        },
    }

    company_data["id"] = "test-company-001"
    product_data["id"] = "test-product-001"
    product_data["company_id"] = "test-company-001"
    product_data["generation_status"] = "draft"

    compliance_result = {
        "score": 82,
        "passed": True,
        "flags": [
            "Ecocert certificate not verified (no document uploaded)",
            "ISO 22000 certificate not verified (no document uploaded)",
        ],
        "blocking_issues": [],
        "market_gaps": {"Gulf": ["halal_certification"]},
        "cert_verification_results": [
            {"cert_name": "Ecocert", "verified": False, "reason": "No document"},
            {"cert_name": "ISO 22000", "verified": False, "reason": "No document"},
        ],
    }

    from modules.catalogue.services.assembler import assemble_product_sheet_data
    assembled = assemble_product_sheet_data(
        product=_ObjFromDict(product_data),
        company=_ObjFromDict(company_data),
        compliance_result=compliance_result,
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
        overall_compliance=compliance_result,
    )

    output_dir = Path("outputs/test")
    output_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = output_dir / f"ai_catalogue_{ts}.pdf"
    output_path.write_bytes(pdf_bytes)

    _p(f"\n{'=' * 65}")
    _p(f"  PDF SAVED: {output_path.resolve()}")
    _p(f"  File size: {len(pdf_bytes):,} bytes")
    _p(f"  AI Provider: {provider} (REAL API calls)")
    _p(f"{'=' * 65}")


if __name__ == "__main__":
    asyncio.run(main())
