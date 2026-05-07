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

# !! DO NOT read os.getenv() at module level — values get frozen at import time.
# All env reads happen inside functions (lazy), after load_dotenv() has run.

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


# ── lazy key/client helpers ───────────────────────────────────────────────────

def _get_api_key() -> str:
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    logger.info(
        "[gemini] key at call-time: %s (len=%d)",
        (key[:8] + "...") if len(key) >= 8 else repr(key),
        len(key),
    )
    return key


def _get_model() -> str:
    return os.environ.get("GEMINI_MODEL", "gemini-2.0-flash-lite").strip()


def _make_client() -> genai.Client:
    """
    Never call genai.Client(api_key="").
    Empty string is falsy → library sets api_key=None → falls back to OAuth →
    Google returns 401 ACCESS_TOKEN_TYPE_UNSUPPORTED.
    We catch that here with a clear error instead.
    """
    key = _get_api_key()
    if not key:
        raise ValueError(
            "GEMINI_API_KEY is empty at call time. "
            "Check your .env file and ensure no shell export overrides it "
            "(run: unset GEMINI_API_KEY, then restart Flask)."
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


# ── main extraction ───────────────────────────────────────────────────────────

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
        "You have been given one or more product label images AND OCR text.\n\n"
        "YOUR ONLY JOB: copy values that are EXPLICITLY AND LITERALLY VISIBLE "
        "in the image or OCR text. Do not infer, estimate, or assume anything.\n\n"
        "STRICT RULES:\n"
        "1. Return ONLY valid JSON, no markdown, no explanation.\n"
        "2. Follow this exact schema:\n"
        f"{schema_str}\n\n"
        "3. A field must be \"\" unless the exact value is DIRECTLY READABLE "
        "in the image or OCR text. If not 100% certain: use \"\".\n"
        "4. NEVER guess or use general product knowledge. "
        "No weight on label → net_weight must be \"\".\n"
        "5. Do not invent contact details, prices, or logistics figures.\n\n"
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


# ── bulk auto-fill ────────────────────────────────────────────────────────────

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
    logger.info(f"[DEBUG] autofill_missing_fields called with {len(missing_fields)} missing fields: {missing_fields}")
    
    if not missing_fields:
        logger.info("[DEBUG] No missing fields detected, returning empty dict")
        return {}

    schema_str = json.dumps(_SCHEMA, indent=2)
    fields_str = "\n".join(f"- {f}" for f in missing_fields)

    prompt = (
        "You are a product data extraction expert.\n"
        "You have been given one or more product label images.\n\n"
        "YOUR ONLY JOB: read values that are EXPLICITLY PRINTED on the label "
        "for the fields listed below. This is extraction, not suggestion.\n\n"
        "STRICT RULES:\n"
        "1. Return ONLY valid JSON — no markdown, no explanation.\n"
        "2. Use dotted keys exactly as listed.\n"
        "3. Only return a field if you can literally read it in the image. "
        "If not visible → omit it entirely.\n"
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
        logger.info(f"[DEBUG] autofill_missing_fields returning {len(result)} suggestions: {result}")
        return result

    except json.JSONDecodeError as exc:
        logger.warning("[gemini] autofill invalid JSON: %s", exc)
        return {}
    except Exception as exc:
        logger.warning("[gemini] autofill failed: %s", exc)
        return {}


# ── single field suggest (user-triggered) ────────────────────────────────────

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
        f"2. If the value is DIRECTLY READABLE in the images → return it exactly.\n"
        f"3. If not visible but reasonably inferable from context → prefix with '~' "
        f"(e.g. '~Algeria') to mark it as an estimate.\n"
        f"4. If you cannot determine it at all → reply with exactly: UNKNOWN\n\n"
        f"Reply with the value only — no explanation."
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
        # Skip metadata section and any section starting with "_"
        if section.startswith("_") or section == "metadata" or not isinstance(fields, dict):
            continue
        for key, val in fields.items():
            if _is_empty(val):
                missing.append(f"{section}.{key}")

    logger.info(f"[DEBUG] Missing fields detected: {missing}")
    return missing