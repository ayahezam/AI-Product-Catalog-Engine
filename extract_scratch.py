import json
import asyncio
from pathlib import Path
from modules.catalogue.services.rag.document_processor import extract_text_from_txt

raw_json = """{
  "category_id": "CAT-02",
  "category_name": "HS Codes & Customs Classification",
  "version": "HS Nomenclature 2022",
  "source": "World Customs Organization — wcoomd.org / EU TARIC — ec.europa.eu/taxation_customs",
  "use_in_scoring": ["Section 3 - Technical Specs", "Section 4 - Quality & Compliance", "Section 6 - Logistics"],
  "chunks": [
    {
      "chunk_id": "CAT02-HS-INTRO",
      "title": "HS Code System Overview",
      "content": "The Harmonized System (HS) is the international standard for classifying traded goods. It uses 6-digit codes recognized by 212 countries. The first 2 digits = Chapter, digits 3-4 = Heading, digits 5-6 = Subheading. Countries may add more digits (EU uses 8 digits in TARIC, Algeria uses 8-10 digits).",
      "scoring_hints": "Catalogue must include HS code at minimum to 6 digits. Flag if HS code is missing, vague, or only 4 digits.",
      "compliance_flags": ["Wrong HS code leads to incorrect duty calculation", "Wrong classification can trigger customs seizure"]
    },
    {
      "chunk_id": "CAT02-CH01-24",
      "chapter_range": "01-24",
      "title": "Food & Agricultural Products",
      "description": "Chapters 1–24 cover all live animals, meat, fish, dairy, edible vegetables, fruit, nuts, cereals, milling products, oils, sugar, beverages, and prepared food. This is the most relevant range for Algerian food exporters.",
      "key_headings": [
        {"heading": "0709", "description": "Other vegetables, fresh or chilled (artichokes, olives, peppers)"},
        {"heading": "0802", "description": "Other nuts (pistachios, almonds, dates)"},
        {"heading": "0804", "description": "Dates, figs, pineapples, avocados (dates critical for Algeria)"},
        {"heading": "0901", "description": "Coffee, whether or not roasted"},
        {"heading": "1001", "description": "Wheat and meslin"},
        {"heading": "1006", "description": "Rice"},
        {"heading": "1101", "description": "Wheat or meslin flour"},
        {"heading": "1102", "description": "Cereal flours other than wheat (semolina)"},
        {"heading": "1904", "description": "Prepared cereals, couscous"},
        {"heading": "1905", "description": "Bread, pastry, cakes, biscuits"},
        {"heading": "1509", "description": "Olive oil and its fractions"},
        {"heading": "2009", "description": "Fruit juices, vegetable juices"},
        {"heading": "2101", "description": "Extracts, essences of coffee, tea, mate"},
        {"heading": "2103", "description": "Sauces, condiments, mixed seasonings"},
        {"heading": "2106", "description": "Food preparations not elsewhere specified"}
      ],
      "scoring_hints": "For food catalogues, cross-check HS code against this list. Date products = 0804. Olive oil = 1509. Couscous = 1904.",
      "compliance_flags": ["Organic food same HS but needs EU organic certification", "Geographic Indication products need proof of origin"]
    },
    {
      "chunk_id": "CAT02-CH33",
      "chapter_range": "33",
      "title": "Essential Oils, Cosmetics, Toiletries",
      "description": "Chapter 33 covers perfumes, cosmetics, skincare, soaps, and essential oils. Important for Algerian rose, geranium, and myrtle essential oil exports.",
      "key_headings": [
        {"heading": "3301", "description": "Essential oils (rose, lavender, geranium, myrtle, eucalyptus)"},
        {"heading": "3302", "description": "Mixtures of odoriferous substances for food/beverage industry"},
        {"heading": "3304", "description": "Beauty or make-up preparations, skincare"},
        {"heading": "3305", "description": "Preparations for hair"},
        {"heading": "3307", "description": "Shaving preparations, deodorants, bath preparations"}
      ],
      "scoring_hints": "Essential oils must specify whether pure (3301) or mixture (3302). Misclassification common.",
      "compliance_flags": ["EU Cosmetics Regulation 1223/2009 applies to 3304-3307", "Essential oils need MSDS (Safety Data Sheet) for transport", "REACH regulation may apply for chemical components"]
    },
    {
      "chunk_id": "CAT02-CH39",
      "chapter_range": "39",
      "title": "Plastics and Plastic Articles",
      "description": "Chapter 39 covers primary plastics and manufactured plastic articles. Relevant for Algerian plastic packaging and manufactured goods exports.",
      "key_headings": [
        {"heading": "3923", "description": "Articles for conveyance/packaging of goods — bottles, caps, crates"},
        {"heading": "3924", "description": "Tableware, kitchenware, other household articles of plastic"},
        {"heading": "3926", "description": "Other articles of plastic"}
      ],
      "scoring_hints": "Plastic goods exported to EU face PPWR (Packaging and Packaging Waste Regulation) requirements from 2025.",
      "compliance_flags": ["EU Single Use Plastics Directive 2019/904 bans certain plastic items", "Extended Producer Responsibility (EPR) applies for EU market"]
    },
    {
      "chunk_id": "CAT02-CH44",
      "chapter_range": "44",
      "title": "Wood and Wood Articles",
      "description": "Chapter 44 covers wood, charcoal, and wood articles. Relevant for Algerian cork oak and wood products.",
      "key_headings": [
        {"heading": "4401", "description": "Fuel wood, wood chips, sawdust"},
        {"heading": "4403", "description": "Wood in the rough"},
        {"heading": "4407", "description": "Wood sawn or chipped lengthwise"},
        {"heading": "4412", "description": "Plywood, veneered panels"},
        {"heading": "4501", "description": "Natural cork, raw or simply prepared (Chapter 45)"}
      ],
      "scoring_hints": "Cork products classified under Chapter 45, not 44. Flag if misclassified.",
      "compliance_flags": ["EU Timber Regulation (EUTR) 995/2010 — must prove legal harvest", "EU Deforestation Regulation (EUDR) 2023/1115 — full supply chain traceability required from Dec 2024"]
    },
    {
      "chunk_id": "CAT02-CH63",
      "chapter_range": "63",
      "title": "Textiles — Made-up Articles, Sets",
      "description": "Chapter 63 covers made-up textile articles not classified elsewhere — rugs, blankets, curtains, sacks, tarpaulins.",
      "key_headings": [
        {"heading": "6301", "description": "Blankets and travelling rugs"},
        {"heading": "6303", "description": "Curtains, drapes, blinds"},
        {"heading": "6304", "description": "Furnishing articles (excluding 9404)"},
        {"heading": "6305", "description": "Sacks and bags for packing goods"},
        {"heading": "6308", "description": "Needlecraft sets"}
      ],
      "scoring_hints": "Traditional Algerian handicraft textiles often miscoded. Handwoven rugs may fall under 5702 (woven carpets) not 6301.",
      "compliance_flags": ["EU textile labeling Regulation 1007/2011 requires fiber composition on label", "Textile imports from Algeria may benefit from EU-Algeria Association Agreement duty reductions"]
    },
    {
      "chunk_id": "CAT02-TARIC",
      "title": "EU TARIC — Additional EU Requirements by HS Code",
      "content": "TARIC (Integrated Tariff of the European Union) adds EU-specific codes on top of HS codes: duty rates, tariff quotas, anti-dumping duties, import licenses, and product-specific restrictions. Each TARIC subheading may have: entry price systems (fresh produce), maximum residue limits (food), CITES restrictions (protected species), dual-use controls (chemicals).",
      "key_checks": [
        "Check TARIC for entry price for fresh fruit/vegetables (seasonal duties)",
        "Verify no anti-dumping duty on product category",
        "Confirm no import license requirement",
        "Verify no CITES Appendix I/II listing for plant/animal products"
      ],
      "source_url": "ec.europa.eu/taxation_customs/dds2/taric",
      "scoring_hints": "Catalogue HS code should be verifiable against TARIC. Flag products in sensitive categories (dates, olive oil, textiles) for manual TARIC review."
    }
  ]
}"""

