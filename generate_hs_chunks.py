import json
import re
from pathlib import Path
from modules.catalogue.services.rag.document_processor import build_txt_document

def generate_hs_chunks():
    # Base metadata matching the lean architecture
    base_metadata = {
        "category": "customs",
        "document_type": "customs_classification_framework",
        "chunk_type": "conceptual_overview",
        "market": ["global"],
        "language": "en",
        "source_type": "official_summary",
        "source_url": "https://www.wcoomd.org",
        "authority": "World Customs Organization",
        "authority_level": "official_standard",
        "publication_date": "2022",
        "last_verified": "2026-04-30",
        "regulation_version": "HS Nomenclature 2022",
        "status": "active",
        "confidence": "medium",
        "embedding_priority": "critical",
        "use_in_sections": ["technical_specs", "logistics", "compliance"],
        "retrieval_keywords": ["hs code", "customs", "tariff", "classification"],
        "retrieval_summary": "Overview of HS code structure and customs classification principles used in international trade."
    }

    # EXPANDED CONTENT for Overview (Issue 2)
    overview_content = (
        "The Harmonized System (HS) is the international standard for classifying traded goods. "
        "It uses 6-digit codes recognized by 212 countries. The first 2 digits = Chapter, "
        "digits 3-4 = Heading, digits 5-6 = Subheading. Countries may add more digits "
        "(EU uses 8 digits in TARIC, Algeria uses 8-10 digits).\n\n"
        "HS codes are maintained by the World Customs Organization and updated every 5 years. "
        "The current edition is HS 2022. Products exported from Algeria must be classified to at "
        "least 6 digits for customs clearance. EU import requires the 8-digit CN (Combined Nomenclature) code. "
        "Incorrect HS classification leads to wrong duty rates, border delays, and potential customs seizure. "
        "For Algerian food exporters, key chapters include: Chapter 7-8 (fresh produce), Chapter 9 (coffee, spices), "
        "Chapter 15 (oils and fats), Chapter 19 (cereal preparations including couscous), Chapter 20 (processed vegetables and fruits)."
    )

    chunks_data = [
        {
            "chunk_id": "HS_2022_OVERVIEW_01",
            "title": "HS Code System Overview",
            "content": overview_content,
            "validation_rules": [
                {
                    "rule_id": "HS-CODE-MINIMUM-LENGTH",
                    "severity": "critical",
                    "score_impact": -20,
                    "message": "Catalogue must include HS code at minimum to 6 digits. Flag if HS code is missing, vague, or only 4 digits."
                }
            ],
            "status": "active"
        }
    ]

    active_dir = Path("modules/catalogue/knowledge_base/documents/hs_codes")
    active_dir.mkdir(parents=True, exist_ok=True)

    for chunk in chunks_data:
        meta = dict(base_metadata)
        meta["chunk_id"] = chunk["chunk_id"]
        meta["title"] = chunk["title"]
        meta["validation_rules"] = chunk["validation_rules"]
        meta["status"] = chunk.get("status", "active")
            
        file_content = build_txt_document(chunk["content"], meta)
        file_path = active_dir / f"{chunk['chunk_id']}.txt"
        file_path.write_text(file_content, encoding="utf-8")
        print(f"Generated {file_path}")

if __name__ == "__main__":
    generate_hs_chunks()
