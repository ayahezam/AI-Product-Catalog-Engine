import os
import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from dotenv import load_dotenv

load_dotenv()

from modules.nlp.services.translation import (
    clean_ocr_text,
    protect_tokens,
    restore_tokens,
    is_numeric_only,
    should_skip_key,
    strip_lang_suffix,
    get_field_type,
    translate_single_field,
    call_paid_api,
    call_mistral,
    call_gemini,
    call_groq,
    call_google_translate,
    _translation_cache,
    get_cache_key,
    TARGET_LANGUAGES,
    render_translation_prompt,
    translate_value,
    translate_dict,
    translate_raw_text,
)

skip_no_mistral = pytest.mark.skipif(
    not os.getenv("MISTRAL_API_KEY"),
    reason="MISTRAL_API_KEY not set"
)
skip_no_gemini = pytest.mark.skipif(
    not os.getenv("GEMINI_API_KEY"),
    reason="GEMINI_API_KEY not set"
)
skip_no_groq = pytest.mark.skipif(
    not os.getenv("GROQ_API_KEY"),
    reason="GROQ_API_KEY not set"
)

@pytest.fixture(autouse=True)
def clear_cache():
    _translation_cache.clear()
    yield
    _translation_cache.clear()

TYPE1_JSON = {
    "source_language": "FR",
    "target_languages": ["EN"],
    "payload": {
        "company_info": {
            "company_tagline": 
                "Pure Algerian Excellence — Since 1982",
            "company_main_activity": 
                "Production de pâtes à tartiner et produits alimentaires",
            "company_history": 
                "Produit par Sarl CEBON, Zone Industrielle Arbal, Oran.",
            "company_quality_vision": 
                "Innovation et normes de sécurité alimentaire strictes."
        },
        "product_descriptions": {
            "product_name_fr": 
                "El Mordjene - Pâte à tartiner aux noisettes et cacao",
            "description_fr": 
                "Pâte à tartiner algérienne aux noisettes et cacao. Élu produit de l'année.",
            "buyer_benefits_fr": 
                "Produit sans gluten\nCertifié ISO 22000\nEmballage 100% recyclable",
            "esg_statement_fr": 
                "Cacao issu de sources durables."
        },
        "technical_and_compliance": {
            "composition": 
                "Sucre, huile de palme, noisettes (13%), lait écrémé en poudre (8.7%), poudre de cacao (7.4%), lécithine de soja, vanille",
            "applicable_norms": "ISO 9001, Halal",
            "storage_conditions": 
                "Conserver dans un endroit frais et sec",
            "quality_norms": "GLUTEN FREE",
            "regulatory_compliance_eu": 
                "Conforme aux directives européennes sur le chocolat."
        },
        "logistics_and_commercial": {
            "packaging_description": 
                "Pot en verre avec couvercle doré, 12 par carton",
            "payment_conditions": 
                "30% d'acompte, 70% avant expédition",
            "volume_discounts": 
                "5% de réduction pour les commandes supérieures à 10 palettes",
            "contact_email": "contact@cebon.dz",
            "prix_unitaire": "EUR 2.45",
            "lot": "LOT-46-47"
        },
        "esg_and_traceability": {
            "raw_material_origin": 
                "Cacao du Ghana, noisettes de Turquie",
            "environmental_impact": 
                "Emballage en verre recyclable",
            "social_commitments": 
                "Approvisionnement en cacao issu du commerce équitable"
        }
    }
}