data = json.loads(raw_json)

lines = []
lines.append(f"{data['category_name']} ({data['version']})")
lines.append(f"Source: {data['source']}")
lines.append("")

for chunk in data["chunks"]:
    lines.append(f"Section {chunk['title']}")
    if "chapter_range" in chunk:
        lines.append(f"Chapter Range: {chunk['chapter_range']}")
    if "content" in chunk:
        lines.append(chunk["content"])
    if "description" in chunk:
        lines.append(chunk["description"])
    if "key_headings" in chunk:
        for kh in chunk["key_headings"]:
            lines.append(f"Heading {kh['heading']}: {kh['description']}")
    if "key_checks" in chunk:
        for kc in chunk["key_checks"]:
            lines.append(f"- {kc}")
    lines.append("")

formatted_text = "\\n".join(lines)
txt_path = Path("scratch_hscodes.txt")
txt_path.write_text(formatted_text, encoding="utf-8")

async def main():
    result = await extract_text_from_txt(str(txt_path))
    print(json.dumps({
        "stats": {
            "page_count": result["page_count"],
            "word_count": result["word_count"],
            "extraction_method": result["extraction_method"],
            "quality_score": result["quality_score"],
            "language_detected": result["language_detected"]
        },
        "preview": result["cleaned_text"][:500]
    }))

asyncio.run(main())
