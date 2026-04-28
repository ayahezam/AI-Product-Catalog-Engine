"""
AI structuring module.
Sends OCR text + the original images to Gemini to fill in fields that
regex/rules could not extract.

ROOT CAUSE OF 401 UNAUTHENTICATED / ACCESS_TOKEN_TYPE_UNSUPPORTED
-----------------------------------------------------------------
genai.Client internally does:  self.api_key = api_key or env_api_key
If you pass api_key="" (empty string), that is falsy, so self.api_key
becomes None.  The library then falls through to Application Default
Credentials (ADC / OAuth) instead of API-key auth.  Google rejects the
OAuth attempt with 401 ACCESS_TOKEN_TYPE_UNSUPPORTED.

Fix: _make_client() only passes api_key when it is a non-empty string.
     If the key is missing we raise early with a clear error message.
     We also read the key lazily (at call time, not at module import time)
     so load_dotenv() in app.py is always guaranteed to have run first.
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


# ── lazy config helpers ───────────────────────────────────────────────────────

def _get_api_key() -> str:
    """
    Read GEMINI_API_KEY at call-time (lazy) so load_dotenv() in app.py has
    always fired before this is evaluated.
    Also accepts GOOGLE_API_KEY as a fallback (same var the library checks).
    """
    return (
        os.environ.get("GEMINI_API_KEY", "").strip()
        or os.environ.get("GOOGLE_API_KEY", "").strip()
    )


def _get_model() -> str:
    return os.environ.get("GEMINI_MODEL", "gemini-2.0-flash-lite").strip()


def _make_client() -> genai.Client:
    """
    Build a genai.Client that uses API-key auth.

    CRITICAL: Never call genai.Client(api_key="").
    An empty string is falsy — the library evaluates:
        self.api_key = api_key or env_api_key
    so "" becomes None, the library falls back to OAuth/ADC,
    and Google returns 401 ACCESS_TOKEN_TYPE_UNSUPPORTED.

    We validate here and raise a clear ValueError instead.
    """
    api_key = _get_api_key()
    if not api_key:
        raise ValueError(
            "GEMINI_API_KEY is not set or is empty. "
            "Add it to your .env file:  GEMINI_API_KEY=AIza..."
        )
    return genai.Client(api_key=api_key)


# ── image helper ──────────────────────────────────────────────────────────────

def _open_images(image_bytes_list: list[bytes] | None) -> list:
    """Convert raw bytes to PIL Images, silently skipping unreadable ones."""
    pil_images = []
    for img_bytes in (image_bytes_list or []):
        try:
            pil_images.append(PIL.Image.open(io.BytesIO(img_bytes)))
        except Exception as exc:
            logger.warning("Could not open image for Gemini vision: %s", exc)
    return pil_images


# ── main extraction call ──────────────────────────────────────────────────────

def extract_ai_fields(
    text: str,
    regex_fields: dict,
    rule_fields: dict,
    image_bytes_list: list[bytes] | None = None,
) -> dict:
    """
    Call Gemini (vision model) with the cleaned OCR text AND the original images.

    Returns a dict with keys:
        "_raw"   – full parsed JSON from Gemini
        "_flat"  – flat {dotted_key: {value, confidence, source}} for non-empty values
        "_error" – present only on failure
    """
    try:
        client = _make_client()
    except ValueError as exc:
        return {"_raw": {}, "_flat": {}, "_error": str(exc)}

    already_known = _build_already_known(regex_fields, rule_fields)
    schema_str    = json.dumps(_SCHEMA, indent=2)

    prompt = (
        "You are a product data extraction expert.\n"
        "You have been given one or more product label images AND OCR text.\n\n"
        "YOUR ONLY JOB: copy values that are EXPLICITLY AND LITERALLY VISIBLE "
        "in the image or OCR text. Do not infer, estimate, or assume anything.\n\n"
        "STRICT RULES — violating any rule is a critical error:\n"
        "1. Return ONLY valid JSON, no markdown, no explanation.\n"
        "2. Follow this exact schema:\n"
        f"{schema_str}\n\n"
        "3. A field must be \"\" unless the exact value is DIRECTLY READABLE in "
        "the image or OCR text. If you are not 100% certain you can read it: use \"\".\n"
        "4. NEVER guess, estimate, or use general product knowledge. "
        "Example: if no weight is printed on the label → net_weight must be \"\".\n"
        "5. Do not invent contact details, prices, or logistics figures.\n\n"
        f"Already extracted by other methods (for reference only):\n"
        f"{json.dumps(already_known, indent=2)}\n\n"
        f"OCR text:\n{text}\n\n"
        "Output ONLY the JSON object."
    )

    contents: list = [prompt] + _open_images(image_bytes_list)

    try:
        config   = types.GenerateContentConfig(temperature=0.0)
        response = client.models.generate_content(
            model=_get_model(),
            contents=contents,
            config=config,
        )

        raw_text = response.text.strip()
        raw_text = re.sub(r"^```(?:json)?\s*", "", raw_text)
        raw_text = re.sub(r"\s*```$", "", raw_text)

        parsed: dict = json.loads(raw_text)
        return {"_raw": parsed, "_flat": _flatten(parsed)}

    except json.JSONDecodeError as exc:
        logger.warning("Gemini returned invalid JSON: %s", exc)
        return {"_raw": {}, "_flat": {}, "_error": f"JSON parse error: {exc}"}
    except (ValueError, RuntimeError, OSError) as exc:
        logger.warning("AI structuring failed: %s", exc)
        return {"_raw": {}, "_flat": {}, "_error": str(exc)}
    except Exception as exc:          # noqa: BLE001
        logger.warning("AI structuring unexpected error: %s", exc)
        return {"_raw": {}, "_flat": {}, "_error": "AI structuring unavailable"}


# ── bulk auto-fill for missing fields ────────────────────────────────────────

def autofill_missing_fields(
    validated_result: dict,
    image_bytes_list: list[bytes] | None = None,
) -> dict:
    """
    Given the already-validated pipeline result, find every field whose value
    is empty/null and ask Gemini to fill them all in a single call.

    Returns { "dotted.key": suggested_value } — empty values are omitted.
    """
    try:
        client = _make_client()
    except ValueError as exc:
        logger.warning("autofill_missing_fields: %s", exc)
        return {}

    missing_fields = _collect_missing_fields(validated_result)
    if not missing_fields:
        return {}

    schema_str = json.dumps(_SCHEMA, indent=2)
    fields_str = "\n".join(f"- {f}" for f in missing_fields)

    prompt = (
        "You are a product data extraction expert.\n"
        "You have been given one or more product label images.\n\n"
        "YOUR ONLY JOB: read values that are EXPLICITLY PRINTED OR VISIBLE on "
        "the label for the fields listed below. This is extraction, not suggestion.\n\n"
        "STRICT RULES:\n"
        "1. Return ONLY valid JSON — no markdown, no explanation.\n"
        "2. Use dotted keys exactly as listed in the fields below.\n"
        "3. Only return a field if you can literally read its value in the image. "
        "If the value is not visible → omit the field entirely (do not return \"\").\n"
        "4. NEVER guess, infer, or use product category knowledge. "
        "No weight means no weight. No price means no price.\n"
        "5. Do not use any knowledge from outside the provided images.\n\n"
        f"Fields to extract (dotted notation):\n{fields_str}\n\n"
        f"Schema for field name reference:\n{schema_str}\n\n"
        "Return a flat JSON object like:\n"
        '{"general_info.product_name": "Couscous Fin", "technical_specs.net_weight": "500g"}\n\n'
        "If you cannot read ANY of the fields, return an empty object: {}\n\n"
        "Output ONLY the JSON object."
    )

    contents: list = [prompt] + _open_images(image_bytes_list)

    try:
        config   = types.GenerateContentConfig(temperature=0.1)
        response = client.models.generate_content(
            model=_get_model(),
            contents=contents,
            config=config,
        )

        raw_text = response.text.strip()
        raw_text = re.sub(r"^```(?:json)?\s*", "", raw_text)
        raw_text = re.sub(r"\s*```$", "", raw_text)

        suggestions: dict = json.loads(raw_text)
        return {k: v for k, v in suggestions.items() if v and v != ""}

    except json.JSONDecodeError as exc:
        logger.warning("autofill_missing_fields: invalid JSON from Gemini: %s", exc)
        return {}
    except Exception as exc:          # noqa: BLE001
        logger.warning("autofill_missing_fields: unexpected error: %s", exc)
        return {}


# ── suggest a single missing field ───────────────────────────────────────────

def suggest_missing_field(
    field: str,
    context: str,
    image_bytes_list: list[bytes] | None = None,
) -> str:
    """
    Ask Gemini to suggest a value for one specific missing field.

    Returns a plain string suggestion, or "Error: ..." on failure.
    """
    try:
        client = _make_client()
    except ValueError as exc:
        return f"Error: {exc}"

    prompt = (
        f"You are a product data extraction expert.\n"
        f"The user is asking for a suggestion for the field \"{field}\".\n\n"
        f"Product context: {context or '(none provided)'}\n\n"
        f"INSTRUCTIONS:\n"
        f"1. Look at the product images supplied (if any).\n"
        f"2. If the value for \"{field}\" is DIRECTLY READABLE in the images → return that exact value.\n"
        f"3. If it is NOT visible in the images but the context makes it reasonably "
        f"inferable (e.g. the label clearly shows a Algerian product and the field "
        f"is 'origin') → return the most likely value and prefix it with '~' "
        f"to indicate it is an estimate (e.g. '~Algeria').\n"
        f"4. If you cannot determine a value at all → reply with exactly: UNKNOWN\n\n"
        f"Reply with the value only — no explanation, no sentence."
    )

    contents: list = [prompt] + _open_images(image_bytes_list)

    try:
        config   = types.GenerateContentConfig(temperature=0.2)
        response = client.models.generate_content(
            model=_get_model(),
            contents=contents,
            config=config,
        )
        return response.text.strip()
    except Exception as exc:          # noqa: BLE001
        logger.warning("Field suggestion failed: %s", exc)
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
    """Return dotted keys for every field whose value is empty/None/[]."""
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
        if section.startswith("_") or not isinstance(fields, dict):
            continue
        for key, val in fields.items():
            if _is_empty(val):
                missing.append(f"{section}.{key}")

    return missing