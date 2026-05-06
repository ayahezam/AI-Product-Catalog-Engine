import os
import yaml

# Directories for governed documents
BASE_PATH = "knowledge_base/documents"
DIRS = {
    "CAT-06": os.path.join(BASE_PATH, "esg"),
    "CAT-07": os.path.join(BASE_PATH, "standards"),
    "CAT-08": os.path.join(BASE_PATH, "algeria_procedures"),
    "CAT-09": os.path.join(BASE_PATH, "logistics")
}

for d in DIRS.values():
    os.makedirs(d, exist_ok=True)

# Data structure for the chunks provided by the user
NEW_DATA = [
    {
        "category_id": "CAT-06",
        "category_name": "esg",
        "chunks": [
            {
                "chunk_id": "CAT06-EU-GREEN-CLAIMS",
                "title": "EU Anti-Greenwashing Rules (Directive 2023)",
                "market": "EU",
                "content": "EU Green Claims Directive (2023) — Proposal COM/2023/166. Prohibits vague and unsubstantiated environmental claims. \nFORBIDDEN: 'Eco-friendly', 'Green', 'Natural' (without disclosure), 'Climate neutral' (without verified offset), 'Sustainable' (standalone).\nPERMITTED PATTERNS: Quantified claims like 'Reduced CO2 by X% since [year] based on [methodology]'.\nREQUIREMENTS: Scientific evidence, LCA, third-party verification.",
                "keywords": ["greenwashing", "esg_claims", "directive_2023", "eco_friendly", "carbon_neutral"],
                "hints": "Flag vague terms like 'eco-friendly' or 'sustainable' without evidence. Illegal in EU from 2026."
            },
            {
                "chunk_id": "CAT06-FTC-USA",
                "title": "USA — FTC Green Marketing Guidelines",
                "market": "USA",
                "content": "FTC Green Guides 16 CFR Part 260. \nFORBIDDEN: 'Environmentally friendly' (unqualified), 'Recyclable' (if not widely available), 'Degradable' (plastic > 1yr), 'Non-toxic' (without evidence).\nPERMITTED: 'Made with 30% post-consumer recycled plastic', 'Recyclable where facilities exist'.",
                "keywords": ["ftc", "usa_compliance", "green_guides", "recyclable", "compostable"],
                "hints": "Flag 'degradable plastic' and unqualified recyclability for US market."
            },
            {
                "chunk_id": "CAT06-UK-CMA",
                "title": "UK — CMA Green Claims Code",
                "market": "UK",
                "content": "UK CMA Green Claims Code (2021). 6 Principles: Truthful, Clear, No omissions, Fair comparisons, Life cycle consideration, Substantiated.",
                "keywords": ["uk_cma", "green_claims_code", "uk_export", "substantiation"],
                "hints": "Same flagging as EU. 'Sustainable' and 'green' need specific evidence."
            },
            {
                "chunk_id": "CAT06-SDG-LANGUAGE",
                "title": "Permitted SDG and ESG Vocabulary",
                "market": "Global",
                "content": "Align with UN SDGs, GRI Standards, SASB, ISO 14064, SBTi. \nTEMPLATES: 'We support SDG 12 by reducing packaging waste by X%', 'Carbon footprint measured per ISO 14064 by [auditor]'.",
                "keywords": ["sdg", "gri", "esg_framework", "sustainability_reporting", "un_goals"],
                "hints": "Positive: specific, quantified claims. Negative: 'we care for the planet'."
            },
            {
                "chunk_id": "CAT06-SCORING-RUBRIC",
                "title": "ESG Section Scoring Rubric",
                "market": "Global",
                "content": "SCORING MATRIX:\n- No ESG: -10 pts (CRITICAL)\n- Vague terms only: -5 pts (WARNING)\n- Quantified claim: +3 pts\n- Certified claim (ISO 14001, Ecocert): +5 pts\n- Full alignment (Quantified + Certs + SDG): +10 pts (EXCELLENT)\nAUTO-FLAG: eco-friendly, green product, carbon neutral, biodegradable.",
                "keywords": ["scoring_rubric", "esg_evaluation", "auto_flag", "greenwashing_risk"],
                "hints": "Downgrade ERROR to WARNING if claim is accompanied by certification number."
            }
        ]
    },
    {
        "category_id": "CAT-07",
        "category_name": "export_certifications",
        "chunks": [
            {
                "chunk_id": "CAT07-INTRO",
                "title": "Codex Alimentarius Overview",
                "market": "Global",
                "content": "Codex Alimentarius (FAO/WHO). International food standards used as WTO benchmarks. baseline for Algeria and EU food regulations.",
                "keywords": ["codex", "fao", "who", "food_safety", "international_standards"],
                "hints": "Reference to Codex is a strong quality signal."
            },
            {
                "chunk_id": "CAT07-HACCP",
                "title": "HACCP Principles (Codex)",
                "market": "Global",
                "content": "CAC/RCP 1-1969. Hazard Analysis, CCPs, Critical Limits, Monitoring, Corrective Actions, Verification, Documentation. Prerequisite programs: GMP, Pest control, Water quality.",
                "keywords": ["haccp", "food_safety", "gmp", "hazard_analysis"],
                "hints": "Mandatory for EU/Gulf. Cross-ref with ISO 22000."
            },
            {
                "chunk_id": "CAT07-OLIVE-OIL",
                "title": "Standard for Olive Oil (Codex STAN 33)",
                "market": "Global",
                "content": "Extra Virgin: Acidity Max 0.8%, Peroxide Max 20. Virgin: Acidity Max 2.0%. \nEU Stricter: EC 2568/91 requires IOC-certified sensory panel.",
                "keywords": ["olive_oil", "extra_virgin", "acidity", "peroxide", "stan_33"],
                "hints": "Flag if grade or acidity not stated."
            },
            {
                "chunk_id": "CAT07-COUSCOUS",
                "title": "Standard for Couscous (Codex STAN 202)",
                "market": "Global",
                "content": "Moisture: Max 13.5% (instant). Protein: Min 8.0%. Contaminants: DON Max 750 µg/kg, Cadmium Max 0.1 mg/kg.",
                "keywords": ["couscous", "semolina", "don", "mycotoxins", "stan_202"],
                "hints": "Catalogue must state wheat type and moisture."
            },
            {
                "chunk_id": "CAT07-DATES",
                "title": "Standard for Dates (Codex STAN 143)",
                "market": "Global",
                "content": "Grades: Extra, I, II. Moisture: Soft Max 26%, Semi-dry Max 18%. Contaminants: Aflatoxin B1 Max 2 µg/kg. \nAlgerian varieties: Deglet Nour (semi-dry), Ghars (soft).",
                "keywords": ["dates", "deglet_nour", "aflatoxin", "moisture_content", "stan_143"],
                "hints": "Aflatoxin certificate critical for EU."
            },
            {
                "chunk_id": "CAT07-EDIBLE-OILS",
                "title": "Standard for Edible Fats and Oils (Codex STAN 19)",
                "market": "Global",
                "content": "Acid Value: Refined Max 0.6, Virgin Max 4.0. Peroxide: Virgin Max 15, Refined Max 10.",
                "keywords": ["edible_oils", "acid_value", "peroxide_value", "stan_19"],
                "hints": "State if refined or virgin; limits differ significantly."
            }
        ]
    },
    {
        "category_id": "CAT-08",
        "category_name": "customs",
        "chunks": [
            {
                "chunk_id": "CAT08-EU-ASSOC-AGREEMENT",
                "title": "EU-Algeria Association Agreement — Preferential Access",
                "market": "EU",
                "content": "Preferential tariff access for Algerian origin goods since 2005. Proof of Origin: EUR.1 Certificate or Origin Declaration on Invoice (up to 6000 EUR or Approved Exporter). \nSufficient processing required (change in HS-4 heading).",
                "keywords": ["preferential_access", "eur_1", "origin_declaration", "algeria_eu", "tariff_quota"],
                "hints": "Flag if no mention of EUR.1 for EU exports."
            },
            {
                "chunk_id": "CAT08-CERTIFICATE-ORIGIN",
                "title": "Certificate of Origin Types (Algeria)",
                "market": "Global",
                "content": "EUR.1 (EU), Form A (GSP), Arab Certificate of Origin (GAFTA - Duty-free Arab League). Issued by CACI or Customs.",
                "keywords": ["certificate_of_origin", "gafta", "caci", "arab_league"],
                "hints": "GAFTA is major advantage for Gulf market."
            },
            {
                "chunk_id": "CAT08-ALGEX",
                "title": "ALGEX Export Support and Procedures",
                "market": "Algeria",
                "content": "ALGEX services: Market intelligence, matching, subsidies. \nProcedures: CACI registration, Bank account (Compte devises), Customs declaration (DAEx), Health cert (MADR/ONSSA).",
                "keywords": ["algex", "export_procedures", "caci", "madr", "daex"],
                "hints": "Ensure CACI registration is stated."
            },
            {
                "chunk_id": "CAT08-HEALTH-CERT",
                "title": "Phytosanitary and Health Certificates (Algeria)",
                "market": "Global",
                "content": "Phytosanitary: Plant products (ONSSA). Veterinary: Animal products (MADR). Free Sale Cert: Processed food. \nEU listing required for animal products.",
                "keywords": ["phytosanitary", "health_certificate", "onssa", "madr", "third_country_listing"],
                "hints": "Name relevant health authority (ONSSA)."
            },
            {
                "chunk_id": "CAT08-PORTS-LOGISTICS",
                "title": "Main Algerian Export Ports",
                "market": "Global",
                "content": "Ports: Algiers (DZALG), Oran (DZORN), Bejaia (DZBJA - Olive oil focus). \nTransit: 2-3 days to EU, 12-22 days to Gulf.",
                "keywords": ["ports", "logistics", "dzalg", "dzbja", "transit_time"],
                "hints": "Name origin port. Gulf transit time impacts shelf life."
            }
        ]
    },
    {
        "category_id": "CAT-09",
        "category_name": "logistics",
        "chunks": [
            {
                "chunk_id": "CAT09-GS1-BARCODES",
                "title": "GS1 Barcodes and Identification",
                "market": "Global",
                "content": "GTIN-13 (EAN-13) for retail. GTIN-14 for cases. SSCC for pallets. GS1 Algeria managed by CACI.",
                "keywords": ["gs1", "barcode", "gtin", "ean_13", "caci"],
                "hints": "GTIN mandatory for EU retail."
            },
            {
                "chunk_id": "CAT09-PALLET-STANDARDS",
                "title": "Pallet Standards (Euro/ISO)",
                "market": "Global",
                "content": "Euro Pallet (EPAL): 1200x800mm. ISO Pallet: 1200x1000mm. Pallet label: SSCC, GTIN, Lot, Expiry.",
                "keywords": ["pallet", "epal", "euro_pallet", "iso_pallet", "sscc"],
                "hints": "State pallet type; Euro for EU."
            },
            {
                "chunk_id": "CAT09-PACKAGING-REGULATIONS-EU",
                "title": "EU Packaging Regulations (PPWR)",
                "market": "EU",
                "content": "PPWR 2024. Mandatory recyclability 2030. Recycled content targets. Single-use plastic bans (cutlery, polystyrene).",
                "keywords": ["ppwr", "recycling", "plastic_ban", "green_dot"],
                "hints": "Flag polystyrene or plastic straws for EU."
            },
            {
                "chunk_id": "CAT09-TEMPERATURE-COLD-CHAIN",
                "title": "Cold Chain and Temperature Control",
                "market": "Global",
                "content": "Frozen: -18C. Chilled: 0-4C. Ambient: 15-25C. \nGulf Warning: 45C+ summers require reefer/climate-control even for ambient.",
                "keywords": ["cold_chain", "temperature_control", "reefer", "gulf_logistics"],
                "hints": "Flag sensitive items (chocolate/oils) for Gulf without control."
            },
            {
                "chunk_id": "CAT09-IATA-IMDG",
                "title": "Dangerous Goods (IATA/IMDG)",
                "market": "Global",
                "content": "Essential oils, aerosols, alcohol = Dangerous Goods. Require UN number, DGD, and SDS/MSDS.",
                "keywords": ["dangerous_goods", "iata", "imdg", "sds", "msds"],
                "hints": "Mandatory SDS for essential oils."
            },
            {
                "chunk_id": "CAT09-LABELING-PHYSICAL",
                "title": "Physical Packaging Label Requirements",
                "market": "Global",
                "content": "Levels: Consumer Unit, Inner Case, Pallet. Elements: Name, weight, ingredients, allergens, dates, origin, barcode, storage.",
                "keywords": ["labeling", "packaging", "consumer_unit", "outer_case"],
                "hints": "Ensure all 3 levels are addressed for B2B."
            }
        ]
    }
]

