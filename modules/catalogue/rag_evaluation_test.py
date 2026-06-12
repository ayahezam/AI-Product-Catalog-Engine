"""
================================================================================
RAG SYSTEM EVALUATION — CONTENT QUALITY TEST
ExportConnect AI — Read-Only Test, No PDF Generation
================================================================================
Round A: WITHOUT RAG context (_retrieve_section_context returns "")
Round B: WITH RAG context  (_retrieve_section_context returns real chunks)
Only retrieved_context changes between rounds. Everything else is identical.
================================================================================
"""

import asyncio
import sys
import io
import time
from datetime import datetime, timezone
from unittest.mock import patch

# Fix Windows console encoding
if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

# ── PRODUCT DATA (exact, do not modify) ──────────────────────────────────────

PRODUCT_DATA = {
    "product_name_fr":          "Huile de Coco Vierge Bio — Pression à Froid",
    "product_name_en":          "Organic Cold-Pressed Virgin Coconut Oil",
    "product_sku":              "OIL-CCO-BIO-500",
    "hs_code":                  "151311",
    "brand":                    "Algerian Pure Naturals",
    "country_of_origin":        "Algeria — Bejaia region",
    "composition":              "100% pure virgin coconut oil, cold-pressed, unrefined, no additives, no preservatives",
    "applicable_norms":         "EU Regulation 1169/2011, EU Organic Regulation 2018/848, Codex Alimentarius CODEX STAN 240-2003",
    "shelf_life":               "24 months from production date",
    "storage_conditions":       "Store in cool dry place 15-25 degrees C. Solidification below 24 degrees C is normal.",
    "quality_norms":            "ISO 22000:2018 Food Safety Management",
    "regulatory_compliance_eu": "Compliant — EU Organic Regulation 2018/848, EU Regulation 1169/2011 food labeling",
    "tests_performed":          "Peroxide value, free fatty acid content, moisture content — per batch, accredited laboratory CACQE Algeria",
    "certifications": [
        {
            "name":             "Agriculture Biologique (AB)",
            "certifying_body":  "Ecocert SA",
            "status":           "Active",
            "valid_until":      "2026-12-31",
            "verified":         True,
        },
        {
            "name":             "ISO 22000:2018",
            "certifying_body":  "Bureau Veritas Algeria",
            "status":           "Active",
            "valid_until":      "2027-03-15",
            "verified":         True,
        },
    ],
    "packaging_type":           "Glass bottle dark amber 500ml tamper-evident cap",
    "packaging_description":    "500ml dark amber glass bottle, bilingual FR/EN label, 12 bottles per master carton",
    "units_per_carton":         12,
    "cartons_per_pallet":       60,
    "cbm_volume":               "0.042 m3 per carton",
    "pallet_weight":            "approximately 420kg gross",
    "incoterms_available":      ["EXW", "FOB", "CIF", "DAP"],
    "departure_ports":          ["Algiers", "Bejaia"],
    "raw_material_origin":      "Coconuts from Ecocert-audited organic farms in Cote d'Ivoire and Ghana, cold-pressed in Algeria",
    "batch_traceability":       "Full lot traceability from raw material to shipment. Batch records retained 5 years.",
    "environmental_impact":     "Production facility 40% solar energy. All packaging recyclable. No plastic in primary packaging.",
    "social_commitments":       "85% of production staff from Bejaia region. Annual investment in local cooperative training.",
    "target_markets":           ["EU", "Gulf"],
    "target_languages":         ["EN"],
}

# ── RETRIEVAL QUERIES (per spec Part 3) ──────────────────────────────────────

TEST_SECTIONS = [
    {
        "label":    "Commercial Description",
        "section":  "commercial_description",
        "query":    "organic coconut oil EU organic regulation 2018/848 food safety B2B export",
        "category": "regulation",
        "n":        3,
    },
    {
        "label":    "Buyer Benefits",
        "section":  "buyer_benefits",
        "query":    "ISO 22000 certification meaning buyer benefit Ecocert organic food safety audit",
        "category": "certification",
        "n":        4,
    },
    {
        "label":    "Export Arguments",
        "section":  "export_arguments",
        "query":    "Algeria export FOB CIF Incoterms Mediterranean proximity EU market access",
        "category": "incoterms",
        "n":        3,
    },
    {
        "label":    "ESG Statement",
        "section":  "esg_statement",
        "query":    "organic certification ESG claims anti-greenwashing permitted statements traceability",
        "category": "esg",
        "n":        3,
    },
]


