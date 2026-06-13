"""
AI structuring module.
Sends OCR text + the original images to Gemini to fill in fields that
regex/rules could not extract.
"""
import io
import json
import logging
import os
import re

import PIL.Image
from google import genai
from google.genai import types

logger = logging.getLogger(__name__)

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


def _get_api_key() -> str:
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    return key


def _get_model() -> str:
    return os.environ.get("GEMINI_MODEL", "gemini-2.0-flash-lite").strip()


def _make_client() -> genai.Client:
    key = _get_api_key()
    if not key:
        raise ValueError(
            "GEMINI_API_KEY is empty at call time."
        )
    return genai.Client(api_key=key)


def _open_images(image_bytes_list: list[bytes] | None) -> list:
    pil_images = []
    for img_bytes in (image_bytes_list or []):
        try:
            pil_images.append(PIL.Image.open(io.BytesIO(img_bytes)))
        except Exception as exc:
            logger.warning("[gemini] Could not open image: %s", exc)
    return pil_images


def extract_ai_fields(
    text: str,
    regex_fields: dict,
    rule_fields: dict,
    image_bytes_list: list[bytes] | None = None,
) -> dict:
    try:
        client = _make_client()
    except ValueError as exc:
        logger.error("[gemini] extract_ai_fields blocked: %s", exc)
        return {"_raw": {}, "_flat": {}, "_error": str(exc)}

    already_known = _build_already_known(regex_fields, rule_fields)
    schema_str    = json.dumps(_SCHEMA, indent=2)

    prompt = (
        "You are a product data extraction expert.\n"
        "You have been given product label images and OCR text.\n\n"
        "Extract values that are clearly visible on the label image.\n"
        "The OCR text is imperfect — trust the image over the OCR.\n\n"
        "RULES:\n"
        "1. Return ONLY valid JSON, no markdown, no explanation.\n"
        "2. Follow this exact schema:\n"
        f"{schema_str}\n\n"
        "3. If a value is clearly printed on the label, extract it "
        "even if the OCR text is garbled.\n"
        "4. Only leave a field \"\" if the value truly isn't on the label.\n"
        "5. hs_code must look like \"1806.90\" or \"1902.20.00\" (digit-dot-digit). Temps like \"18\u00b0C\" are NOT hs_codes.\n"
        "6. origin should be a country name visible on the label.\n"
        "7. For product_name: use the most prominent product name on the label. DO NOT put an HS code here.\n"
        "8. For brand: use the brand/company name shown on the label.\n"
        "9. For weight fields (net_weight, gross_weight, etc): DO NOT put brand names, and DO NOT put storage conditions (like 'Store in a cool place') here. Only numbers with units (e.g., '500g').\n"
        "10. For storage_conditions: look for phrases like 'Store in...', 'Keep dry...', '18°C'. DO NOT put weights here.\n\n"
        f"Already extracted (for reference):\n{json.dumps(already_known, indent=2)}\n\n"
        f"OCR text:\n{text}\n\n"
        "Output ONLY the JSON object."
    )

    contents: list = [prompt] + _open_images(image_bytes_list)

    try:
        config   = types.GenerateContentConfig(temperature=0.0)
        response = client.models.generate_content(
            model=_get_model(), contents=contents, config=config,
        )
        raw_text = re.sub(r"^```(?:json)?\s*", "", response.text.strip())
        raw_text = re.sub(r"\s*```$", "", raw_text)
        parsed: dict = json.loads(raw_text)
        return {"_raw": parsed, "_flat": _flatten(parsed)}

    except json.JSONDecodeError as exc:
        logger.warning("[gemini] Invalid JSON from Gemini: %s", exc)
        return {"_raw": {}, "_flat": {}, "_error": f"JSON parse error: {exc}"}
    except Exception as exc:
        logger.warning("[gemini] extract_ai_fields failed: %s", exc)
        return {"_raw": {}, "_flat": {}, "_error": str(exc)}


