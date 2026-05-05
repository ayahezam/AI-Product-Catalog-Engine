import asyncio
import json
import re
import sys
import unicodedata
from dotenv import load_dotenv

load_dotenv()
sys.stdout.reconfigure(encoding="utf-8")

from modules.nlp.services.translation import (
    translate_dict,
    call_mistral,
    call_groq,
    call_google_translate,
    render_translation_prompt,
    protect_tokens,
    restore_tokens,
    PROTECTED_BRANDS,
    PROTECTED_CERTS,
)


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


def compute_preservation_rate(
    source: str,
    translated: str
) -> float:
    """
    Check what percentage of protected tokens
    (brands, certs, measurements) survived
    translation intact.

    Returns float 0.0 to 1.0.
    Returns 1.0 if no protected tokens in source.
    """
    protected_text, token_map = protect_tokens(source)
    if not token_map:
        return 1.0

    survived = sum(
        1 for original in token_map.values()
        if original in translated
    )
    return survived / len(token_map)


def compute_length_ratio(
    source: str,
    translated: str
) -> float:
    """
    Translated character count divided by
    source character count.

    Expected ranges per language:
      ar: 0.8 - 1.6  (Arabic script is compact
                       but vowel markers add length)
      fr: 1.0 - 1.4  (French tends to be longer)
      es: 1.0 - 1.3  (Similar to French)
      de: 0.9 - 1.3  (German compounds compress)
      it: 1.0 - 1.3
      en: 0.9 - 1.1  (baseline)

    Returns the raw ratio. Caller checks range.
    """
    if not source.strip():
        return 1.0
    return len(translated) / len(source)


EXPECTED_LENGTH_RANGES = {
    "ar": (0.6, 1.8),
    "fr": (0.9, 1.5),
    "es": (0.9, 1.4),
    "de": (0.8, 1.4),
    "it": (0.9, 1.4),
    "en": (0.8, 1.2),
}


def length_ratio_ok(ratio: float, lang: str) -> bool:
    low, high = EXPECTED_LENGTH_RANGES.get(
        lang, (0.5, 2.0)
    )
    return low <= ratio <= high


def compute_script_score(
    translated: str,
    target_lang: str
) -> float:
    """
    For Arabic: ratio of Arabic Unicode characters
    in output. Score 1.0 means fully Arabic script.

    For other languages: always returns 1.0
    (Latin script correctness not checked here).

    Returns float 0.0 to 1.0.
    """
    if target_lang != "ar":
        return 1.0

    if not translated.strip():
        return 0.0

    arabic_chars = sum(
        1 for c in translated
        if "\u0600" <= c <= "\u06ff"
    )
    total_chars = sum(
        1 for c in translated if not c.isspace()
    )
    if total_chars == 0:
        return 0.0
    return arabic_chars / total_chars


def compute_list_integrity(
    source_list: list,
    translated_list: list
) -> float:
    """
    Check that a translated list has the same
    number of items as the source list, and that
    each item is a non-empty string.

    Returns 1.0 if counts match and all items
    are non-empty. Returns 0.0 otherwise.
    """
    if not isinstance(translated_list, list):
        return 0.0
    if len(translated_list) != len(source_list):
        return 0.0
    if not all(
        isinstance(item, str) and item.strip()
        for item in translated_list
    ):
        return 0.0
    return 1.0


async def compute_back_translation_score(
    original_en: str,
    translated: str,
    target_lang: str
) -> float:
    """
    Translate the translated text back to English
    using Google Translate (consistent baseline),
    then compute token overlap with original.

    Uses Jaccard similarity on word sets:
      score = |A ∩ B| / |A ∪ B|

    Score of 1.0 = identical word sets.
    Score of 0.0 = no overlap at all.
    Typical good translation: 0.3 - 0.7
    (exact wording rarely survives round-trip)

    Returns float 0.0 to 1.0.
    Skip and return None if source is very short
    (under 8 words) — not meaningful to measure.
    """
    words = original_en.split()
    if len(words) < 8:
        return None

    try:
        back = await call_google_translate(
            translated,
            "en",
            target_lang,
            is_fallback=False,
        )

        def tokenize(text):
            return set(
                re.sub(r"[^a-z0-9]", " ",
                       text.lower()).split()
            )

        set_a = tokenize(original_en)
        set_b = tokenize(back)

        if not set_a or not set_b:
            return None

        intersection = set_a & set_b
        union = set_a | set_b
        return len(intersection) / len(union)

    except Exception as e:
        print(f"    Back-translation failed: {e}")
        return None


