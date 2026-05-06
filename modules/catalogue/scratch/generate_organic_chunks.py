import os
import yaml

ORG_DIR = "knowledge_base/documents/organic"
os.makedirs(ORG_DIR, exist_ok=True)

# Governed Chunks based on EU 2018/848
CHUNKS = [
    {
        "id": "EU848-LABEL-TERMS",
        "title": "Use of Organic Terms and 95% Threshold",
        "content": """Article 30(1) & (5) of Regulation (EU) 2018/848:
1. Terms listed in Annex IV (e.g., 'organic', 'bio', 'eco') and their derivatives may be used ONLY for products complying with this Regulation.
2. For PROCESSED FOOD, organic terms may be used in the sales description ONLY if:
   - At least 95 % of the agricultural ingredients of the product by weight are organic.
   - The food complies with specific production rules in Annex II.
3. If LESS THAN 95% of agricultural ingredients are organic:
   - The terms may ONLY appear in the list of ingredients.
   - The list must indicate the total percentage of organic ingredients in proportion to total agricultural ingredients.
   - These indications must appear in the same colour, size, and style as other ingredients.""",
        "summary": "Mandatory thresholds and wording rules for using 'organic', 'bio', or 'eco' on labels and in sales descriptions.",
        "keywords": ["organic_threshold", "bio_logo", "95_percent", "labelling", "eco", "processed_food"]
    },
    {
        "id": "EU848-MISLEADING-CLAIMS",
        "title": "Forbidden Organic Wording and Misleading Marketing",
        "content": """Article 30(2) of Regulation (EU) 2018/848:
1. NO terms (including trademarks or company names) or practices shall be used in labelling or advertising if they are liable to mislead the consumer by suggesting that a product or its ingredients comply with this Regulation when they do not.
2. Use of terms like 'bio' or 'eco' is prohibited for any product that does not comply with the organic production rules, regardless of language.
3. GMO PROHIBITION: Organic terms shall NOT be used for a product for which Union law requires labelling stating it contains or consists of GMOs (Art 30.4).""",
        "summary": "Legal prohibitions against misleading organic claims, including restrictions on brand names and trademarks that falsely imply organic status.",
        "keywords": ["misleading_claims", "greenwashing", "trademark_restrictions", "gmo_prohibition", "fake_organic"]
    },
    {
        "id": "EU848-COI-MANDATE",
        "title": "Certificate of Inspection (COI) and TRACES Requirements",
        "content": """Article 45(1) & (4) of Regulation (EU) 2018/848:
1. ALL organic products imported from third countries (e.g., Algeria) must be accompanied by a Certificate of Inspection (COI).
2. MANDATORY SYSTEM: The COI must be issued electronically via TRACES (Trade Control and Expert System).
3. ISSUANCE: The COI must be issued by a recognized control body or authority in the country of origin BEFORE the shipment leaves the third country.
4. TRACEABILITY: Operators in third countries must be able at any time to provide information allowing identification of suppliers and their control bodies.""",
        "summary": "Mandatory requirement for electronic Certificates of Inspection (e-COI) via the TRACES system for all organic imports into the EU.",
        "keywords": ["coi", "traces", "e_coi", "import_document", "traceability", "customs_organic"]
    },
    {
        "id": "EU848-COI-REJECTION",
        "title": "Border Controls and Import Rejection Risks",
        "content": """Article 45(5) of Regulation (EU) 2018/848:
1. BORDER CHECKS: Compliance of imported organic products is ascertained at Border Control Posts (BCPs).
2. VERIFICATION: Customs authorities verify the COI against the physical shipment.
3. REJECTION RISK: If a COI is absent, incomplete, or issued after the shipment has departed, the 'organic' status of the product is revoked. 
4. CONSEQUENCE: The product may be refused entry, downgraded to conventional, or destroyed. Importers are responsible for ensuring the COI is available in TRACES before arrival.""",
        "summary": "Operational risks at EU customs including the mandatory verification of COIs at Border Control Posts and the consequences of documentation failure.",
        "keywords": ["border_control", "customs_rejection", "bcp", "organic_integrity", "importer_responsibility"]
    },
    {
        "id": "EU848-TRANSITION-RISK",
        "title": "Transition Risk: Equivalence vs. Compliance Regimes",
        "content": """Article 48 of Regulation (EU) 2018/848:
1. OLD REGIME: Under Regulation 834/2007, many countries were recognized as 'equivalent.'
2. NEW REGIME: Regulation 2018/848 shifts to a 'Compliance' model where third-country operators must comply strictly with EU rules.
3. EXPIRY DATE: Recognition of third countries for equivalence purposes (e.g., existing lists of recognized countries) shall EXPIRE on 31 December 2026.
4. RISK: Exporters using bodies only recognized under the old equivalence rules must ensure their certifiers are re-accredited under the new compliance regime before the 2026 deadline.""",
        "summary": "Critical transition timeline for non-EU organic exporters; the shift from 'equivalence' to 'compliance' and the 2026 expiry of old recognitions.",
        "keywords": ["equivalence_transition", "compliance_regime", "2026_deadline", "third_country_recognition"]
    }
]

for c in CHUNKS:
    metadata = {
        "chunk_id": c["id"],
        "title": c["title"],
        "category": "organic_compliance",
        "document_type": "organic_regulation",
        "chunk_type": "compliance_requirement",
        "market": "eu",
        "jurisdiction": "european_union",
        "language": "en",
        "source_type": "official_regulation",
        "source_url": "https://eur-lex.europa.eu/eli/reg/2018/848/oj",
        "authority": "European Parliament and Council",
        "authority_level": "official_regulator",
        "publication_date": "2018-05-30",
        "last_verified": "2024-05-01",
        "status": "active",
        "confidence": "high",
        "source_trust_level": "official_regulator",
        "content_authoritativeness": "primary_law",
        "embedding_priority": "critical",
        "retrieval_summary": c["summary"],
        "retrieval_intents": [
            "organic_export", "eu_organic_compliance", "coi_requirement", 
            "organic_labeling", "certification_validation", "green_claims_validation"
        ],
        "retrieval_keywords": c["keywords"] + ["eu", "compliance", "2018_848", "organic"],
        "use_in_sections": ["compliance", "labelling", "certifications", "esg"]
    }
    
    file_path = os.path.join(ORG_DIR, f"{c['id']}.txt")
    with open(file_path, "w", encoding="utf-8") as f:
        f.write("---\n")
        yaml.dump(metadata, f, sort_keys=False)
        f.write("---\n\n")
        f.write(c["content"])
    print(f"Generated {file_path}")
