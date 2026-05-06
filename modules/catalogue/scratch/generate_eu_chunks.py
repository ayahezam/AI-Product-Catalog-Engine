import os
import yaml

EU_DIR = "knowledge_base/documents/eu"
os.makedirs(EU_DIR, exist_ok=True)

# Prioritized sections from EU 1169/2011
EU_CHUNKS = [
    {
        "id": "EU1169-ART09-MANDATORY",
        "title": "Article 9: List of Mandatory Particulars",
        "content": """Article 9 of Regulation (EU) No 1169/2011 defines the mandatory food information that must appear on the label:
1. The name of the food.
2. The list of ingredients.
3. Any ingredient or processing aid listed in Annex II causing allergies or intolerances.
4. The quantity of certain ingredients or categories of ingredients.
5. The net quantity of the food.
6. The date of minimum durability or the ‘use by’ date.
7. Any special storage conditions and/or conditions of use.
8. The name or business name and address of the food business operator.
9. The country of origin or place of provenance where provided for in Article 26.
10. Instructions for use where it would be difficult to make appropriate use of the food in the absence of such instructions.
11. With respect to beverages containing more than 1,2 % by volume of alcohol, the actual alcoholic strength by volume.
12. A nutrition declaration.""",
        "keywords": ["mandatory", "label", "particulars", "eu_1169", "requirements"]
    },
    {
        "id": "EU1169-ART13-FONT",
        "title": "Article 13: Presentation and Font Size",
        "content": """Mandatory food information shall be marked in a conspicuous place in such a way as to be easily visible, clearly legible and, where appropriate, indelible.
        
In the case of prepacked foods, mandatory food information shall appear directly on the package or on a label attached thereto.

The font size (x-height) of the mandatory particulars must be equal to or greater than 1.2 mm. 
If the largest surface of the packaging is less than 80 cm², the x-height may be reduced to 0.9 mm.""",
        "keywords": ["font_size", "legibility", "x_height", "labelling", "presentation"]
    },
    {
        "id": "EU1169-ART21-ALLERGENS",
        "title": "Article 21: Labeling of Certain Substances causing Allergies",
        "content": """Any ingredient or processing aid listed in Annex II (Allergens) must be:
1. Indicated in the list of ingredients with a clear reference to the name of the substance.
2. Emphasized through a typeset that clearly distinguishes it from the rest of the list of ingredients, for example by means of the font, style or background colour.

In the absence of a list of ingredients, the indication shall comprise the word 'contains' followed by the name of the substance or product as listed in Annex II.""",
        "keywords": ["allergens", "annex_ii", "bold", "emphasis", "intolerance"]
    },
    {
        "id": "EU1169-ANNEX-II-LIST",
        "title": "Annex II: Substances causing Allergies or Intolerances",
        "content": """Official EU List of Allergens:
1. Cereals containing gluten (wheat, rye, barley, oats, spelt, kamut).
2. Crustaceans and products thereof.
3. Eggs and products thereof.
4. Fish and products thereof.
5. Peanuts and products thereof.
6. Soybeans and products thereof.
7. Milk and products thereof (including lactose).
8. Nuts (almonds, hazelnuts, walnuts, cashews, pecan, Brazil, pistachio, macadamia).
9. Celery and products thereof.
10. Mustard and products thereof.
11. Sesame seeds and products thereof.
12. Sulphur dioxide and sulphites at concentrations of more than 10 mg/kg or 10 mg/litre.
13. Lupin and products thereof.
14. Molluscs and products thereof.""",
        "keywords": ["allergen_list", "gluten", "milk", "peanuts", "mustard", "sulphites"]
    },
    {
        "id": "EU1169-ART30-NUTRITION",
        "title": "Article 30: Content of Nutrition Declaration",
        "content": """The mandatory nutrition declaration shall include:
(a) energy value; and
(b) the amounts of fat, saturates, carbohydrate, sugars, protein and salt.

The content of the mandatory nutrition declaration may be supplemented with an indication of the amounts of one or more of the following:
(a) mono-unsaturates;
(b) polyunsaturates;
(c) polyols;
(d) starch;
(e) fibre;
(f) any of the vitamins or minerals listed in point 1 of Part A of Annex XIII.""",
        "keywords": ["nutrition", "energy", "fat", "sugar", "protein", "salt", "declaration"]
    }
]

for c in EU_CHUNKS:
    metadata = {
        "chunk_id": c["id"],
        "title": c["title"],
        "category": "eu_regulations",
        "document_type": "regulatory_standard",
        "chunk_type": "compliance_requirement",
        "market": "eu",
        "jurisdiction": "european_union",
        "language": "en",
        "source_type": "official_regulation",
        "source_url": "https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32011R1169",
        "authority": "European Parliament and Council",
        "authority_level": "official_regulator",
        "publication_date": "2011-10-25",
        "last_verified": "2024-05-01",
        "status": "active",
        "confidence": "high",
        "source_trust_level": "official_regulator",
        "embedding_priority": "critical",
        "retrieval_summary": f"Mandatory compliance requirements from EU Regulation 1169/2011 regarding {c['title']}.",
        "retrieval_keywords": c["keywords"] + ["eu", "compliance", "1169_2011", "food_info"],
        "use_in_sections": ["compliance", "labelling", "nutrition"]
    }
    
    file_path = os.path.join(EU_DIR, f"{c['id']}.txt")
    with open(file_path, "w", encoding="utf-8") as f:
        f.write("---\n")
        yaml.dump(metadata, f, sort_keys=False)
        f.write("---\n\n")
        f.write(c["content"])
    print(f"Generated {file_path}")
