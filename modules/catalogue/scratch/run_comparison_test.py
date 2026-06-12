"""
Section 8 — RAG Comparison Test
Objective: Compare AI generation output with and without knowledge base context.

Scenario: A 'Premium Medjool Dates' product targeted at the Saudi Arabian market.
The RAG system should pick up the Codex STAN 1-1985 (Food Labelling) chunks 
to improve the commercial description and compliance-related arguments.
"""

import asyncio
import json
import os
import sys
import io
from pathlib import Path
from unittest.mock import patch

# Force UTF-8 output
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

MODULE_ROOT = Path(__file__).parent.parent.resolve()
ENGINE_ROOT = MODULE_ROOT.parent.parent.resolve()

sys.path.insert(0, str(ENGINE_ROOT))
sys.path.insert(0, str(MODULE_ROOT))
os.chdir(MODULE_ROOT)

from modules.catalogue.services.ai.nlp_engine import (
    generate_commercial_description,
    generate_buyer_benefits,
    generate_esg_statement,
    suggest_hs_code
)

# --- Sample Product Data ----------------------------------------------------
SAMPLE_PRODUCT = {
    "product_name_en": "Premium Medjool Dates",
    "brand": "Oasis Gold",
    "country_of_origin": "Jordan",
    "composition": "100% Natural Medjool Dates, No added sugar, No preservatives",
    "description_en": "Hand-picked large Medjool dates from the Jordan Valley. Known for their caramel-like taste and chewy texture.",
    "hs_code": "080410",
    "target_markets": ["Saudi Arabia", "UAE", "Gulf"],
    "certifications": [{"name": "Organic"}, {"name": "HACCP"}],
}

SEP = "=" * 70
SEP2 = "-" * 70

async def run_comparison():
    print(f"\n{SEP}")
    print("SECTION 8 -- RAG COMPARISON TEST (NON-RAG vs RAG)")
    print(SEP)
    print(f"Product: {SAMPLE_PRODUCT['product_name_en']}")
    print(f"Markets: {', '.join(SAMPLE_PRODUCT['target_markets'])}")
    print(f"{SEP2}\n")

    # 1. NON-RAG GENERATION
    print(">>> [PHASE 1] Generating WITHOUT RAG Context...")
    with patch("services.ai.nlp_engine._retrieve_section_context", return_value=""):
        desc_no_rag = await generate_commercial_description(SAMPLE_PRODUCT)
        benefits_no_rag = await generate_buyer_benefits(SAMPLE_PRODUCT)
        esg_no_rag = await generate_esg_statement(SAMPLE_PRODUCT)
        hs_no_rag = await suggest_hs_code(SAMPLE_PRODUCT)

    # 2. RAG GENERATION
    print(">>> [PHASE 2] Generating WITH RAG Context (Knowledge Base Enabled)...")
    # This will use the real _retrieve_section_context which queries ChromaDB
    desc_rag = await generate_commercial_description(SAMPLE_PRODUCT)
    benefits_rag = await generate_buyer_benefits(SAMPLE_PRODUCT)
    esg_rag = await generate_esg_statement(SAMPLE_PRODUCT)
    hs_rag = await suggest_hs_code(SAMPLE_PRODUCT)

    # 3. RESULTS COMPARISON
    print(f"\n{SEP}")
    print("COMPARISON RESULTS")
    print(SEP)

    # Commercial Description
    print("\n[SECTION: COMMERCIAL DESCRIPTION]")
    print("\n--- WITHOUT RAG ---")
    print(desc_no_rag)
    print("\n--- WITH RAG (Codex/Regulations) ---")
    print(desc_rag)
    
    # Buyer Benefits
    print(f"\n{SEP2}")
    print("[SECTION: BUYER BENEFITS]")
    print("\n--- WITHOUT RAG ---")
    for b in benefits_no_rag: print(f"  • {b}")
    print("\n--- WITH RAG ---")
    for b in benefits_rag: print(f"  • {b}")

    # ESG / Compliance Signals
    print(f"\n{SEP2}")
    print("[SECTION: ESG & COMPLIANCE SIGNALS]")
    print("\n--- WITHOUT RAG ---")
    print(esg_no_rag)
    print("\n--- WITH RAG ---")
    print(esg_rag)

    # HS Code
    print(f"\n{SEP2}")
    print("[SECTION: HS CODE SUGGESTION]")
    print(f"Original: {SAMPLE_PRODUCT['hs_code']}")
    print(f"Non-RAG Suggestion: {hs_no_rag}")
    print(f"RAG Suggestion    : {hs_rag}")

    print(f"\n{SEP}")
    print("DONE -- Review the precision improvements in the RAG output.")
    print(SEP + "\n")

if __name__ == "__main__":
    asyncio.run(run_comparison())
