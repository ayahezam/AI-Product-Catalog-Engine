"""
Phase 1 + Phase 2 combined runner:
  1. Ingest all documents in knowledge_base/documents/ into ChromaDB
  2. Run 20 manual retrieval quality tests and print results

Run from catalogue module root:
  python scratch/ingest_and_test_retrieval.py
"""

import sys
import os
import io
from pathlib import Path

# UTF-8 output on Windows
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

# Path setup
MODULE_ROOT = Path(__file__).parent.parent.resolve()
ENGINE_ROOT = MODULE_ROOT.parent.parent.resolve()
sys.path.insert(0, str(ENGINE_ROOT))
sys.path.insert(0, str(MODULE_ROOT))
os.chdir(MODULE_ROOT)

from modules.catalogue.services.rag.vector_client import ingest_documents, retrieve_context

SEP  = "=" * 60
SEP2 = "-" * 60

# ============================================================
# PHASE 1 — INGEST
# ============================================================

DOCS_DIR = MODULE_ROOT / "knowledge_base" / "documents"

print(f"\n{SEP}")
print("PHASE 1 -- INGESTING KNOWLEDGE BASE")
print(f"Docs dir: {DOCS_DIR}")
print(SEP)

report = ingest_documents(DOCS_DIR)

print(f"\nINGESTION SUMMARY:")
print(f"  Total files   : {report['total_files']}")
print(f"  Ingested OK   : {report['successfully_ingested']}")
print(f"  Failed        : {report['failed']}")
print(f"  Total words   : {report['total_words_ingested']:,}")

if report["errors"]:
    print("\n  ERRORS:")
    for e in report["errors"]:
        print(f"    X {e['file']}: {e['error']}")

# ============================================================
# PHASE 2 — RETRIEVAL QUALITY TESTS
# ============================================================

# 20 realistic queries spanning the knowledge base
RETRIEVAL_TESTS = [
    # --- Codex / labelling ---
    {
        "label": "CODEX-01  Food label mandatory fields",
        "query": "mandatory information required on food labels prepackaged",
        "market": None, "category": "codex",
    },
    {
        "label": "CODEX-02  Allergen labelling rules",
        "query": "allergen declaration food label requirements",
        "market": None, "category": "codex",
    },
    {
        "label": "CODEX-03  Net weight / net content declaration",
        "query": "net weight quantity declaration prepackaged food label",
        "market": None, "category": "codex",
    },

    # --- EU regulations ---
    {
        "label": "EU-01  EU food labelling regulation 1169/2011",
        "query": "EU food information consumers regulation 1169 labelling requirements",
        "market": "EU", "category": "eu_regulations",
    },
    {
        "label": "EU-02  Nutrition declaration EU",
        "query": "EU nutrition facts declaration energy fat carbohydrate salt label",
        "market": "EU", "category": "eu_regulations",
    },
    {
        "label": "EU-03  Organic certification EU agriculture biologique",
        "query": "EU organic certification Agriculture Biologique Ecocert requirements",
        "market": "EU", "category": "organic_compliance",
    },

    # --- Gulf requirements ---
    {
        "label": "GULF-01  Arabic labelling Gulf requirement",
        "query": "Arabic labelling Gulf countries GCC food product requirement",
        "market": "Gulf", "category": "gulf_market_requirements",
    },
    {
        "label": "GULF-02  Halal certification Gulf",
        "query": "Halal certification Gulf food product import requirement",
        "market": "Gulf", "category": "gulf_market_requirements",
    },

    # --- Incoterms ---
    {
        "label": "INCO-01  FOB seller obligations",
        "query": "FOB Free On Board seller obligations risk transfer port loading",
        "market": None, "category": "incoterms",
    },
    {
        "label": "INCO-02  CIF cost insurance freight",
        "query": "CIF Cost Insurance Freight buyer seller obligations destination port",
        "market": None, "category": "incoterms",
    },
    {
        "label": "INCO-03  DAP delivered at place",
        "query": "DAP Delivered At Place risk transfer named destination importer",
        "market": None, "category": "incoterms",
    },
    {
        "label": "INCO-04  Best Incoterm for SME exporter",
        "query": "best Incoterm SME small exporter risk minimization logistics",
        "market": None, "category": "incoterms",
    },

    # --- HS codes ---
    {
        "label": "HS-01  Olive oil HS classification",
        "query": "olive oil HS code classification chapter 1509 customs tariff",
        "market": None, "category": None,
    },
    {
        "label": "HS-02  Food product HS chapter 15 oils fats",
        "query": "HS chapter 15 animal vegetable oils fats classification",
        "market": None, "category": None,
    },

    # --- ESG ---
    {
        "label": "ESG-01  Anti-greenwashing organic claims",
        "query": "anti-greenwashing organic claims permitted EU environmental marketing",
        "market": "EU", "category": "esg",
    },
    {
        "label": "ESG-02  ESG sustainability statement export catalogue",
        "query": "ESG sustainability statement export catalogue permitted claims GRI",
        "market": None, "category": "esg",
    },

    # --- Logistics ---
    {
        "label": "LOG-01  GS1 barcode GTIN requirement retail",
        "query": "GS1 barcode GTIN EAN-13 retail EU export packaging requirement",
        "market": None, "category": "logistics",
    },

    # --- ISO standards ---
    {
        "label": "ISO-01  ISO 22000 food safety management",
        "query": "ISO 22000 food safety management system HACCP certification scope",
        "market": None, "category": "export_certifications",
    },

    # --- Cross-category real-world queries ---
    {
        "label": "REAL-01  Does olive oil need Arabic label for Gulf?",
        "query": "olive oil Arabic label Gulf countries import requirement",
        "market": "Gulf", "category": None,
    },
    {
        "label": "REAL-02  Organic olive oil EU compliance checklist",
        "query": "extra virgin olive oil EU organic certification labelling compliance",
        "market": "EU", "category": None,
    },
]


