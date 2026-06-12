"""
Test: Download and process Codex Alimentarius CODEX STAN 1-1985
(General Standard for Food Labelling)

Run from the catalogue module root:
  python scratch/test_codex_processor.py
"""

import asyncio
import sys
import os
import io
from pathlib import Path

# Force UTF-8 output on Windows terminals (avoids cp1252 UnicodeEncodeError)
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

# -- Path fix ----------------------------------------------------------------
MODULE_ROOT = Path(__file__).parent.parent.resolve()          # .../catalogue
ENGINE_ROOT = MODULE_ROOT.parent.parent.resolve()             # .../exportconnect-ai-engine

# document_processor.py uses absolute "modules.catalogue.*" imports
sys.path.insert(0, str(ENGINE_ROOT))
# services.rag.* imports also need catalogue root on path
sys.path.insert(0, str(MODULE_ROOT))

os.chdir(MODULE_ROOT)          # so config.py finds .env in cwd

# --- Now we can import our processor ----------------------------------------
from modules.catalogue.services.rag.document_processor import process_document

# --- Codex PDF URLs ---------------------------------------------------------
# Direct download link for CODEX STAN 1-1985
CODEX_PDF_DIRECT = (
    "https://www.fao.org/input/download/standards/32/CXS_001e.pdf"
)

# Proxy URL fallback
CODEX_PDF_URL = (
    "https://www.fao.org/fao-who-codexalimentarius/sh-proxy/en/"
    "?lnk=1&url=https%253A%252F%252Fworkspace.fao.org%252Fsites%252Fcodex%252F"
    "Standards%252FCXS%2B1-1985%252FCXS_001e.pdf"
)

# --- Output directory -------------------------------------------------------
OUTPUT_DIR = str(MODULE_ROOT / "knowledge_base" / "documents" / "codex")

# --- Metadata for CODEX STAN 1-1985 ----------------------------------------
METADATA = {
    "chunk_id":           "codex_stan_1_1985",
    "title":              "Codex Alimentarius General Standard for Food Labelling (CODEX STAN 1-1985)",
    "category":           "codex",
    "document_type":      "standard",
    "chunk_type":         "mandatory_requirement",
    "market":             "global",
    "language":           "en",
    "source_type":        "official_extract",
    "source_url":         "https://www.fao.org/fao-who-codexalimentarius/codex-texts/list-standards/en/",
    "authority":          "FAO/WHO Codex Alimentarius Commission",
    "authority_level":    "official_standard",
    "publication_date":   "1985-01",
    "last_verified":      "2023-11",
    "regulation_version": "Rev. 2019",
    "status":             "active",
    "confidence":         "high",
    "embedding_priority": "critical",
    "use_in_sections":    ["commercial_description", "compliance", "buyer_benefits"],
    "scoring_hints": (
        "Flag if EU or Gulf-targeted food product has no labelling standard cited; "
        "positive signal if CODEX STAN 1-1985 or equivalent national standard is referenced"
    ),
}

SEP = "=" * 55
SEP2 = "-" * 55


async def main():
    print("\n" + SEP)
    print("SECTION 2 DEMO -- Codex STAN 1-1985 Processing")
    print(SEP)
    print(f"Output dir : {OUTPUT_DIR}")
    print(f"Attempting PDF URL : {CODEX_PDF_DIRECT}")
    print(SEP2 + "\n")

    output_files = []

    # Try the direct PDF first; fall back to the proxy URL
    for url in [CODEX_PDF_DIRECT, CODEX_PDF_URL]:
        try:
            output_files = await process_document(
                source_path_or_url=url,
                metadata=METADATA,
                output_dir=OUTPUT_DIR,
                chunk_if_long=True,
                max_chunk_words=400,
            )
            if output_files:
                break
        except Exception as e:
            print(f"[WARN] URL failed ({url[:60]}...): {e}")
            print("   Trying next URL...\n")

    if not output_files:
        print("[ERROR] All URLs failed. Cannot demonstrate processing.")
        return

    # -- Show complete content of first two chunks ---------------------------
    print("\n" + SEP)
    print(f"COMPLETE CONTENT -- {len(output_files)} chunk(s) created")
    print(SEP)

    for i, fp in enumerate(output_files[:2], 1):
        print(f"\n{SEP2}")
        print(f"CHUNK FILE {i}: {Path(fp).name}")
        print(SEP2)
        print(Path(fp).read_text(encoding="utf-8"))

    if len(output_files) > 2:
        print(f"\n[{len(output_files) - 2} additional chunk file(s) saved to {OUTPUT_DIR}]")

    print("\n" + SEP)
    print("DONE -- Review the output above, then confirm ingestion.")
    print(SEP + "\n")


if __name__ == "__main__":
    asyncio.run(main())
