import os
import sys
from pathlib import Path

# Resolve project root
ROOT_DIR = Path("c:/Users/ASUS/Music/group project/exportconnect-ai-engine")
sys.path.append(str(ROOT_DIR))

from modules.catalogue.services.rag.vector_client import retrieve_context, format_retrieved_context

# --- REFINED AUDIT MATRIX ---

AUDIT_TASKS = [
    {
        "id": "P1-OLIVE-OIL",
        "sections": [
            {"name": "A (Commercial)", "q": "extra virgin olive oil EU organic 2018/848 labelling", "m": "EU"},
            {"name": "B (Benefits)",   "q": "organic olive oil COI TRACES import mandate", "m": "EU"},
            {"name": "F (Compliance)", "q": "extra virgin olive oil acidity peroxide codex stan 33", "m": "EU"}
        ]
    },
    {
        "id": "P2-COUSCOUS",
        "sections": [
            {"name": "A (Commercial)", "q": "couscous codex stan 202 durum wheat standards", "m": "EU"},
            {"name": "C (Export)",     "q": "EU Algeria association agreement EUR.1 origin preferential", "m": "EU"},
            {"name": "F (Compliance)", "q": "couscous moisture protein contaminants EU regulation", "m": "EU"}
        ]
    },
    {
        "id": "P3-ROSEMARY-OIL",
        "sections": [
            {"name": "A (Commercial)", "q": "essential oil rosemary ISO 1342 export grade", "m": "EU"},
            {"name": "D (ESG)",        "q": "EU green claims directive anti-greenwashing sustainability", "m": "EU"},
            {"name": "F (Compliance)", "q": "essential oil IATA dangerous goods CLP SDS UN-approved", "m": "EU"}
        ]
    }
]

# --- EXECUTION ---

full_report = ["# RAG EVALUATION: HARDENED RETRIEVAL AUDIT", "Final verification of the P0 Knowledge Base (2024.05.02)\n"]

for task in AUDIT_TASKS:
    pid = task['id']
    print(f"\nAudit: {pid}")
    full_report.append(f"### {pid}")
    
    for section in task['sections']:
        print(f"  Querying: {section['q']}")
        result = retrieve_context(
            query=section['q'],
            filter_market=section['m'],
            n_results=2
        )
        
        chunk_ids = [c['metadata'].get('chunk_id') for c in result['chunks']]
        context = format_retrieved_context(result['chunks'])
        
        full_report.append(f"#### {section['name']}")
        full_report.append(f"**Query:** `{section['q']}`")
        full_report.append(f"**Hits:** `{chunk_ids}`")
        
        if context:
            full_report.append("**Evidence (Snippet):**")
            # Replace newline for cleaner markdown table/report
            snippet = context[:400].replace("\n", " ")
            full_report.append(f"> {snippet}...")
        else:
            full_report.append("**[FAIL] Zero Results — Relevance < 0.3 or metadata mismatch.**")
        
        full_report.append("")

report_path = ROOT_DIR / "modules/catalogue/scratch/final_rag_audit_report.md"
with open(report_path, "w", encoding="utf-8") as f:
    f.write("\n".join(full_report))

print(f"\nFinal Audit Report generated at: {report_path}")