def run_retrieval_tests():
    print(f"\n{SEP}")
    print("PHASE 2 -- RETRIEVAL QUALITY TESTS (20 queries)")
    print(SEP)

    passed = 0
    failed = 0
    zero_results = []

    for i, test in enumerate(RETRIEVAL_TESTS, 1):
        result = retrieve_context(
            query=test["query"],
            n_results=3,
            filter_market=test.get("market"),
            filter_category=test.get("category"),
            min_confidence="medium",
        )

        chunks = result["chunks"]
        total  = result["total_found"]

        print(f"\n[{i:02d}] {test['label']}")
        print(f"     Query   : {test['query']}")
        if test.get("market"):    print(f"     Market  : {test['market']}")
        if test.get("category"):  print(f"     Category: {test['category']}")
        print(f"     Results : {total} chunk(s) returned")

        if total == 0:
            print("     ** ZERO RESULTS — knowledge gap detected **")
            zero_results.append(test["label"])
            failed += 1
        else:
            top = chunks[0]
            meta = top["metadata"]
            print(f"     Top hit : [{top['relevance_score']:.3f}] "
                  f"{meta.get('title','?')[:70]}")
            print(f"     Source  : {meta.get('authority','?')}")
            print(f"     Conf    : {meta.get('confidence','?')} | "
                  f"Category: {meta.get('category','?')}")
            # Show first 120 chars of content
            preview = top["content"][:120].replace("\n", " ").strip()
            print(f"     Preview : {preview}...")
            passed += 1

    # ── Summary ────────────────────────────────────────────────────────
    print(f"\n{SEP}")
    print("RETRIEVAL TEST SUMMARY")
    print(SEP2)
    print(f"  Queries tested : {len(RETRIEVAL_TESTS)}")
    print(f"  Returned hits  : {passed}")
    print(f"  Zero results   : {failed}")

    if zero_results:
        print(f"\n  KNOWLEDGE GAPS (queries returning 0 results):")
        for z in zero_results:
            print(f"    - {z}")
    else:
        print("\n  All queries returned at least one result.")

    print(SEP)


run_retrieval_tests()