def build_safe_prompt_context(data: dict) -> dict:
    """Strip sensitive fields before passing to AI."""
    SENSITIVE = {
        "price_indicative", "price_currency", "payment_conditions",
        "volume_discounts", "monthly_capacity", "product_sku",
        "commercial_contact_name", "commercial_contact_email",
        "commercial_contact_phone", "quality_contact_name",
        "quality_contact_email",
    }
    return {k: v for k, v in data.items() if k not in SENSITIVE}


def run_retrieval_log(sections: list) -> dict:
    """
    Run retrieval for all 4 sections. Return dict of section -> formatted context.
    Logs all results to stdout per spec Part 5.
    """
    from modules.catalogue.services.rag.vector_client import retrieve_context, format_retrieved_context

    print("\nRETRIEVAL LOG:")
    retrieved = {}
    gaps = []
    coverage = {}

    for i, s in enumerate(sections, 1):
        print(f"\nSECTION {i} -- {s['label']}:")
        print(f"Query: \"{s['query']}\"")
        print(f"Filter: {{\"category\": \"{s['category']}\"}}")

        # Primary attempt — with category filter
        result = retrieve_context(
            query=s["query"],
            n_results=s["n"],
            filter_category=s["category"],
        )
        chunks = result["chunks"]

        # Retry without filter if empty
        if not chunks:
            print(f"WARNING: No chunks retrieved for {s['label']}. Retrying without filter...")
            result = retrieve_context(
                query=s["query"],
                n_results=s["n"],
            )
            chunks = result["chunks"]
            if not chunks:
                print(f"  Retry result: 0 chunks found. Category '{s['category']}' is a KNOWLEDGE BASE GAP.")
            else:
                print(f"  Retry result: {len(chunks)} chunks found (no filter).")

        print(f"Chunks retrieved: {len(chunks)}")

        for j, chunk in enumerate(chunks, 1):
            meta = chunk.get("metadata", {})
            source = meta.get("source", meta.get("title", "Unknown"))
            category = meta.get("category", "Unknown")
            score = chunk.get("relevance_score", "N/A")
            preview = chunk["content"][:150].replace("\n", " ")
            print(f"\nChunk {j}:")
            print(f"  Source:     {source}")
            print(f"  Category:   {category}")
            print(f"  Similarity: {score}")
            print(f"  Preview:    {preview}...")

        if not chunks:
            gaps.append(s["label"])
            retrieved[s["section"]] = ""
        else:
            coverage[s["category"]] = len(chunks)
            retrieved[s["section"]] = format_retrieved_context(chunks)

    return retrieved, gaps, coverage


async def run_section(func, ctx, forced_context: str) -> tuple:
    """
    Run one generation function with a controlled context string.
    Patches _retrieve_section_context at the nlp_engine module level
    so the injected context replaces whatever the RAG system would return.
    """
    import modules.catalogue.services.ai.nlp_engine as nlp

    t0 = time.time()
    # Patch: replace _retrieve_section_context to return our forced context
    with patch.object(nlp, "_retrieve_section_context", return_value=forced_context):
        try:
            result = await func(ctx)
        except Exception as e:
            result = f"[ERROR: {e}]"
    latency = int((time.time() - t0) * 1000)
    return result, latency


def count_tokens(result) -> int:
    """Approximate token count from result (list or str)."""
    if isinstance(result, list):
        return sum(len(str(item).split()) for item in result)
    return len(str(result).split())


def print_round(label: str, results: list):
    """Print a full round's results per spec Part 5."""
    print(f"\n{'='*65}")
    print(f"ROUND {label}")

    section_labels = ["COMMERCIAL DESCRIPTION", "BUYER BENEFITS", "EXPORT ARGUMENTS", "ESG STATEMENT"]
    metrics = []
    total_tokens = 0
    total_latency = 0

    for i, (section_label, (res, lat)) in enumerate(zip(section_labels, results), 1):
        print(f"\n--- SECTION {i}: {section_label} ---")
        if isinstance(res, list):
            for item in res:
                print(f"- {item}")
        else:
            print(res)
        tok = count_tokens(res)
        metrics.append((i, tok, lat))
        total_tokens += tok
        total_latency += lat

    print(f"\nROUND {label[0]} METRICS:")
    for i, tok, lat in metrics:
        print(f"  Section {i} -- tokens used: {tok}, latency: {lat}ms")
    print(f"  Total tokens:  {total_tokens}")
    print(f"  Total latency: {total_latency}ms")


