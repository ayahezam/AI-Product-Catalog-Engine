from pathlib import Path
from modules.catalogue.services.rag.document_processor import build_txt_document

def generate_eu_labeling_chunks():
    """
    Generates governed chunks for EU Regulation 1169/2011 (FIC).
    Hardens the metadata and expands content to production standards.
    """
    
    # Base metadata matching the lean architecture
    base_metadata = {
        "category": "eu_regulations",
        "document_type": "regulation",
        "chunk_type": "mandatory_requirement",
        "market": ["eu"],
        "language": "en",
        "source_type": "official_summary",
        "source_url": "https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=celex:32011R1169",
        "authority": "European Union",
        "authority_level": "official_standard",
        "publication_date": "2011",
        "last_verified": "2026-05-01",
        "regulation_version": "Consolidated 2011",
        "status": "active",
        "confidence": "medium",
        "embedding_priority": "high",
        "use_in_sections": ["labeling", "packaging", "compliance"],
        "retrieval_keywords": ["food labeling", "fic", "allergens", "quid", "nutrition declaration"],
        "retrieval_summary": "Core requirements for food information to consumers in the EU, including mandatory labeling fields and formatting."
    }

    # EXPANDED CONTENT for Labeling Requirements
    labeling_content = (
        "EU Regulation 1169/2011 (Food Information to Consumers - FIC) establishes the legal framework "
        "for food labeling across all EU Member States. It is designed to ensure a high level of consumer "
        "protection and informed choice. For international exporters (including Algerian food producers), "
        "compliance is mandatory for all products placed on the EU market.\n\n"
        "Mandatory Labeling Fields:\n"
        "1. Name of the food: Must be the legal name, or a descriptive name if no legal name exists.\n"
        "2. List of ingredients: Listed in descending order of weight. Includes additives (must state category and name/E-number).\n"
        "3. Allergens: The 14 mandatory allergens (e.g., gluten, milk, nuts, sesame) must be emphasized in the ingredients list (bold, italics, or underlined).\n"
        "4. Quantitative Ingredient Declaration (QUID): Mandatory when an ingredient appears in the name (e.g., 'Couscous with Chickpeas') or is emphasized by images.\n"
        "5. Net quantity: Expressed in liters, centiliters, milliliters, kilograms, or grams.\n"
        "6. Date of durability: 'Best before' (quality) or 'Use by' (safety for highly perishable goods).\n"
        "7. Storage & Usage: Instructions for proper keeping (e.g., 'Store in a cool, dry place').\n"
        "8. FBO Information: Name and address of the Food Business Operator established in the EU (the importer or distributor).\n"
        "9. Country of Origin: Mandatory for specific categories like fresh meat, honey, fruit, and olive oil.\n"
        "10. Nutritional Declaration: Mandatory 'Big 7' table (Energy, Fat, Saturates, Carbs, Sugars, Protein, Salt) per 100g or 100ml.\n\n"
        "Formatting & Language:\n"
        "All mandatory information must be presented in a minimum font size of 1.2mm (based on x-height). If the largest surface area is <80cm², the minimum x-height is 0.9mm. "
        "Information must be in a language easily understood by consumers in the target Member State (usually the official national language)."
    )

    chunks_data = [
        {
            "chunk_id": "EU_REG_1169_2011_LABELING_01",
            "title": "EU Food Labeling (FIC) Mandatory Requirements",
            "content": labeling_content,
            "validation_rules": [
                {
                    "rule_id": "FIC-MANDATORY-FIELDS",
                    "severity": "critical",
                    "score_impact": -50,
                    "message": "Labels must include all 10 mandatory fields including EU-based FBO address and emphasized allergens."
                },
                {
                    "rule_id": "FIC-FONT-SIZE",
                    "severity": "warning",
                    "score_impact": -10,
                    "message": "Mandatory info must meet 1.2mm x-height requirement (0.9mm for small packs)."
                }
            ]
        }
    ]

    output_dir = Path("modules/catalogue/knowledge_base/documents/eu_regulations")
    output_dir.mkdir(parents=True, exist_ok=True)

    for chunk in chunks_data:
        meta = dict(base_metadata)
        meta["chunk_id"] = chunk["chunk_id"]
        meta["title"] = chunk["title"]
        meta["validation_rules"] = chunk["validation_rules"]
            
        file_content = build_txt_document(chunk["content"], meta)
        file_path = output_dir / f"{chunk['chunk_id']}.txt"
        file_path.write_text(file_content, encoding="utf-8")
        print(f"Generated {file_path}")

if __name__ == "__main__":
    generate_eu_labeling_chunks()