TYPE2_JSON = {
    "source_language": "EN",
    "target_languages": ["FR", "ES", "AR"],
    "payload": {
        "company_info": {
            "company_tagline": 
                "Premium organic oils from the heart of Algeria",
            "company_main_activity": 
                "Production and export of certified organic cold-pressed vegetable oils",
            "company_history": 
                "Founded in 2010 in the Bejaia region. 14 years of export experience.",
            "company_quality_vision": 
                "All products undergo third-party laboratory testing before shipment."
        },
        "technical_and_compliance": {
            "composition": 
                "100% pure virgin coconut oil, cold-pressed, unrefined",
            "applicable_norms": 
                "EU Regulation 1169/2011, EU Organic Regulation 2018/848",
            "storage_conditions": 
                "Store in cool dry place 15-25°C. Solidification below 24°C is normal.",
            "quality_norms": "ISO 22000:2018 Food Safety Management",
            "regulatory_compliance_eu": 
                "Compliant with EU Organic Regulation 2018/848",
            "tests_performed": 
                "Peroxide value, free fatty acid content, moisture content"
        },
        "logistics_and_commercial": {
            "packaging_description": 
                "500ml dark amber glass bottle, bilingual FR/EN label",
            "payment_conditions": 
                "30 percent deposit, 70 percent against bill of lading",
            "contact_email": "sales@algerianpurenaturals.dz",
            "prix_export": "USD 8.50"
        },
        "esg_and_traceability": {
            "raw_material_origin": 
                "Coconuts from Ecocert-audited organic farms in Cote d Ivoire",
            "environmental_impact": 
                "Production facility 40% solar energy. All packaging recyclable.",
            "social_commitments": 
                "85% of production staff from Bejaia region"
        },
        "ai_generated_content": {
            "product_name": 
                "Organic Cold-Pressed Virgin Coconut Oil",
            "commercial_description": 
                "Premium cold-pressed virgin coconut oil sourced from Ecocert-certified organic farms. Suitable for food industry, cosmetics, and pharmaceutical applications.",
            "buyer_benefits": [
                "Certified organic by Ecocert SA — meets EU 2018/848 requirements",
                "Cold-pressed extraction preserves natural MCT content and lauric acid",
                "Triple-use product: food-grade, cosmetic-grade, pharmaceutical-grade"
            ],
            "export_arguments": [
                "Compliant with EU Regulation 1169/2011 and Codex STAN 240-2003",
                "Preferential tariff access for European and Gulf markets",
                "High volume availability with strict batch-level quality control"
            ],
            "esg_statement": 
                "Committed to sustainable sourcing from Ecocert-audited farms."
        }
    }
}

CHOCOLATE_JSON = {
    "source_language": "EN",
    "target_languages": ["FR", "ES", "AR"],
    "payload": {
        "company_info": {
            "company_tagline": 
                "Custom chocolate products made from Peruvian cacao",
            "company_main_activity": 
                "Production and export of organic single-origin chocolate products",
            "company_history": 
                "OrganicCrops E.I.R.L., based in Tarapoto, San Martin region, Peru. Specializing in bean-to-bar organic chocolate since 2020.",
            "company_quality_vision": 
                "All products are certified organic and traceable from bean to bar, with third-party certification by SENASA and compliance with USDA Organic and EU organic standards.",
            "company_esg_commitments": 
                "Organic cultivation practices. GMO-free and BSE/TSE-free production. Recyclable packaging commitment. Fairtrade sourcing principles applied across supply chain."
        },
        "technical_and_compliance": {
            "composition": 
                "Organic cacao paste, organic cacao butter, organic panela sugar",
            "applicable_norms": 
                "SENASA, USDA Organic, EU Organic, Kosher, Halal, Fairtrade FLO",
            "storage_conditions": 
                "Store in a temperature and humidity controlled environment, away from sunlight and heat sources. Storage temperature 18-25 degrees Celsius, humidity 50-65 percent.",
            "quality_norms": 
                "GMO-free, BSE/TSE-free, Gluten Free, Vegetarian and Vegan, Kosher, Halal, non-irradiated",
            "regulatory_compliance_eu": 
                "Compliant with EU Organic Regulation. Certified by EU-approved organic certification body.",
            "regulatory_compliance_usa": 
                "USDA Organic certified. Compliant with US organic import requirements.",
            "tests_performed": 
                "Microbiological analysis including yeast max 10000 cfu/g, mold max 1000 cfu/g, E. coli absent, Salmonella absent, Staphylococcus aureus max 10 cfu/g. Chemical analysis: ash max 2.5 percent, fat min 50 percent cacao butter, humidity max 2 percent, pH level 5 to 6.5."
        },
        "logistics_and_commercial": {
            "packaging_description": 
                "Blocks: 6 polyethylene bags of 5kg each, 30kg per box. Wafers: 4 polyethylene bags of 5kg each, 20kg per box. Chips: 3 polyethylene bags of 5kg each, 15kg per box.",
            "payment_conditions": 
                "Standard international payment terms. Contact supplier for details.",
            "volume_discounts": 
                "Contact OrganicCrops for volume pricing on orders exceeding 1 pallet."
        },
        "esg_and_traceability": {
            "raw_material_origin": 
                "Cacao beans from San Martin region, Peru. Blend of Trinitario 25 percent, CCN51 25 percent, and Criollo 50 percent.",
            "batch_traceability": 
                "Full traceability from cacao bean reception through roasting, grinding, pressing, mixing, refining, tempering, and packaging. Metal detection at two stages.",
            "environmental_impact": 
                "Organic cultivation avoids synthetic pesticides and fertilizers. Recyclable polyethylene packaging. GMO-free supply chain.",
            "social_commitments": 
                "Fairtrade FLO principles applied. Supporting smallholder cacao farmers in San Martin region of Peru."
        },
        "ai_generated_content": {
            "product_name": 
                "Organic 70% Dark Chocolate — Peruvian Single Origin",
            "commercial_description": 
                "Premium 70% dark chocolate crafted from a blend of Trinitario, CCN51, and Criollo cacao beans sourced from certified organic farms in the San Martin region of Peru. Available in bulk blocks, wafers, and chips for food manufacturing and confectionery applications.",
            "buyer_benefits": [
                "Multi-certified organic product: SENASA, USDA Organic, and EU Organic certifications available in a single SKU, simplifying regulatory compliance for import into North American and European markets",
                "Flexible bulk formats — blocks, wafers, and chips — reduce downstream processing costs for confectionery manufacturers and chocolate coating operations",
                "Clean label profile: GMO-free, gluten-free, vegan, Kosher, and Halal certified, enabling access to multiple retail segments and dietary markets simultaneously"
            ],
            "export_arguments": [
                "Produced in Peru under SENASA supervision with full chain-of-custody documentation, meeting EU and US import traceability requirements",
                "Competitive FOB Callao pricing with 19-day lead time and 1-pallet MOQ, accessible for mid-size importers testing new product lines",
                "Custom bean blends and organic sweetener options available to order, reducing development costs for private-label chocolate manufacturers"
            ],
            "esg_statement": 
                "OrganicCrops is committed to sustainable cacao sourcing from organic farms in the Peruvian Amazon, supporting biodiversity and applying Fairtrade principles across its supply chain."
        }
    }
}