for category in NEW_DATA:
    dir_path = DIRS[category["category_id"]]
    for chunk in category["chunks"]:
        metadata = {
            "chunk_id": chunk["chunk_id"],
            "title": chunk["title"],
            "category": category["category_name"].lower(),
            "market": chunk["market"].lower(),
            "jurisdiction": ("algeria" if chunk["market"].lower() == "algeria" else ("european_union" if chunk["market"].lower() == "eu" else "international")),
            "language": "en",
            "source_type": "official_guideline",
            "source_trust_level": "high",
            "embedding_priority": "critical" if "mandatory" in chunk["content"].lower() or "forbidden" in chunk["content"].lower() else "medium",
            "retrieval_summary": chunk["content"][:200] + "...",
            "retrieval_intents": ["compliance_validation", "catalogue_scoring", category["category_id"].lower()],
            "retrieval_keywords": [k.lower() for k in chunk["keywords"]] + [chunk["market"].lower()],
            "scoring_signals": chunk["hints"]
        }
        
        file_path = os.path.join(dir_path, f"{chunk['chunk_id']}.txt")
        with open(file_path, "w", encoding="utf-8") as f:
            f.write("---\n")
            yaml.dump(metadata, f, sort_keys=False)
            f.write("---\n\n")
            f.write(chunk["content"])
        print(f"Generated {file_path}")

print("Knowledge Base expansion complete.")