EVAL_FIELDS = {
    "company_tagline": {
        "chocolate": "Custom chocolate products made from Peruvian cacao",
        "saffron": "Premium single-origin saffron from Iran"
    },
    "commercial_description": {
        "chocolate": (
            "Premium 70% dark chocolate crafted from a blend of "
            "Trinitario, CCN51, and Criollo cacao beans sourced from "
            "certified organic farms in the San Martin region of Peru. "
            "Available in bulk blocks, wafers, and chips for food "
            "manufacturing and confectionery applications."
        ),
        "saffron": (
            "Single-origin Iranian saffron powder, packaged in "
            "hermetically sealed multilayer envelopes under Italian "
            "quality assurance standards. 100 percent pure saffron "
            "with no additives, colours, or flavours."
        )
    },
    "esg_statement": {
        "chocolate": (
            "OrganicCrops is committed to sustainable cacao sourcing "
            "from organic farms in the Peruvian Amazon, supporting "
            "biodiversity and applying Fairtrade principles across "
            "its supply chain."
        ),
        "saffron": (
            "Aromatica sources saffron directly from traditional "
            "Iranian farming regions, supporting smallholder spice "
            "producers through stable long-term procurement."
        )
    },
    "storage_conditions": {
        "chocolate": (
            "Store in a temperature and humidity controlled "
            "environment, away from sunlight and heat sources. "
            "Storage temperature 18-25 degrees Celsius, "
            "humidity 50-65 percent."
        ),
        "saffron": (
            "Keep in a dry and cool place. Protect from direct "
            "sunlight. Room temperature storage."
        )
    }
}

EVAL_TARGETS = ["fr", "es", "ar"]

APIS = {
    "mistral": call_mistral,
    "groq": call_groq,
    "google": lambda s, u: call_google_translate(
        u.split("Text:")[-1].strip()
        if "Text:" in u else u,
        "fr",
        "en",
        is_fallback=False,
    )
}


async def evaluate_single_field(
    api_name: str,
    api_fn,
    field_name: str,
    product_name: str,
    source_text: str,
    target_lang: str
) -> dict:
    """
    Run one translation and compute all 5 metrics.
    Returns a result dict.
    """
    try:
        if api_name == "google":
            translated = await call_google_translate(
                source_text,
                target_lang,
                "en",
                is_fallback=False,
            )
        else:
            system_p, user_p = render_translation_prompt(
                source_text, target_lang, field_name
            )
            translated = await api_fn(system_p, user_p)

        pres = compute_preservation_rate(
            source_text, translated
        )
        ratio = compute_length_ratio(
            source_text, translated
        )
        ratio_ok = length_ratio_ok(ratio, target_lang)
        script = compute_script_score(
            translated, target_lang
        )
        back = await compute_back_translation_score(
            source_text, translated, target_lang
        )

        return {
            "api": api_name,
            "field": field_name,
            "product": product_name,
            "target": target_lang,
            "translated": translated[:80] + "..."
                          if len(translated) > 80
                          else translated,
            "preservation": pres,
            "length_ratio": round(ratio, 2),
            "length_ok": ratio_ok,
            "script_score": script,
            "back_translation": back,
            "error": None
        }

    except Exception as e:
        return {
            "api": api_name,
            "field": field_name,
            "product": product_name,
            "target": target_lang,
            "translated": "",
            "preservation": 0.0,
            "length_ratio": 0.0,
            "length_ok": False,
            "script_score": 0.0,
            "back_translation": None,
            "error": str(e)
        }