SAFFRON_JSON = {
    "source_language": "EN",
    "target_languages": ["FR", "ES", "AR"],
    "payload": {
        "company_info": {
            "company_tagline": 
                "Premium single-origin saffron from Iran",
            "company_main_activity": 
                "Import, packaging, and distribution of premium spices and aromatic ingredients for retail and food service markets",
            "company_history": 
                "Aromatica, based in Carugate, Italy. Long-standing supplier of internationally procured spice ingredients, operating under European food safety standards.",
            "company_quality_vision": 
                "All products are sourced internationally and packaged under strict quality assurance protocols. Quality parameters verified against ISO standards for saffron and microbiological safety.",
            "company_esg_commitments": 
                "Sustainably sourced saffron from Iranian farms. Minimal packaging footprint using multilayer envelopes designed to protect product integrity and extend shelf life."
        },
        "technical_and_compliance": {
            "composition": "100% Saffron",
            "applicable_norms": 
                "ISO 3632-2:2010, FSANZ Food Standards Code Standard 1.5.2",
            "storage_conditions": 
                "Keep in a dry and cool place. Protect from direct sunlight. Room temperature storage.",
            "quality_norms": 
                "Non-GMO. No artificial colours or flavours. No additives.",
            "regulatory_compliance_eu": 
                "Compliant with EU food labelling regulations. Free from all 14 major EU allergens including gluten, milk, eggs, nuts, and soy.",
            "tests_performed": 
                "TVC max 1000000 cfu/g per ISO 4833:2003, yeasts and moulds max 10000 cfu/g per ISO 21527-2:2008, total coliforms max 10000 cfu/g per ISO 4832:2006, E. coli below 10 cfu/g, Salmonella absent in 25g. Chemical: moisture below 10 percent per ISO 3632-2:2010."
        },
        "logistics_and_commercial": {
            "packaging_description": 
                "Retail unit: multilayer envelope 0.125g net weight, dimensions 5.5 x 7.5 cm. Transparent plastic box of 100 envelopes. Mastercarton of 100 boxes, tare weight 15.25 kg.",
            "payment_conditions": 
                "Contact Aromatica for commercial terms.",
            "volume_discounts": 
                "Mastercarton format available for bulk orders."
        },
        "esg_and_traceability": {
            "raw_material_origin": 
                "Saffron sourced from Iran, 100 percent internationally procured.",
            "batch_traceability": 
                "Expiry date printed on single pouches. Expiry date and lot number printed on boxes and mastercartons.",
            "environmental_impact": 
                "Multilayer envelope packaging minimizes product waste through extended shelf life protection. 4-year shelf life reduces supply chain losses.",
            "social_commitments": 
                "Supporting traditional saffron farming communities in Iran through consistent long-term sourcing relationships."
        },
        "ai_generated_content": {
            "product_name": 
                "Fiore Premium Iranian Saffron Powder — 0.125g Retail Portion",
            "commercial_description": 
                "Single-origin Iranian saffron powder, packaged in hermetically sealed multilayer envelopes under Italian quality assurance standards. 100 percent pure saffron with no additives, colours, or flavours.",
            "buyer_benefits": [
                "100 percent pure saffron verified by ISO 3632-2:2010 moisture testing and full microbiological panel, meeting European food safety import standards",
                "Pre-portioned 0.125g retail envelopes eliminate consumer over-use and reduce waste, enabling premium shelf positioning in specialty food retail",
                "4-year shelf life with lot-number traceability on all packaging levels reduces inventory risk and simplifies recall management"
            ],
            "export_arguments": [
                "EU allergen declaration complete — free from all 14 major allergens — enabling direct listing in European retail chains without additional compliance review",
                "Mastercarton format with high unit density optimizes container utilization for cost-effective export to European, Gulf, and North African markets",
                "Italian supplier with established EU food safety compliance documentation accelerates import clearance for buyers in regulated markets"
            ],
            "esg_statement": 
                "Aromatica sources saffron directly from traditional Iranian farming regions, supporting smallholder spice producers through stable long-term procurement. Extended shelf life packaging reduces food waste across the supply chain."
        }
    }
}