async def main():
    # ── Import generation functions ──────────────────────────────────────────
    from modules.catalogue.services.ai.nlp_engine import (
        generate_commercial_description,
        generate_buyer_benefits,
        generate_export_arguments,
        generate_esg_statement,
        _groq_model,
    )
    from modules.catalogue.services.rag.vector_client import get_chroma_client, COLLECTION_NAME, get_embedding_function

    # ── Check RAG availability ───────────────────────────────────────────────
    try:
        client = get_chroma_client()
        emb_fn = get_embedding_function()
        col = client.get_collection(name=COLLECTION_NAME, embedding_function=emb_fn)
        doc_count = col.count()
        db_backend = "chromadb"
        rag_available = doc_count > 0
    except Exception as e:
        doc_count = 0
        db_backend = f"error: {e}"
        rag_available = False

    model_name = _groq_model()
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    print("=" * 65)
    print("RAG EVALUATION REPORT -- ExportConnect AI")
    print(f"Product: Organic Cold-Pressed Virgin Coconut Oil (OIL-CCO-BIO-500)")
    print(f"Model:       {model_name}")
    print(f"Temperature: 0.7")
    print(f"Date:        {now}")
    print("RAG STATUS:")
    print(f"  Vector DB backend:     {db_backend}")
    print(f"  Documents indexed:     {doc_count}")
    print(f"  RAG available:         {'YES' if rag_available else 'NO'}")

    if not rag_available:
        print("\nERROR: Knowledge base is empty or RAG client failed to initialize.")
        print("Run python knowledge_base/ingest.py to index documents first.")
        return

    # ── Run retrieval log ────────────────────────────────────────────────────
    retrieved_contexts, gaps, coverage = run_retrieval_log(TEST_SECTIONS)

    # ── Build sanitized product context ─────────────────────────────────────
    ctx = build_safe_prompt_context(PRODUCT_DATA)

    gen_functions = [
        generate_commercial_description,
        generate_buyer_benefits,
        generate_export_arguments,
        generate_esg_statement,
    ]
    section_keys = ["commercial_description", "buyer_benefits", "export_arguments", "esg_statement"]

    # ════════════════════════════════════════════════════════════════════════
    # ROUND A — WITHOUT RAG (force empty context for all sections)
    # ════════════════════════════════════════════════════════════════════════
    tasks_a = [
        run_section(fn, ctx, "")
        for fn in gen_functions
    ]
    results_a = await asyncio.gather(*tasks_a)
    print_round("A -- WITHOUT RAG CONTEXT", results_a)

    # ════════════════════════════════════════════════════════════════════════
    # ROUND B — WITH RAG (inject real retrieved context per section)
    # ════════════════════════════════════════════════════════════════════════
    tasks_b = [
        run_section(fn, ctx, retrieved_contexts.get(key, ""))
        for fn, key in zip(gen_functions, section_keys)
    ]
    results_b = await asyncio.gather(*tasks_b)
    print_round("B -- WITH RAG CONTEXT", results_b)

    # ── Closing block ────────────────────────────────────────────────────────
    print(f"\n{'='*65}")
    print("RETRIEVAL GAPS IDENTIFIED:")
    if gaps:
        for gap in gaps:
            print(f"  - {gap}: 0 chunks retrieved (missing knowledge base documents)")
    else:
        print("  None. All sections retrieved chunks successfully.")

    print("\nKNOWLEDGE BASE COVERAGE:")
    for cat, count in coverage.items():
        print(f"  - Category '{cat}': {count} chunk(s) retrieved successfully.")
    for s in TEST_SECTIONS:
        if s["category"] not in coverage:
            print(f"  - Category '{s['category']}': [GAP] No documents indexed for this category.")

    print("\nNEXT STEPS:")
    if gaps:
        missing_cats = [
            s["category"] for s in TEST_SECTIONS if s["label"] in gaps
        ]
        print(f"  Add documents for [{', '.join(missing_cats)}] to knowledge_base/documents/")
        print("  and re-run ingest.py")
    else:
        print("  RAG system is operational.")
        print("  Review Round A vs Round B outputs above to evaluate quality delta.")

    print("=" * 65)


if __name__ == "__main__":
    asyncio.run(main())
