import asyncio
import json
from pathlib import Path
from modules.catalogue.services.rag.document_processor import process_document

metadata = {
    "chunk_id": "INCOTERMS2020_EXW_BASE",
    "title": "Incoterms 2020 Overview",
    "category": "incoterms",
    "document_type": "trade_rules",
    "chunk_type": "conceptual_overview",
    "market": ["Global", "EU", "Gulf"],
    "jurisdiction": "international_trade",
    "language": "en",
    "source_type": "verified_source",
    "source_url": "https://iccwbo.org/business-solutions/incoterms-rules/incoterms-2020/",
    "authority": "ICC International Chamber of Commerce",
    "authority_level": "official_standard",
    "last_verified": "2026-04-29",
    "publication_date": "2020",
    "regulation_version": "Incoterms 2020",
    "status": "active",
    "confidence": "medium",
    "embedding_priority": "critical",
    "use_in_sections": [
        "buyer_benefits",
        "export_arguments",
        "logistics",
        "compliance_notes"
    ],
    "retrieval_keywords": [
        "EXW", "FOB", "CIF", "DAP", "DDP", "FCA", "CPT", "CIP", "CFR", "FAS",
        "logistics", "risk transfer", "insurance", "freight"
    ],
    "retrieval_summary": "Overview of Incoterms 2020 responsibilities, transport risk transfer points, insurance obligations, and recommended usage in international export logistics.",
    "applicability": {
        "transport_modes": ["sea", "air", "multimodal"],
        "exporter_profiles": ["SME", "enterprise"],
        "trade_direction": ["export", "import"]
    },
    "transport_scope": {
        "maritime_only": ["FOB", "CFR", "CIF", "FAS"],
        "multimodal": ["FCA", "CPT", "CIP", "DAP", "DDP", "EXW"]
    },
    "topic_family": [
        "logistics",
        "freight",
        "transport_responsibility",
        "insurance"
    ],
    "structured_entities": {
        "incoterms": ["EXW", "FOB", "CIF", "FCA", "DAP", "DDP", "CPT", "CIP", "CFR", "FAS"],
        "logistics_concepts": ["insurance", "risk_transfer", "customs_clearance"]
    },
    "scoring_hints": [
        "Flag EXW usage for inexperienced exporters",
        "Verify insurance coverage for CIF/CIP shipments",
        "Prefer FCA over FOB for containerized freight"
    ],
    "validation_rules": [
        {
            "rule_id": "INCOTERM-EXW-SME-RISK",
            "rule_type": "risk_warning",
            "condition": {
                "incoterm": "EXW",
                "exporter_profile": "SME"
            },
            "severity": "warning",
            "score_impact": -10,
            "message": "EXW may expose SMEs to export clearance, customs, and logistics coordination risks."
        },
        {
            "rule_id": "CIF-INSURANCE-CHECK",
            "rule_type": "recommendation",
            "condition": {
                "incoterm": "CIF",
                "insurance_coverage": "missing"
            },
            "severity": "warning",
            "score_impact": -5,
            "message": "CIF shipment should specify insurance coverage."
        }
    ]
}

async def main():
    output_dir = "modules/catalogue/knowledge_base/documents/incoterms"
    files = await process_document(
        source_path_or_url="scratch_incoterms.txt",
        metadata=metadata,
        output_dir=output_dir,
        chunk_if_long=True,
        max_chunk_words=400
    )
    
    print("=== CHUNK REPORT ===")
    for f in files:
        path = Path(f)
        content = path.read_text(encoding="utf-8")
        # Split frontmatter and content
        parts = content.split("---")
        frontmatter = parts[1].strip()
        body = parts[2].strip()
        words = len(body.split())
        
        warning = ""
        if words < 80: warning = "WARNING: UNDERSIZED (<80 words)"
        elif words > 500: warning = "WARNING: OVERSIZED (>500 words)"
            
        print(f"Filename: {path.name}")
        print(f"Size: {words} words {warning}")
        print("FRONTMATTER:")
        print(frontmatter)
        print("CONTENT:")
        print(body)
        print("="*40)

if __name__ == "__main__":
    asyncio.run(main())
