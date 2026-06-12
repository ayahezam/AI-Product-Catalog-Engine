"""
Step 2b — Ingest the 14 Codex STAN 1-1985 chunks into ChromaDB.

Run from the catalogue module root:
  python scratch/ingest_codex.py
"""

import sys
import os
import io
from pathlib import Path

# Force UTF-8 output on Windows
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

MODULE_ROOT = Path(__file__).parent.parent.resolve()
ENGINE_ROOT = MODULE_ROOT.parent.parent.resolve()

sys.path.insert(0, str(ENGINE_ROOT))
sys.path.insert(0, str(MODULE_ROOT))
os.chdir(MODULE_ROOT)

from modules.catalogue.services.rag.vector_client import ingest_documents, retrieve_context, format_retrieved_context

DOCS_DIR = MODULE_ROOT / "knowledge_base" / "documents"

SEP  = "=" * 55
SEP2 = "-" * 55

def main():
    print(f"\n{SEP}")
    print("STEP 2b -- Ingesting all knowledge_base/documents into ChromaDB")
    print(SEP)
    print(f"Documents root: {DOCS_DIR}\n")

    report = ingest_documents(DOCS_DIR)

    # ── Smoke-test retrieval ────────────────────────────────────────────
    print(f"\n{SEP}")
    print("SMOKE TEST -- Retrieval verification")
    print(SEP)

    test_queries = [
        ("food labelling mandatory requirements",   None,     "codex"),
        ("allergen declaration on packaging",       "global", None),
        ("net quantity declared on food label",     None,     None),
    ]

    for query, market, category in test_queries:
        print(f"\n{SEP2}")
        print(f"Query  : {query}")
        print(f"Market : {market or 'any'}   Category: {category or 'any'}")
        print(SEP2)

        result = retrieve_context(
            query=query,
            n_results=3,
            filter_market=market,
            filter_category=category,
            min_confidence="low",
        )

        if result["total_found"] == 0:
            print("  [No results returned]")
        else:
            for i, chunk in enumerate(result["chunks"], 1):
                meta = chunk["metadata"]
                print(f"  [{i}] score={chunk['relevance_score']} | "
                      f"source={meta.get('source', '?')} | "
                      f"title={meta.get('title', '?')[:60]}")
                print(f"       {chunk['content'][:120].replace(chr(10), ' ')}...")

    print(f"\n{SEP}")
    print("DONE -- ChromaDB ingestion and smoke-test complete.")
    print(f"  Total ingested this run : {report['successfully_ingested']}")
    print(f"  Total failed            : {report['failed']}")
    print(f"  Categories              : {list(report['by_category'].keys())}")
    print(f"  Markets                 : {list(report['by_market'].keys())}")
    print(SEP + "\n")


if __name__ == "__main__":
    main()