REAL_OCR_TEXT = """
gluten Sans
colorant Sans Y
conservateur Sans
Elude indépendante basée sur l'innovation réalisée 
par Tinstitot IMMAR 59 % 550
consommateurs Algáriens
Ingrédients : Sucre , halle de palme , noisettes , 
lait écrémé en poudre , lactosénum , poudre de cacao
Ingredients : Sugar , palm oil , hazelouts , skazed mil
powdes , mik serum , cocoa powder , emulsiners : 
lecithin , van Ba aroma .
332K0 / 79kca
SCANNIZ MOR
- DONT ACIDES GRAS SATURES
1.5 %
Produced by Sarl CEBON zone industrielle arbal
Oran - ALGERIA
contains milk and hazelnut paste .
Store in a cool , dry place . net weight (+/- 5 %
Brand registered . GLUTEN FREE .
contient du lait et de la paite de noisette .
Weight / Poids : 350g
Gagnant de la catégorie pâte à tartiner aux noisettes
"""

def test_clean_ocr_reduces_noise():
    result = clean_ocr_text(REAL_OCR_TEXT)
    assert isinstance(result, str)
    assert len(result) > 0
    assert len(result) < len(REAL_OCR_TEXT)
    assert "noisettes" in result
    assert "Sarl CEBON" in result

def test_protect_tokens_wraps_brand_and_cert():
    text = "El Mordjene est certifié ISO 22000 et pèse 350g"
    protected, token_map = protect_tokens(text)
    assert "El Mordjene" not in protected
    assert "ISO 22000" not in protected
    assert "350g" not in protected
    assert "{{PROTECTED_" in protected
    assert "El Mordjene" in token_map.values()
    assert "ISO 22000" in token_map.values()

def test_restore_tokens_recovers_original():
    text = "El Mordjene est certifié ISO 22000 et pèse 350g"
    protected, token_map = protect_tokens(text)
    fake_translated = protected.upper()
    restored = restore_tokens(fake_translated, token_map)
    assert "El Mordjene" in restored
    assert "ISO 22000" in restored
    assert "350g" in restored

def test_is_numeric_only_true_cases():
    for value in ["350g", "1.5%", "750 ml", "2026-04-23", "12", "18"]:
        assert is_numeric_only(value) is True

def test_is_numeric_only_false_cases():
    for value in ["Pâte à tartiner", "ISO 22000", "GLUTEN FREE", "", "30% deposit, 70% before shipment"]:
        assert is_numeric_only(value) is False

def test_should_skip_key_protected():
    for key in ["prix_unitaire", "contact_email", "lot", "batch_number", "fournisseur_nom", "source_language", "target_languages", "applicable_norms", "quality_norms"]:
        assert should_skip_key(key) is True

def test_should_skip_key_normal():
    for key in ["nom_produit", "ingredients", "company_tagline", "description", "buyer_benefits", "esg_statement"]:
        assert should_skip_key(key) is False

def test_strip_lang_suffix():
    assert strip_lang_suffix("product_name_fr") == "product_name"
    assert strip_lang_suffix("description_ar") == "description"
    assert strip_lang_suffix("buyer_benefits_es") == "buyer_benefits"
    assert strip_lang_suffix("company_tagline") == "company_tagline"
    assert strip_lang_suffix("esg_statement_it") == "esg_statement"

