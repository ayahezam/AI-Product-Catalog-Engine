"""
AI enrichment module.
Two responsibilities:
  1. enrich_fields()   — generate description, key_features, marketing text.
  2. suggest_field()   — suggest a value for a single missing field.
All outputs are marked as ai_generated.
"""
import json
import logging
import os
import re

from google import genai
from google.genai import types

# !! DO NOT read os.getenv() at module level — values get frozen at import time.
# All env reads happen inside functions (lazy), after the app has loaded dotenv.

def _get_api_key() -> str:
    key = os.environ.get("GEMINI_OCR_API_KEY", "").strip()
    if not key:
        key = os.environ.get("GEMINI_API_KEY", "").strip()
    return key

def _get_model() -> str:
    return os.environ.get("GEMINI_OCR_MODEL", "gemini-2.0-flash-lite").strip()

logger = logging.getLogger(__name__)

# Per-field prompt templates used by suggest_field()
_SUGGEST_PROMPTS: dict[str, str] = {
    "pricing.MOQ": (
        "Suggest a typical minimum order quantity (MOQ) for exporting this product: {context}. "
        "Reply with just the value, e.g. '500 units'."
    ),
    "pricing.incoterms": (
        "Suggest the most appropriate Incoterms for exporting this product: {context}. "
        "Reply with a single Incoterm, e.g. 'FOB'."
    ),
    "pricing.price": (
        "Suggest a typical export price range for this product: {context}. "
        "Reply with just the price range, e.g. '$1.20–$1.50 / unit'."
    ),
    "pricing.currency": (
        "What currency is typically used to export this product: {context}? "
        "Reply with the ISO currency code only, e.g. 'USD'."
    ),
    "logistics.packaging": (
        "Suggest typical export packaging for this product: {context}. Reply in one short sentence."
    ),
    "logistics.units_per_carton": (
        "Suggest typical units per carton for this product: {context}. Reply with a number only."
    ),
    "logistics.units_per_pallet": (
        "Suggest typical cartons per pallet for this product: {context}. Reply with a number only."
    ),
    "technical_specs.storage_conditions": (
        "Suggest typical storage conditions for this product: {context}. Reply in one short sentence."
    ),
}

_DEFAULT_PROMPT = (
    "Suggest a typical value for the field '{field}' for this product: {context}. "
    "Reply with just the suggested value."
)


def enrich_fields(product_data: dict) -> dict:
    """
    Generate description, key_features, and marketing text via Gemini.
    Adds/overwrites the 'description' section and marks ai_generated=True.
    Returns the updated product_data dict.
    """
    api_key = _get_api_key()
    if not api_key:
        return product_data

    # Try various common keys for product name and ingredients
    general = product_data.get("general_info", {})
    tech = product_data.get("technical_specs", {})
    
    name = general.get("product_name") or product_data.get("product_name") or "product"
    brand = general.get("brand") or product_data.get("brand") or ""
    ingredients = (
        tech.get("ingredients") or 
        tech.get("composition") or 
        product_data.get("composition") or 
        product_data.get("ingredients") or 
        ""
    )
    origin = general.get("origin") or general.get("country_of_origin") or ""

    prompt = (
        "You are a product marketing expert.\n"
        "Generate enrichment content for the product described below.\n"
        "Return ONLY valid JSON — no markdown, no explanation.\n\n"
        f"Product name: {name}\n"
        f"Origin: {origin}\n"
        f"Ingredients / composition: {ingredients}\n\n"
        "Return exactly this JSON structure:\n"
        "{\n"
        '  "text": "<3-5 sentence product description>",\n'
        '  "key_features": ["<feature 1>", "<feature 2>", "<feature 3>"],\n'
        '  "marketing": "<one compelling marketing tagline>"\n'
        "}\n\n"
        "Output ONLY the JSON object."
    )

    try:
        client = genai.Client(api_key=api_key)
        config = types.GenerateContentConfig(temperature=0.70)
        response = client.models.generate_content(
            model=_get_model(),
            contents=[prompt],
            config=config,
        )

        raw = response.text.strip()
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
        enrichment: dict = json.loads(raw)

        product_data["description"] = {
            "text": enrichment.get("text", ""),
            "key_features": enrichment.get("key_features", []),
            "marketing": enrichment.get("marketing", ""),
            "ai_generated": True,
        }
    except Exception as exc:  # noqa: BLE001
        # Enrichment is optional — log but don't raise
        logger.warning("AI enrichment failed: %s", exc)

    return product_data


def suggest_field(field: str, context: str) -> str:
    """
    Return a short AI-generated suggestion for a single missing field.
    *field* is a dotted key, e.g. 'pricing.MOQ'.
    *context* is a brief description of the product.
    """
    api_key = _get_api_key()
    if not api_key:
        return "AI suggestions unavailable — GEMINI_OCR_API_KEY not configured."

    template = _SUGGEST_PROMPTS.get(field, _DEFAULT_PROMPT)
    prompt = template.format(field=field, context=context)

    try:
        client = genai.Client(api_key=api_key)
        config = types.GenerateContentConfig(temperature=0.50)
        response = client.models.generate_content(
            model=_get_model(),
            contents=[prompt],
            config=config,
        )
        return response.text.strip()
    except Exception as exc:  # noqa: BLE001
        return f"Suggestion unavailable: {exc}"