async def run_evaluation():
    """
    Run full evaluation and print results table.
    """
    print("\n" + "=" * 70)
    print("TRANSLATION QUALITY EVALUATION")
    print("=" * 70)

    print("Checking API availability...")
    try:
        test = await call_mistral(
            "You are a translator.",
            "Translate 'hello' to French. Return only the translation.",
        )
        print(f"Mistral OK: {test}")
    except Exception as e:
        print(f"Mistral FAILED: {e}")

    try:
        test = await call_groq(
            "You are a translator.",
            "Translate 'hello' to French. Return only the translation.",
        )
        print(f"Groq OK: {test}")
    except Exception as e:
        print(f"Groq FAILED: {e}")

    all_results = []

    for field_name, products in EVAL_FIELDS.items():
        for product_name, source_text in products.items():
            for target_lang in EVAL_TARGETS:
                print(
                    f"\nEvaluating: {field_name} | "
                    f"{product_name} | {target_lang.upper()}"
                )
                for api_name, api_fn in APIS.items():
                    print(f"  -> {api_name}...", end=" ",
                          flush=True)
                    result = await evaluate_single_field(
                        api_name, api_fn,
                        field_name, product_name,
                        source_text, target_lang
                    )
                    all_results.append(result)
                    if result["error"]:
                        print(f"FAILED: {result['error'][:50]}")
                    else:
                        print(
                            f"pres={result['preservation']:.2f} "
                            f"ratio={result['length_ratio']} "
                            f"script={result['script_score']:.2f} "
                            f"back={result['back_translation']}"
                        )

    print("\n" + "=" * 70)
    print("SUMMARY — Average scores per API")
    print("=" * 70)
    print(
        f"{'API':<12} {'Preservation':>14} "
        f"{'Length OK%':>11} {'Script(AR)':>11} "
        f"{'Back-Trans':>11} {'Errors':>7}"
    )
    print("-" * 70)

    for api_name in APIS.keys():
        api_results = [
            r for r in all_results
            if r["api"] == api_name
        ]
        if not api_results:
            continue

        valid = [r for r in api_results
                 if r["error"] is None]
        errors = len(api_results) - len(valid)

        avg_pres = (
            sum(r["preservation"] for r in valid)
            / len(valid) if valid else 0
        )
        pct_length_ok = (
            sum(1 for r in valid if r["length_ok"])
            / len(valid) * 100 if valid else 0
        )
        ar_results = [
            r for r in valid if r["target"] == "ar"
        ]
        avg_script = (
            sum(r["script_score"] for r in ar_results)
            / len(ar_results) if ar_results else 0
        )
        back_results = [
            r for r in valid
            if r["back_translation"] is not None
        ]
        avg_back = (
            sum(r["back_translation"]
                for r in back_results)
            / len(back_results)
            if back_results else 0
        )

        print(
            f"{api_name:<12} {avg_pres:>14.2f} "
            f"{pct_length_ok:>10.1f}% "
            f"{avg_script:>11.2f} "
            f"{avg_back:>11.3f} "
            f"{errors:>7}"
        )

    print("\n" + "=" * 70)
    print("DETAILED RESULTS — Arabic fields only")
    print("=" * 70)
    ar_results = [
        r for r in all_results
        if r["target"] == "ar" and not r["error"]
    ]
    for r in ar_results:
        print(
            f"\n[{r['api'].upper()}] "
            f"{r['field']} / {r['product']}"
        )
        print(f"  Translation: {r['translated']}")
        print(
            f"  Script score: {r['script_score']:.2f} | "
            f"Preservation: {r['preservation']:.2f} | "
            f"Back-trans: {r['back_translation']}"
        )

    with open(
        "tests/evaluation_results.json", "w",
        encoding="utf-8"
    ) as f:
        json.dump(all_results, f, ensure_ascii=False,
                  indent=2)
    print(
        "\nFull results saved to "
        "tests/evaluation_results.json"
    )


if __name__ == "__main__":
    asyncio.run(run_evaluation())