def test_get_field_type_with_suffix():
    assert get_field_type("product_name_fr") == "product name"
    assert get_field_type("description_fr") == "product description"
    assert get_field_type("buyer_benefits_fr") == "buyer benefit statement"
    assert get_field_type("company_tagline") == "company tagline"
    assert get_field_type("unknown_field_xyz") == "product text"


# =============================================================================
# GROUP 2 — Orchestrator logic (Uses mocks — no API keys needed)
# =============================================================================

@pytest.mark.asyncio
async def test_single_field_cache_hit():
    _translation_cache.clear()
    _translation_cache[get_cache_key("test text", "en")] = {"value": "cached result", "translated": True}
    
    with patch("modules.nlp.services.translation.call_mistral") as mock_mistral:
        result = await translate_single_field("test text", "en", "fr")
        
    assert result["value"] == "cached result"
    assert mock_mistral.called is False

@pytest.mark.asyncio
async def test_single_field_source_equals_target():
    result = await translate_single_field("Pâte à tartiner", "fr", "fr")
    assert result["translated"] is False
    assert result["reason"] == "source equals target"

@pytest.mark.asyncio
async def test_single_field_numeric_passthrough():
    result = await translate_single_field("350g", "en", "fr")
    assert result["translated"] is False
    assert result["reason"] == "numeric passthrough"

@pytest.mark.asyncio
async def test_single_field_all_apis_fail():
    with patch("modules.nlp.services.translation.call_mistral", side_effect=Exception("down")), \
         patch("modules.nlp.services.translation.call_gemini", side_effect=Exception("down")), \
         patch("modules.nlp.services.translation.call_groq", side_effect=Exception("down")), \
         patch("modules.nlp.services.translation.call_google_translate", side_effect=Exception("down")):
        
        result = await translate_single_field("Pâte à tartiner", "de", "fr")
        
    assert result["translated"] is False
    assert "error" in result

@pytest.mark.asyncio
async def test_single_field_mistral_fails_falls_to_gemini():
    with patch("modules.nlp.services.translation.call_mistral", side_effect=Exception("down")), \
         patch("modules.nlp.services.translation.call_gemini", return_value="Nuss-Kakao-Aufstrich"):
        
        result = await translate_single_field("Pâte à tartiner noisettes et cacao", "de", "fr")
        
    assert result["translated"] is True
    assert result["value"] == "Nuss-Kakao-Aufstrich"

@pytest.mark.asyncio
async def test_single_field_mistral_gemini_fail_falls_to_groq():
    with patch("modules.nlp.services.translation.call_mistral", side_effect=Exception("down")), \
         patch("modules.nlp.services.translation.call_gemini", side_effect=Exception("down")), \
         patch("modules.nlp.services.translation.call_groq", return_value="Nuss-Kakao-Aufstrich"):
        
        result = await translate_single_field("Pâte à tartiner noisettes et cacao", "de", "fr")
        
    assert result["translated"] is True
    assert result["value"] == "Nuss-Kakao-Aufstrich"

@pytest.mark.asyncio
async def test_single_field_arabic_quality_warning():
    with patch("modules.nlp.services.translation.call_mistral", return_value="This is not Arabic text at all"), \
         patch("modules.nlp.services.translation.call_gemini", side_effect=Exception("down")), \
         patch("modules.nlp.services.translation.call_groq", side_effect=Exception("down")), \
         patch("modules.nlp.services.translation.call_google_translate", return_value="This is not Arabic text at all"):
        
        result = await translate_single_field("Pâte à tartiner", "ar", "fr")
        
    assert result.get("quality_warning") is True

@pytest.mark.asyncio
async def test_paid_api_raises_not_implemented():
    with patch("modules.nlp.services.translation.USE_PAID_API", True), \
         patch("modules.nlp.services.translation.PAID_API_KEY", ""), \
         patch("modules.nlp.services.translation.PAID_API_PROVIDER", ""):
        
        with pytest.raises(NotImplementedError) as exc:
            await call_paid_api("system prompt", "user prompt")
        
        assert "Paid API not yet configured" in str(exc.value)


# =============================================================================
# GROUP 3 — Real API translation quality
# =============================================================================

TEST_FIELDS = {
  "product_name": 
    "Pâte à tartiner aux noisettes et cacao El Mordjene",
  "ingredients": 
    "Sucre, huile de palme, noisettes (13%), lait écrémé en poudre (8.7%), poudre de cacao (7.4%), lécithine de soja, vanille",
  "description": 
    "Pâte à tartiner algérienne premium aux noisettes et cacao, élue produit de l'année. Certifiée ISO 22000 et Halal.",
  "storage": 
    "Conserver dans un endroit frais et sec, à l'abri de la lumière.",
  "esg": 
    "Emballage 100% recyclable. Cacao issu de sources durables."
}

