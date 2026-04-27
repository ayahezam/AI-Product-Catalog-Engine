"""
AI structuring module.
Sends OCR text to Gemini and forces a strict JSON response that
fills in the fields that regex/rules could not extract.
"""
import json
import logging
import os
import re

from google import genai
from google.genai import types

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-1.5-flash")

logger = logging.getLogger(__name__)

# Schema skeleton sent to Gemini so it always returns the correct shape.
_SCHEMA = {
    "general_info": {
        "product_name": "",
        "brand": "",
        "origin": "",
        "hs_code": "",
        "certifications": [],
    },
    "technical_specs": {
        "ingredients": "",
        "net_weight": "",
        "dimensions": "",
        "storage_conditions": "",
    },
    "logistics": {
        "packaging": "",
        "units_per_carton": "",
        "units_per_pallet": "",
    },
    "pricing": {
        "price": "",
        "currency": "",
        "incoterms": "",
        "MOQ": "",
    },
    "contacts": {
        "email": "",
    },
}


def extract_ai_fields(text: str, regex_fields: dict, rule_fields: dict) -> dict:
    """
    Call Gemini with the cleaned OCR text.
    Returns:
      {
        "_raw":  <full parsed JSON from Gemini>,
        "_flat": <flat dict of dotted-key → {value, confidence, source}>
      }
    On API / parse error the "_error" key is added and _raw/_flat are empty.
    """
    if not GEMINI_API_KEY:
        return {"_raw": {}, "_flat": {}, "_error": "GEMINI_API_KEY not configured"}

    already_known = _build_already_known(regex_fields, rule_fields)
    schema_str = json.dumps(_SCHEMA, indent=2)

    prompt = (
        "You are a product data extraction expert.\n"
        "Extract structured information from the product label text below.\n\n"
        "RULES:\n"
        "- Return ONLY valid JSON — no markdown, no explanation, no extra text.\n"
        "- Follow this exact schema:\n"
        f"{schema_str}\n\n"
        "- Use empty string \"\" for fields you cannot find.\n"
        "- Do NOT invent or guess values.\n\n"
        f"Already extracted (skip these):\n{json.dumps(already_known, indent=2)}\n\n"
        f"Product label text:\n{text}\n\n"
        "Output ONLY the JSON object."
    )

    try:
        client = genai.Client(api_key=GEMINI_API_KEY)
        config = types.GenerateContentConfig(temperature=0.0)
        response = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=[prompt],
            config=config,
        )

        raw_text = response.text.strip()
        # Strip markdown code fences if Gemini wraps output anyway
        raw_text = re.sub(r"^```(?:json)?\s*", "", raw_text)
        raw_text = re.sub(r"\s*```$", "", raw_text)

        parsed: dict = json.loads(raw_text)
        flat = _flatten(parsed)
        return {"_raw": parsed, "_flat": flat}

    except json.JSONDecodeError as exc:
        logger.warning("Gemini returned invalid JSON: %s", exc)
        return {"_raw": {}, "_flat": {}, "_error": f"JSON parse error: {exc}"}
    except (ValueError, RuntimeError, OSError) as exc:
        logger.warning("AI structuring failed: %s", exc)
        return {"_raw": {}, "_flat": {}, "_error": str(exc)}
    except Exception as exc:  # noqa: BLE001 — catch-all for unexpected API errors
        logger.warning("AI structuring unexpected error: %s", exc)
        return {"_raw": {}, "_flat": {}, "_error": "AI structuring unavailable"}


# ── helpers ───────────────────────────────────────────────────────────────────

def _build_already_known(regex_fields: dict, rule_fields: dict) -> dict:
    """Build a human-readable summary of what we already have."""
    known: dict[str, str] = {}
    for k, v in {**regex_fields, **rule_fields}.items():
        known[k] = str(v.get("value", ""))
    return known


def _flatten(parsed: dict) -> dict:
    """
    Convert nested {section: {key: value}} into
    flat {"section.key": {value, confidence, source}} — only for non-empty values.
    """
    flat: dict[str, dict] = {}
    for section, fields in parsed.items():
        if not isinstance(fields, dict):
            continue
        for key, value in fields.items():
            if value and value != [] and value != "":
                flat[f"{section}.{key}"] = {
                    "value": value,
                    "confidence": 0.70,
                    "source": "ai",
                }
    return flat