def autofill_missing_fields(
    validated_result: dict,
    image_bytes_list: list[bytes] | None = None,
) -> dict:
    try:
        client = _make_client()
    except ValueError as exc:
        logger.warning("[gemini] autofill blocked: %s", exc)
        return {}

    missing_fields = _collect_missing_fields(validated_result)

    if not missing_fields:
        return {}

    schema_str = json.dumps(_SCHEMA, indent=2)
    fields_str = "\n".join(f"- {f}" for f in missing_fields)

    prompt = (
        "You are a product data extraction expert.\n"
        "You have been given one or more product label images.\n\n"
        "YOUR ONLY JOB: read values that are EXPLICITLY PRINTED on the label "
        "for the fields listed below. This is extraction, not suggestion.\n\n"
        "STRICT RULES:\n"
        "1. Return ONLY valid JSON \u2014 no markdown, no explanation.\n"
        "2. Use dotted keys exactly as listed.\n"
        "3. Only return a field if you can literally read it in the image. "
        "If not visible \u2192 omit it entirely.\n"
        "4. NEVER guess or infer. No weight on label = no weight in output.\n\n"
        f"Fields to extract:\n{fields_str}\n\n"
        f"Schema reference:\n{schema_str}\n\n"
        'Return flat JSON like: {"general_info.brand": "Rania"}\n'
        "If nothing is readable, return: {}\n\n"
        "Output ONLY the JSON object."
    )

    contents: list = [prompt] + _open_images(image_bytes_list)

    try:
        config   = types.GenerateContentConfig(temperature=0.0)
        response = client.models.generate_content(
            model=_get_model(), contents=contents, config=config,
        )
        raw_text = re.sub(r"^```(?:json)?\s*", "", response.text.strip())
        raw_text = re.sub(r"\s*```$", "", raw_text)
        suggestions: dict = json.loads(raw_text)
        result = {k: v for k, v in suggestions.items() if v and v != ""}
        return result

    except json.JSONDecodeError as exc:
        logger.warning("[gemini] autofill invalid JSON: %s", exc)
        return {}
    except Exception as exc:
        logger.warning("[gemini] autofill failed: %s", exc)
        return {}


def suggest_missing_field(
    field: str,
    context: str,
    image_bytes_list: list[bytes] | None = None,
) -> str:
    try:
        client = _make_client()
    except ValueError as exc:
        return f"Error: {exc}"

    prompt = (
        f"You are a product data extraction expert.\n"
        f"The user wants a value for the field \"{field}\".\n\n"
        f"Product context: {context or '(none provided)'}\n\n"
        f"INSTRUCTIONS:\n"
        f"1. Look at the product images (if any).\n"
        f"2. If the value is DIRECTLY READABLE in the images \u2192 return it exactly.\n"
        f"3. If not visible but reasonably inferable from context \u2192 prefix with '~' "
        f"(e.g. '~Algeria') to mark it as an estimate.\n"
        f"4. If you cannot determine it at all \u2192 reply with exactly: UNKNOWN\n\n"
        f"Reply with the value only \u2014 no explanation."
    )

    contents: list = [prompt] + _open_images(image_bytes_list)

    try:
        config   = types.GenerateContentConfig(temperature=0.2)
        response = client.models.generate_content(
            model=_get_model(), contents=contents, config=config,
        )
        return response.text.strip()
    except Exception as exc:
        logger.warning("[gemini] suggest failed: %s", exc)
        return f"Error: {exc}"


# ── helpers ───────────────────────────────────────────────────────────────────

def _build_already_known(regex_fields: dict, rule_fields: dict) -> dict:
    known: dict[str, str] = {}
    for k, v in {**regex_fields, **rule_fields}.items():
        known[k] = str(v.get("value", ""))
    return known


def _flatten(parsed: dict) -> dict:
    flat: dict[str, dict] = {}
    for section, fields in parsed.items():
        if not isinstance(fields, dict):
            continue
        for key, value in fields.items():
            if value and value != [] and value != "":
                flat[f"{section}.{key}"] = {
                    "value":      value,
                    "confidence": 0.70,
                    "source":     "ai",
                }
    return flat


def _collect_missing_fields(validated_result: dict) -> list[str]:
    missing: list[str] = []

    def _is_empty(v) -> bool:
        if v is None:
            return True
        if isinstance(v, str):
            return v.strip() == ""
        if isinstance(v, list):
            return len(v) == 0
        if isinstance(v, dict):
            return _is_empty(v.get("value"))
        return False

    for section, fields in validated_result.items():
        if section.startswith("_") or section == "metadata" or not isinstance(fields, dict):
            continue
        for key, val in fields.items():
            if _is_empty(val):
                missing.append(f"{section}.{key}")

    return missing