TARGET_LANGS_QUALITY = ["en", "ar", "de", "es"]

@skip_no_mistral
@pytest.mark.asyncio
async def test_mistral_translation_quality():
    print("\n=== MISTRAL TRANSLATION QUALITY ===")
    for field_name, text in TEST_FIELDS.items():
        print(f"\n--- {field_name.upper()} ---")
        print(f"SOURCE (FR): {text}")
        for lang in TARGET_LANGS_QUALITY:
            system_p, user_p = render_translation_prompt(text, lang, field_name)
            result = await call_mistral(system_p, user_p)
            print(f"{lang.upper()}: {result}")
            assert isinstance(result, str)
            assert len(result) > 0


# =============================================================================
# GROUP 4: translate_value
# =============================================================================

@pytest.mark.asyncio
async def test_translate_value_string():
    with patch(
        "modules.nlp.services.translation.translate_single_field",
        new=AsyncMock(return_value={"value": "translated", "translated": True})
    ):
        result = await translate_value("Some text", "en", "fr")
    assert result == "translated"

@pytest.mark.asyncio
async def test_translate_value_list_of_strings():
    with patch(
        "modules.nlp.services.translation.translate_single_field",
        new=AsyncMock(return_value={"value": "translated item", "translated": True})
    ):
        result = await translate_value(
            ["Item one", "Item two", "Item three"], "es", "en"
        )
    assert isinstance(result, list)
    assert len(result) == 3
    assert all(item == "translated item" for item in result)

@pytest.mark.asyncio
async def test_translate_value_passthrough_types():
    assert await translate_value(None, "en", "fr") is None
    assert await translate_value(42, "en", "fr") == 42
    assert await translate_value(True, "en", "fr") is True
    assert await translate_value(3.14, "en", "fr") == 3.14
    assert await translate_value("", "en", "fr") == ""

@skip_no_gemini
@pytest.mark.asyncio
async def test_gemini_translation_quality():
    print("\n=== GEMINI TRANSLATION QUALITY ===")
    for field_name, text in TEST_FIELDS.items():
        print(f"\n--- {field_name.upper()} ---")
        print(f"SOURCE (FR): {text}")
        for lang in TARGET_LANGS_QUALITY:
            system_p, user_p = render_translation_prompt(text, lang, field_name)
            result = await call_gemini(system_p, user_p)
            print(f"{lang.upper()}: {result}")
            assert isinstance(result, str)
            assert len(result) > 0

@skip_no_groq
@pytest.mark.asyncio
async def test_groq_translation_quality():
    print("\n=== GROQ TRANSLATION QUALITY ===")
    for field_name, text in TEST_FIELDS.items():
        print(f"\n--- {field_name.upper()} ---")
        print(f"SOURCE (FR): {text}")
        for lang in TARGET_LANGS_QUALITY:
            system_p, user_p = render_translation_prompt(text, lang, field_name)
            result = await call_groq(system_p, user_p)
            print(f"{lang.upper()}: {result}")
            assert isinstance(result, str)
            assert len(result) > 0


# =============================================================================
# GROUP 5: translate_dict — Type 1 JSON
# =============================================================================

@pytest.mark.asyncio
async def test_type1_single_target_output_structure():
    with patch(
        "modules.nlp.services.translation.translate_single_field",
        new=AsyncMock(return_value={"value": "mocked", "translated": True})
    ):
        result = await translate_dict(TYPE1_JSON)

    assert "EN" in result
    assert len(result) == 1
    assert result["EN"]["source_language"] == "FR"
    assert result["EN"]["target_language"] == "EN"
    assert "payload" in result["EN"]

@pytest.mark.asyncio
async def test_type1_protected_fields_pass_through():
    with patch(
        "modules.nlp.services.translation.translate_single_field",
        new=AsyncMock(return_value={"value": "mocked", "translated": True})
    ):
        result = await translate_dict(TYPE1_JSON)
    payload = result["EN"]["payload"]

    assert payload["logistics_and_commercial"]["contact_email"] == "contact@cebon.dz"
    assert payload["logistics_and_commercial"]["prix_unitaire"] == "EUR 2.45"
    assert payload["logistics_and_commercial"]["lot"] == "LOT-46-47"
    assert payload["technical_and_compliance"]["applicable_norms"] == "ISO 9001, Halal"
    assert payload["technical_and_compliance"]["quality_norms"] == "GLUTEN FREE"

