import json
import yaml
import os
from pathlib import Path

# Metadata Enums and Mapping
CAT04_DIR = "knowledge_base/documents/gulf"
CAT05_DIR = "knowledge_base/documents/certifications"

def normalize(text):
    if not text: return "unknown"
    return str(text).lower().replace(" ", "_").replace("-", "_").replace("/", "_").replace(".", "_").strip("_")

def transform_cat04(data):
    os.makedirs(CAT04_DIR, exist_ok=True)
    chunks = data.get("chunks", [])
    for c in chunks:
        cid = c["chunk_id"]
        
        # Jurisdictions mapping
        jurisdiction = "gulf_region"
        if "Saudi" in c.get("title", "") or "SFDA" in str(c): jurisdiction = "saudi_arabia"
        if "UAE" in c.get("title", "") or "ESMA" in str(c): jurisdiction = "united_arab_emirates"
        
        # Doc/Chunk type mapping
        doc_type = "market_requirement"
        if "Import" in c.get("title", ""): doc_type = "import_requirement"
        if "Shelf Life" in c.get("title", ""): doc_type = "logistics_requirement"
        
        chunk_type = "regulatory_requirement"
        if "Shelf Life" in c.get("title", ""): chunk_type = "operational_guidance"

        metadata = {
            "chunk_id": cid,
            "title": c["title"],
            "category": "gulf_market_requirements",
            "document_type": doc_type,
            "chunk_type": chunk_type,
            "market": "gulf",
            "jurisdiction": jurisdiction,
            "language": "en",
            "source_type": "official_extract",
            "source_url": c.get("source_url", "https://gso.org.sa"),
            "authority": c.get("authority", c.get("standard", "GSO")),
            "authority_level": "official_regulator",
            "publication_date": "2023-01-01",
            "last_verified": "2024-05-01",
            "status": "active",
            "confidence": "high",
            "source_trust_level": "official_regulator",
            "embedding_priority": "critical" if "Mandatory" in c.get("title", "") else "high",
            "retrieval_summary": c["summary"],
            "retrieval_keywords": [normalize(k) for k in c.get("title", "").split()] + ["gulf", "compliance", jurisdiction],
            "use_in_sections": ["compliance", "logistics", "commercial_description"]
        }

        # Content Formatting
        content = f"Standard/Authority: {c.get('standard', c.get('authority', 'N/A'))}\n\n"
        content += f"{c['summary']}\n\n"
        for k, v in c.items():
            if k not in ["chunk_id", "title", "summary", "standard", "authority", "source_url"]:
                content += f"{k.upper().replace('_', ' ')}:\n"
                if isinstance(v, list):
                    content += "\n".join([f"- {item}" for item in v])
                elif isinstance(v, dict):
                    content += "\n".join([f"- {i}: {val}" for i, val in v.items()])
                else:
                    content += str(v)
                content += "\n\n"

        file_path = os.path.join(CAT04_DIR, f"{cid}.txt")
        with open(file_path, "w", encoding="utf-8") as f:
            f.write("---\n")
            yaml.dump(metadata, f, sort_keys=False)
            f.write("---\n\n")
            f.write(content)
        print(f"Generated {file_path}")

def transform_cat05(data):
    os.makedirs(CAT05_DIR, exist_ok=True)
    chunks = data.get("chunks", [])
    for c in chunks:
        cid = c["chunk_id"]
        
        doc_type = "certification_standard"
        if "Laboratory" in c.get("title", ""): doc_type = "laboratory_standard"
        if "Retailer" in c.get("title", ""): doc_type = "retailer_requirement"
        if "Food Safety" in c.get("title", "") or "FSSC" in cid: doc_type = "food_safety_standard"
        
        metadata = {
            "chunk_id": cid,
            "title": c["title"],
            "category": "export_certifications",
            "document_type": doc_type,
            "chunk_type": "certification_framework",
            "market": "global",
            "jurisdiction": "international",
            "language": "en",
            "source_type": "standard_specification",
            "source_url": "https://iso.org",
            "authority": c.get("standard", "International Standards Organization"),
            "authority_level": "international_standard",
            "publication_date": "2020-01-01",
            "last_verified": "2024-05-01",
            "status": "active",
            "confidence": "high",
            "source_trust_level": "international_standard",
            "embedding_priority": "high",
            "retrieval_summary": c.get("what_it_certifies", c.get("title")),
            "retrieval_keywords": [normalize(k) for k in c.get("title", "").split()] + ["certification", "standard", "export"],
            "use_in_sections": ["certifications", "compliance", "buyer_benefits"]
        }

        # Content Formatting
        content = f"Standard: {c.get('standard', 'N/A')}\n\n"
        for k, v in c.items():
            if k not in ["chunk_id", "title", "standard"]:
                content += f"{k.upper().replace('_', ' ')}:\n"
                if isinstance(v, list):
                    content += "\n".join([f"- {item}" for item in v])
                elif isinstance(v, dict):
                    content += "\n".join([f"- {i}: {val}" for i, val in v.items()])
                else:
                    content += str(v)
                content += "\n\n"

        file_path = os.path.join(CAT05_DIR, f"{cid}.txt")
        with open(file_path, "w", encoding="utf-8") as f:
            f.write("---\n")
            yaml.dump(metadata, f, sort_keys=False)
            f.write("---\n\n")
            f.write(content)
        print(f"Generated {file_path}")