@pytest.mark.asyncio
async def test_type1_lang_tagged_keys_preserved():
    with patch(
        "modules.nlp.services.translation.translate_single_field",
        new=AsyncMock(return_value={"value": "mocked translation", "translated": True})
    ):
        result = await translate_dict(TYPE1_JSON)
    payload = result["EN"]["payload"]

    assert "product_name_fr" in payload["product_descriptions"]
    assert "description_fr" in payload["product_descriptions"]
    assert "buyer_benefits_fr" in payload["product_descriptions"]
    assert payload["product_descriptions"]["product_name_fr"] == "mocked translation"


# =============================================================================
# GROUP 6: translate_dict — Type 2 JSON
# =============================================================================

@pytest.mark.asyncio
async def test_type2_multiple_targets_output_structure():
    with patch(
        "modules.nlp.services.translation.translate_single_field",
        new=AsyncMock(return_value={"value": "mocked", "translated": True})
    ):
        result = await translate_dict(TYPE2_JSON)

    assert "FR" in result
    assert "ES" in result
    assert "AR" in result
    assert len(result) == 3

@pytest.mark.asyncio
async def test_type2_list_fields_translated():
    with patch(
        "modules.nlp.services.translation.translate_single_field",
        new=AsyncMock(return_value={"value": "mocked item", "translated": True})
    ):
        result = await translate_dict(TYPE2_JSON)

    for target in ["FR", "ES", "AR"]:
        benefits = result[target]["payload"]["ai_generated_content"]["buyer_benefits"]
        assert isinstance(benefits, list)
        assert len(benefits) == 3
        assert all(item == "mocked item" for item in benefits)

        args = result[target]["payload"]["ai_generated_content"]["export_arguments"]
        assert isinstance(args, list)
        assert len(args) == 3

@pytest.mark.asyncio
async def test_type2_protected_fields_unchanged():
    with patch(
        "modules.nlp.services.translation.translate_single_field",
        new=AsyncMock(return_value={"value": "mocked", "translated": True})
    ):
        result = await translate_dict(TYPE2_JSON)

    for target in ["FR", "ES", "AR"]:
        payload = result[target]["payload"]
        assert payload["logistics_and_commercial"]["contact_email"] == "sales@algerianpurenaturals.dz"
        assert payload["logistics_and_commercial"]["prix_export"] == "USD 8.50"
        assert payload["technical_and_compliance"]["applicable_norms"] == "EU Regulation 1169/2011, EU Organic Regulation 2018/848"

@pytest.mark.asyncio
async def test_type2_each_target_has_correct_envelope():
    with patch(
        "modules.nlp.services.translation.translate_single_field",
        new=AsyncMock(return_value={"value": "mocked", "translated": True})
    ):
        result = await translate_dict(TYPE2_JSON)

    for target in ["FR", "ES", "AR"]:
        assert result[target]["source_language"] == "EN"
        assert result[target]["target_language"] == target
        assert "payload" in result[target]


# =============================================================================
# GROUP 7: translate_raw_text
# =============================================================================

@pytest.mark.asyncio
async def test_raw_text_default_all_languages():
    with patch(
        "modules.nlp.services.translation.translate_single_field",
        new=AsyncMock(return_value={"value": "mocked", "translated": True})
    ):
        result = await translate_raw_text(REAL_OCR_TEXT)

    assert "raw_text" in result
    for lang in ["en", "ar", "fr", "es", "it", "de"]:
        assert lang in result["raw_text"]
        assert "value" in result["raw_text"][lang]
        assert "translated" in result["raw_text"][lang]

@pytest.mark.asyncio
async def test_raw_text_approach2_english_only():
    with patch(
        "modules.nlp.services.translation.translate_single_field",
        new=AsyncMock(return_value={"value": "mocked english", "translated": True})
    ):
        result = await translate_raw_text(REAL_OCR_TEXT, target_languages=["en"])

    assert "raw_text" in result
    assert "en" in result["raw_text"]
    assert len(result["raw_text"]) == 1
    for lang in ["ar", "fr", "es", "it", "de"]:
        assert lang not in result["raw_text"]

@pytest.mark.asyncio
async def test_raw_text_cleans_before_translating():
    calls = []

    async def mock_translate_field(text, target_lang_code, source_lang_code, field_type="product text"):
        calls.append(text)
        return {"value": "mocked", "translated": True}

    with patch(
        "modules.nlp.services.translation.translate_single_field",
        new=mock_translate_field
    ):
        await translate_raw_text(REAL_OCR_TEXT, target_languages=["en"])

    assert len(calls) == 1
    assert calls[0] != REAL_OCR_TEXT
    assert len(calls[0]) < len(REAL_OCR_TEXT)