# Data definitions
cat04_data = {
  "category_id": "CAT-04",
  "chunks": [
    {
      "chunk_id": "CAT04-ARABIC-LABEL",
      "standard": "GSO 9/2007 (Gulf Standards Organization)",
      "title": "Arabic Language Labeling — Mandatory for Gulf Markets",
      "summary": "All food products sold in GCC countries (Saudi Arabia, UAE, Kuwait, Qatar, Bahrain, Oman) must have labels in Arabic. This is a hard legal requirement — products without Arabic labels are rejected at port.",
      "mandatory_arabic_elements": ["Product name in Arabic", "List of ingredients in Arabic", "Net quantity", "Production/Expiry dates", "Country of origin", "Importer address", "Storage instructions", "Halal statement"],
      "common_mistakes": ["Label only in FR/EN", "Arabic sticker pasted over", "Missing importer info", "Wrong date format DD/MM/YYYY"],
      "scoring_hints": "Verify Arabic labeling capability for Gulf market."
    },
    {
      "chunk_id": "CAT04-HALAL",
      "standard": "GSO 1694 / OIC/SMIIC Standards",
      "title": "Halal Certification Requirements",
      "summary": "Halal certification is mandatory or strongly expected for food products sold in Gulf markets.",
      "country_requirements": {"Saudi Arabia": "SFDA-recognized bodies only.", "UAE": "ESMA-recognized bodies (UAE.S 2055-1)."},
      "what_halal_covers": ["No pork", "No alcohol", "Islamic slaughter rites", "No cross-contamination"],
      "forbidden_ingredients": ["Carmine (E120)", "Alcohol-based vanilla", "Pork gelatin"],
      "scoring_hints": "Flag if Halal absent for Gulf food products."
    },
    {
      "chunk_id": "CAT04-SFDA",
      "authority": "Saudi Food and Drug Authority (SFDA)",
      "source_url": "sfda.gov.sa/en",
      "title": "Saudi Arabia — Food Import Requirements",
      "summary": "The SFDA controls all food and drug imports into Saudi Arabia.",
      "key_requirements": ["Meet SASO standards", "High-risk product registration", "Remaining shelf life: 1/3 to 1/2", "CoC Certificate", "Health Certificate"],
      "labeling_extras": ["GS1 Saudi barcode", "Price in SAR", "Facility address"],
      "scoring_hints": "Reference SFDA compliance for Saudi market."
    },
    {
      "chunk_id": "CAT04-UAE-ESMA",
      "authority": "Emirates Authority for Standardization and Metrology (ESMA)",
      "source_url": "esma.gov.ae",
      "title": "UAE — Conformity Requirements",
      "summary": "UAE requires conformity assessment (UAE.S standards) and registration with Dubai Municipality/ADAFSA.",
      "key_requirements": ["UAE.S 09 labeling", "Conformity Certificate", "DM/ADAFSA Registration", "Cold chain logs"],
      "scoring_hints": "Mention UAE.S compliance and local agent/importer."
    },
    {
      "chunk_id": "CAT04-SHELF-LIFE",
      "title": "Shelf Life Requirements — Gulf Markets",
      "summary": "Gulf markets have strict remaining shelf life requirements at time of import (typically 1/3 to 1/2).",
      "minimum_remaining_shelf_life": {"Saudi Arabia": "50% for most food", "UAE": "1/3 total", "Qatar": "1/3 total"},
      "scoring_hints": "Flag if shelf life < 6 months for Gulf exports."
    }
  ]
}

cat05_data = {
  "category_id": "CAT-05",
  "chunks": [
    {"chunk_id": "CAT05-ISO9001", "standard": "ISO 9001:2015", "title": "Quality Management System", "what_it_certifies": "The organization has a documented quality management system. Certifies process, not product quality."},
    {"chunk_id": "CAT05-ISO22000", "standard": "ISO 22000:2018", "title": "Food Safety Management System", "what_it_certifies": "Control of food safety hazards through HACCP + management systems."},
    {"chunk_id": "CAT05-ECOCERT-ORGANIC", "standard": "Ecocert / COSMOS Organic", "title": "Organic Certification", "what_it_certifies": "Products meet organic standards (COSMOS for cosmetics, 2018/848 for food)."},
    {"chunk_id": "CAT05-FAIRTRADE", "standard": "Fairtrade International", "title": "Fairtrade Certification", "what_it_certifies": "Minimum prices + premiums for producers; ethical labor and environmental standards."},
    {"chunk_id": "CAT05-ISO14001", "standard": "ISO 14001:2015", "title": "Environmental Management System", "what_it_certifies": "Systematic management of environmental impact (waste, energy, emissions)."},
    {"chunk_id": "CAT05-BRC-IFS", "standard": "BRCGS / IFS Food", "title": "Retailer-Specific Food Safety Standards", "what_it_certifies": "Comprehensive safety/legality required by UK/EU supermarkets."},
    {"chunk_id": "CAT05-ISO17025", "standard": "ISO/IEC 17025:2017", "title": "Laboratory Competence", "what_it_certifies": "Technical competence of labs to produce valid test results."},
    {"chunk_id": "CAT05-FSSC22000", "standard": "FSSC 22000 v6", "title": "Food Safety System Certification", "what_it_certifies": "Highest recognition (GFSI-benchmarked) food safety system."},
    {"chunk_id": "CAT05-HALAL", "standard": "Halal Certification", "title": "Halal Certification — International", "what_it_certifies": "Compliance with Islamic dietary law (no pork/alcohol, halal slaughter)."}
  ]
}

# Run transformations
transform_cat04(cat04_data)
transform_cat05(cat05_data)