# =============================================================================
# GROUP 8: edge cases
# =============================================================================

@pytest.mark.asyncio
async def test_translate_dict_missing_target_languages():
    bad_input = {
        "source_language": "EN",
        "payload": {
            "company_info": {"company_tagline": "test"}
        }
    }
    with pytest.raises(ValueError) as exc:
        await translate_dict(bad_input)
    assert "target_languages" in str(exc.value)

@pytest.mark.asyncio
async def test_translate_dict_empty_payload():
    empty_payload = {
        "source_language": "EN",
        "target_languages": ["FR"],
        "payload": {}
    }
    with patch(
        "modules.nlp.services.translation.translate_single_field",
        new=AsyncMock(return_value={"value": "mocked", "translated": True})
    ):
        result = await translate_dict(empty_payload)
    
    assert result == {} or "FR" in result

@pytest.mark.asyncio
async def test_translate_dict_missing_source_language():
    no_source = {
        "target_languages": ["FR"],
        "payload": {
            "company_info": {
                "company_tagline": "Test tagline"
            }
        }
    }
    with patch(
        "modules.nlp.services.translation.translate_single_field",
        new=AsyncMock(return_value={"value": "mocked", "translated": True})
    ):
        with patch(
            "modules.nlp.services.translation.detect_source_language",
            return_value="en"
        ):
            result = await translate_dict(no_source)
    
    assert "FR" in result


# =============================================================================
# GROUP 9: real product fixtures
# =============================================================================

@pytest.mark.asyncio
async def test_chocolate_json_structure():
    with patch(
        "modules.nlp.services.translation.translate_single_field",
        new=AsyncMock(return_value={"value": "mocked", "translated": True})
    ):
        result = await translate_dict(CHOCOLATE_JSON)

    assert "FR" in result
    assert "ES" in result
    assert "AR" in result
    assert len(result) == 3
    for target in ["FR", "ES", "AR"]:
        assert result[target]["source_language"] == "EN"
        assert result[target]["target_language"] == target
        payload = result[target]["payload"]
        assert "company_info" in payload
        assert "technical_and_compliance" in payload
        assert "ai_generated_content" in payload
        benefits = payload["ai_generated_content"]["buyer_benefits"]
        assert isinstance(benefits, list)
        assert len(benefits) == 3
        args = payload["ai_generated_content"]["export_arguments"]
        assert isinstance(args, list)
        assert len(args) == 3

@pytest.mark.asyncio
async def test_chocolate_json_protected_fields():
    with patch(
        "modules.nlp.services.translation.translate_single_field",
        new=AsyncMock(return_value={"value": "mocked", "translated": True})
    ):
        result = await translate_dict(CHOCOLATE_JSON)

    for target in ["FR", "ES", "AR"]:
        payload = result[target]["payload"]
        assert payload["technical_and_compliance"]["applicable_norms"] == "SENASA, USDA Organic, EU Organic, Kosher, Halal, Fairtrade FLO"
        assert payload["technical_and_compliance"]["quality_norms"] == "GMO-free, BSE/TSE-free, Gluten Free, Vegetarian and Vegan, Kosher, Halal, non-irradiated"

@pytest.mark.asyncio
async def test_saffron_json_structure():
    with patch(
        "modules.nlp.services.translation.translate_single_field",
        new=AsyncMock(return_value={"value": "mocked", "translated": True})
    ):
        result = await translate_dict(SAFFRON_JSON)

    assert "FR" in result
    assert "ES" in result
    assert "AR" in result
    assert len(result) == 3
    for target in ["FR", "ES", "AR"]:
        payload = result[target]["payload"]
        assert "company_info" in payload
        assert "technical_and_compliance" in payload
        assert "ai_generated_content" in payload
        benefits = payload["ai_generated_content"]["buyer_benefits"]
        assert isinstance(benefits, list)
        assert len(benefits) == 3

@pytest.mark.asyncio
async def test_saffron_json_protected_fields():
    with patch(
        "modules.nlp.services.translation.translate_single_field",
        new=AsyncMock(return_value={"value": "mocked", "translated": True})
    ):
        result = await translate_dict(SAFFRON_JSON)

    for target in ["FR", "ES", "AR"]:
        payload = result[target]["payload"]
        assert payload["technical_and_compliance"]["applicable_norms"] == "ISO 3632-2:2010, FSANZ Food Standards Code Standard 1.5.2"
