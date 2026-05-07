import asyncio
import logging
import hashlib
import fnmatch
import re
import os
import httpx
from jinja2 import Environment, FileSystemLoader
from langdetect import detect, LangDetectException
from config import (
    MISTRAL_API_KEY,
    USE_PAID_API,
    PAID_API_KEY,
    PAID_API_PROVIDER,
    GEMINI_API_KEY,
    GROQ_API_KEY
)

logger = logging.getLogger(__name__)

# SECTION 2 — Constants
TARGET_LANGUAGES = {
    "en": "English", 
    "ar": "Arabic", 
    "fr": "French", 
    "es": "Spanish", 
    "it": "Italian", 
    "de": "German"
}

LANGUAGE_INSTRUCTIONS = {
    "ar": "Use Modern Standard Arabic (فصحى). RTL compatible. Translate meaning, do not transliterate.",
    "fr": "Formal register. Correct grammatical gender. Do not anglicize.",
    "es": "Neutral Latin American Spanish. No regional slang.",
    "it": "Formal Italian. Preserve brand names exactly.",
    "de": "Formal register. Standard compound noun conventions.",
    "en": ""
}

PASSTHROUGH_KEY_PATTERNS = [
    # Price and commercial sensitive fields
    "prix_*", "*price*", "*fournisseur*",
    "*contact*", "*email*", "*phone*",
    "*website*", "*lot*", "*batch*",
    "*sku*", "*reference*",
    # JSON control fields — never translate these
    "source_language", "target_languages",
    "target_language",
    # Technical/regulatory fields — contain codes and norm numbers that must not change
    "applicable_norms", "quality_norms",
    "hs_code", "*_code"
]

FIELD_TYPE_MAP = {
    # Product descriptions
    "product_name": "product name",
    "commercial_description": "commercial product description",
    "description": "product description",
    "buyer_benefits": "buyer benefit statement",
    "export_arguments": "export argument",
    "esg_statement": "ESG statement",
    # Company info
    "company_tagline": "company tagline",
    "company_main_activity": "company activity description",
    "company_history": "company history",
    "company_industrial_capacity": "production capacity description",
    "company_quality_vision": "quality statement",
    "company_esg_commitments": "ESG commitment statement",
    # Technical
    "composition": "ingredient list",
    "storage_conditions": "storage instructions",
    "regulatory_compliance_eu": "regulatory compliance statement",
    "regulatory_compliance_usa": "regulatory compliance statement",
    "regulatory_compliance_other": "regulatory compliance statement",
    "tests_performed": "quality testing description",
    # Logistics
    "packaging_description": "packaging description",
    "payment_conditions": "payment terms",
    "volume_discounts": "commercial discount terms",
    # ESG
    "raw_material_origin": "raw material sourcing description",
    "batch_traceability": "traceability statement",
    "environmental_impact": "environmental impact statement",
    "social_commitments": "social commitment statement",
    # Legacy keys (kept for backward compat)
    "nom_produit": "product name",
    "ingredients": "ingredient list",
    "conseils_usage": "usage instructions",
    "type": "product category",
    "format": "packaging format",
    "couleur": "color description",
    "marque": "brand name",
}

PROTECTED_BRANDS = ["El Mordjene", "CEBON", "Sarl CEBON"]
PROTECTED_CERTS = [
    "ISO 22000", "HACCP", "Halal", "Kosher", "EU Organic", 
    "USDA Organic", "Gluten Free", "GLUTEN FREE"
]

# SECTION 3 — Pre-processing
def clean_ocr_text(text: str) -> str:
    """Normalize whitespace, remove isolated single-character OCR artifacts, preserve content when in doubt."""
    if not text:
        return ""
    # Normalize whitespace
    text = re.sub(r'\s+', ' ', text).strip()
    # Remove isolated non-alphanumeric characters (like ` | ` or ` * `) as OCR artifacts
    text = re.sub(r'(?<!\S)[^\w\s](?!\S)', '', text)
    # Final cleanup of any newly created double spaces
    return re.sub(r'\s+', ' ', text).strip()

def protect_tokens(text: str) -> tuple[str, dict]:
    """Wrap brands, certs, measurements, HS codes in {{PROTECTED_N}} tags. Return (protected_text, token_map)"""
    if not text:
        return text, {}
        
    token_map = {}
    protected_text = text
    counter = 0

    def add_protection(match_text):
        nonlocal counter
        token = f"{{{{PROTECTED_{counter}}}}}"
        token_map[token] = match_text
        counter += 1
        return token

    # Sort brands and certs by length descending to prevent partial match replacements
    phrases = sorted(PROTECTED_BRANDS + PROTECTED_CERTS, key=len, reverse=True)
    for phrase in phrases:
        # Find occurrences case-insensitively with word boundaries
        pattern = re.compile(rf'\b({re.escape(phrase)})\b', re.IGNORECASE)
        # Using a set to avoid processing the same replacement multiple times
        matches = set(m.group(1) for m in pattern.finditer(protected_text))
        for match in matches:
            protected_text = protected_text.replace(match, add_protection(match))

    # Protect measurements (e.g., 350g, 1.5 L, 500 ml)
    measurement_pattern = re.compile(r'\b\d+(?:\.\d+)?\s*(?:g|kg|mg|ml|l|L|cm|mm|m)\b', re.IGNORECASE)
    measurements = set(measurement_pattern.findall(protected_text))
    for m in measurements:
         protected_text = protected_text.replace(m, add_protection(m))

    # Protect HS codes (typically 6-10 digits, possibly separated by dots)
    hs_code_pattern = re.compile(r'\b\d{2}\.\d{2}\.\d{2}\b|\b\d{6,10}\b')
    hs_codes = set(hs_code_pattern.findall(protected_text))
    for m in hs_codes:
         protected_text = protected_text.replace(m, add_protection(m))

    return protected_text, token_map

def restore_tokens(text: str, token_map: dict) -> str:
    """Restore all {{PROTECTED_N}} back to originals"""
    if not text:
        return ""
    for token, original in token_map.items():
        text = text.replace(token, original)
    return text

def is_numeric_only(value: str) -> bool:
    """True for pure numbers, measurements, percentages, dates"""
    if not isinstance(value, str):
        return False
    value_clean = value.strip()
    # Pure numbers and numbers with signs/decimals
    if re.fullmatch(r'[\d\.\,\-\+]+', value_clean):
        return True
    # Measurements/percentages (e.g., 350g, 50%, 1.5L)
    if re.fullmatch(r'[\d\.\,\-\+]+\s*[a-zA-Z%]+', value_clean):
        return True
    # Dates (e.g., 12/05/2023, 2023-05-12)
    if re.fullmatch(r'[\d\/\-\.]+', value_clean):
        return True
    return False

def should_skip_key(key: str) -> bool:
    """fnmatch against PASSTHROUGH_KEY_PATTERNS"""
    key_lower = key.lower()
    for pattern in PASSTHROUGH_KEY_PATTERNS:
        if fnmatch.fnmatch(key_lower, pattern):
            return True
    return False


# Language suffix utilities (for TYPE 1 JSON with language-tagged keys)
LANG_SUFFIXES = ["_fr", "_en", "_ar", "_es", "_it", "_de"]


def strip_lang_suffix(key: str) -> str:
    """
    Strip language suffix from a key if present.
    Examples:
      product_name_fr   → product_name
      description_fr    → description
      buyer_benefits_fr → buyer_benefits
      company_tagline   → company_tagline  (unchanged)
    """
    key_lower = key.lower()
    for suffix in LANG_SUFFIXES:
        if key_lower.endswith(suffix):
            return key[: -len(suffix)]
    return key


def get_field_type(key: str) -> str:
    """
    Get human-readable field type for prompt context.
    Strips language suffix before looking up in FIELD_TYPE_MAP.
    Falls back to 'product text' if not found.
    """
    base_key = strip_lang_suffix(key)
    return FIELD_TYPE_MAP.get(base_key, "product text")

def detect_source_language(text: str) -> str:
    """langdetect, default 'fr' on failure, log warning on fallback"""
    try:
        if not text or not text.strip():
            return "fr"
        return detect(text)
    except LangDetectException:
        logger.warning(f"Failed to detect language for text: '{text[:30]}...'. Falling back to 'fr'.")
        return "fr"

# SECTION 4 — Prompt Rendering
def render_translation_prompt(input_text: str, target_lang_code: str, field_type: str = "product text") -> tuple[str, str]:
    """Load translation.j2 from modules/nlp/prompts/, render with all variables, return (system_prompt, user_prompt)"""
    try:
        # Determine the absolute path to the prompts directory
        current_dir = os.path.dirname(os.path.abspath(__file__))
        prompts_dir = os.path.join(os.path.dirname(current_dir), "prompts")
        
        env = Environment(loader=FileSystemLoader(prompts_dir))
        template = env.get_template("translation.j2")
        
        target_language_name = TARGET_LANGUAGES.get(target_lang_code, target_lang_code)
        language_instruction = LANGUAGE_INSTRUCTIONS.get(target_lang_code, "")
        
        rendered = template.render(
            language_instruction=language_instruction,
            field_type=field_type,
            target_language_name=target_language_name,
            input_text=input_text
        )
        
        # Split into system and user prompts based on the template structure
        parts = rendered.split("USER:")
        system_part = parts[0].replace("SYSTEM:", "").strip()
        user_part = parts[1].strip() if len(parts) > 1 else ""
        
        # Strip literal surrounding quotes from the prompt parts
        system_part = system_part.strip('"\'')
        user_part = user_part.strip('"\'')
        
        return system_part, user_part
    except Exception as e:
        logger.error(f"Failed to render translation prompt: {e}")
        return "", ""


# =============================================================================
# SECTION 5 — API CLIENTS
# =============================================================================

###############################################################
# PAID API PLACEHOLDER
# Activate by setting in .env:
#   USE_PAID_API=true
#   PAID_API_KEY=<your key>
#   PAID_API_PROVIDER=<"anthropic" or "openai">
#
# To implement when sponsor keys arrive:
#   - "anthropic" → Anthropic Messages API, model: claude-3-5-sonnet
#   - "openai"    → OpenAI Chat Completions API, model: gpt-4o
#
# A future developer fills in ONE block inside this function only.
# Everything else (routing, fallback, retry) stays unchanged.
###############################################################

async def call_paid_api(system_prompt: str, user_prompt: str) -> str:
    """
    Placeholder for the sponsor-provided paid API (Anthropic / OpenAI).
    Fill in the implementation block below once PAID_API_KEY is received.
    Activated by: USE_PAID_API=true, PAID_API_KEY=..., PAID_API_PROVIDER=...
    """
    if not PAID_API_KEY or not PAID_API_PROVIDER:
        raise NotImplementedError(
            "Paid API not yet configured. Set USE_PAID_API=true "
            "and PAID_API_KEY + PAID_API_PROVIDER to activate."
        )
    logger.warning(
        f"Paid API called but not yet implemented. Provider: {PAID_API_PROVIDER}"
    )
    # ── IMPLEMENTATION BLOCK — fill in here when keys arrive ──────────────
    # if PAID_API_PROVIDER == "anthropic":
    #     ...
    # elif PAID_API_PROVIDER == "openai":
    #     ...
    # ──────────────────────────────────────────────────────────────────────
    raise NotImplementedError(
        "Paid API not yet configured. Set USE_PAID_API=true "
        "and PAID_API_KEY + PAID_API_PROVIDER to activate."
    )


# ── MISTRAL CLIENT ────────────────────────────────────────────────────────────

async def call_mistral(system_prompt: str, user_prompt: str) -> str:
    """
    Call Mistral Small via the mistralai 2.x SDK with exponential-backoff retry.
    Retries up to 3 times on HTTP 429 (rate limit) or 503 (service unavailable).
    Waits 2^attempt seconds between retries: 2s, 4s, 8s.

    The synchronous client.chat.complete() is wrapped in asyncio.to_thread()
    so it does not block the async event loop.
    httpx.HTTPStatusError is the actual exception raised by the SDK on HTTP errors.
    """
    from mistralai.client import Mistral

    client = Mistral(api_key=MISTRAL_API_KEY)
    last_exception: Exception | None = None

    def _do_complete() -> str:
        response = client.chat.complete(
            model="mistral-small-latest",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user",   "content": user_prompt},
            ],
            temperature=0.1,
            max_tokens=1024,
        )
        return response.choices[0].message.content.strip()

    for attempt in range(3):
        try:
            return await asyncio.to_thread(_do_complete)

        except httpx.HTTPStatusError as e:
            # httpx.HTTPStatusError is what the SDK raises on HTTP 4xx/5xx
            status = e.response.status_code
            if status in (429, 503):
                wait = 2 ** (attempt + 1)   # 2s, 4s, 8s
                logger.warning(
                    f"Mistral HTTP {status} on attempt {attempt + 1}/3. "
                    f"Retrying in {wait}s."
                )
                last_exception = e
                await asyncio.sleep(wait)
            else:
                # Non-retryable HTTP error — fail immediately
                logger.error(f"Mistral non-retryable HTTP error (status={status}): {e}")
                raise

        except Exception as e:
            # Unexpected error — fail immediately
            logger.error(f"Mistral unexpected error: {e}")
            raise

    logger.error(
        f"Mistral failed after 3 attempts. Last error: {last_exception}"
    )
    raise last_exception


async def call_gemini(
    system_prompt: str,
    user_prompt: str
) -> str:
    """
    Gemini 2.0 Flash translation client.
    Secondary free-tier API, used when Mistral fails.
    """
    import google.generativeai as genai
    from google.api_core import exceptions as google_exceptions
    import asyncio

    def _do_gemini() -> str:
        genai.configure(api_key=GEMINI_API_KEY)
        model = genai.GenerativeModel(
            model_name="gemini-2.0-flash",
            system_instruction=system_prompt
        )
        response = model.generate_content(user_prompt)
        return response.text.strip()

    last_exception: Exception | None = None

    for attempt in range(3):
        try:
            return await asyncio.to_thread(_do_gemini)

        except (
            google_exceptions.ResourceExhausted,
            google_exceptions.ServiceUnavailable
        ) as e:
            wait = 2 ** (attempt + 1)
            logger.warning(
                f"Gemini quota/unavailable error on attempt "
                f"{attempt + 1}/3. Retrying in {wait}s. Error: {e}"
            )
            last_exception = e
            await asyncio.sleep(wait)

        except httpx.HTTPStatusError as e:
            status = e.response.status_code
            if status in (429, 503):
                wait = 2 ** (attempt + 1)
                logger.warning(
                    f"Gemini HTTP {status} on attempt "
                    f"{attempt + 1}/3. Retrying in {wait}s."
                )
                last_exception = e
                await asyncio.sleep(wait)
            else:
                logger.error(
                    f"Gemini non-retryable HTTP error "
                    f"(status={status}): {e}"
                )
                raise

        except Exception as e:
            logger.error(f"Gemini unexpected error: {e}")
            raise

    logger.error(
        f"Gemini failed after 3 attempts. Last error: {last_exception}"
    )
    raise last_exception


async def call_groq(
    system_prompt: str,
    user_prompt: str
) -> str:
    """
    Groq Llama 3.3 70B translation client.
    Tertiary free-tier API, used when Gemini fails.
    Note: strict 100k daily token limit — 
    used only as fallback to preserve quota.
    """
    from groq import Groq
    import asyncio

    def _do_groq() -> str:
        client = Groq(api_key=GROQ_API_KEY)
        response = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            temperature=0.1,
            max_tokens=1024
        )
        return response.choices[0].message.content.strip()

    last_exception: Exception | None = None

    for attempt in range(3):
        try:
            return await asyncio.to_thread(_do_groq)

        except httpx.HTTPStatusError as e:
            status = e.response.status_code
            if status in (429, 503):
                wait = 2 ** (attempt + 1)
                logger.warning(
                    f"Groq HTTP {status} on attempt {attempt + 1}/3. "
                    f"Retrying in {wait}s."
                )
                last_exception = e
                await asyncio.sleep(wait)
            else:
                logger.error(f"Groq non-retryable HTTP error (status={status}): {e}")
                raise

        except Exception as e:
            logger.error(f"Groq unexpected error: {e}")
            raise

    logger.error(
        f"Groq failed after 3 attempts. Last error: {last_exception}"
    )
    raise last_exception


# ── GOOGLE TRANSLATE FALLBACK ─────────────────────────────────────────────────

async def call_google_translate(
    text: str,
    target_lang_code: str,
    source_lang_code: str,
    is_fallback: bool = True,
) -> str:
    """
    Fallback translator using deep-translator 1.11.4 (GoogleTranslator backend).
    The synchronous translate() call is wrapped in asyncio.to_thread() so it
    does not block the async event loop.
    """
    import asyncio
    from deep_translator import GoogleTranslator

    if is_fallback:
        logger.warning(
            f"Mistral unavailable. Using Google Translate fallback for "
            f"target={target_lang_code}"
        )

    def _translate_sync() -> str:
        translator = GoogleTranslator(
            source=source_lang_code,
            target=target_lang_code,
        )
        return translator.translate(text)

    try:
        return await asyncio.to_thread(_translate_sync)
    except Exception as e:
        logger.error(
            f"Google Translate fallback failed for target={target_lang_code}: {e}"
        )
        raise


# =============================================================================
# SECTION 6 — CACHE + ORCHESTRATOR
# =============================================================================

# ── IN-MEMORY CACHE ───────────────────────────────────────────────────────────

_translation_cache: dict = {}


def get_cache_key(text: str, target_lang_code: str) -> str:
    """MD5 hash of 'text|lang_code' — used as the cache lookup key."""
    return hashlib.md5(f"{text}|{target_lang_code}".encode()).hexdigest()


# ── ORCHESTRATOR ──────────────────────────────────────────────────────────────

async def translate_single_field(
    text: str,
    target_lang_code: str,
    source_lang_code: str,
    field_type: str = "product text",
) -> dict:
    """
    Translate a single text value into one target language.

    Execution order:
      1. Cache check
      2. Passthrough guards (same language, numeric-only)
      3. Token protection (brands, certs, measurements)
      4. Prompt rendering (Jinja2 → system + user prompts)
      5. Translation  (paid API → Mistral → Google Translate)
      6. Token restoration
      7. Post-validation (Arabic script check, length sanity)
      8. Cache store + return

    Returns a dict:
      {"value": str, "translated": bool}
      Optional keys: "reason" (passthrough), "error" (total failure),
                     "quality_warning" (suspicious output)
    """

    # 1 ── CACHE CHECK ────────────────────────────────────────────────────────
    key = get_cache_key(text, target_lang_code)
    if key in _translation_cache:
        logger.debug(f"Cache hit for target={target_lang_code}")
        return _translation_cache[key]

    # 2 ── PASSTHROUGH CHECKS ─────────────────────────────────────────────────
    if source_lang_code == target_lang_code:
        return {"value": text, "translated": False, "reason": "source equals target"}

    if is_numeric_only(text):
        return {"value": text, "translated": False, "reason": "numeric passthrough"}

    # 3 ── PRE-PROCESSING ─────────────────────────────────────────────────────
    protected_text, token_map = protect_tokens(text)

    # 4 ── PROMPT RENDERING ───────────────────────────────────────────────────
    system_prompt, user_prompt = render_translation_prompt(
        protected_text, target_lang_code, field_type
    )

    # 5 ── TRANSLATION ────────────────────────────────────────────────────────
    result: str

    if USE_PAID_API:
        result = await call_paid_api(system_prompt, user_prompt)
    else:
        try:
            result = await call_mistral(system_prompt, user_prompt)
        except Exception as e:
            logger.warning(f"Mistral failed: {e}. Trying Gemini.")
            try:
                result = await call_gemini(system_prompt, user_prompt)
            except Exception as e2:
                logger.warning(f"Gemini failed: {e2}. Trying Groq.")
                try:
                    result = await call_groq(system_prompt, user_prompt)
                except Exception as e3:
                    logger.warning(
                        f"Groq failed: {e3}. "
                        f"Falling back to Google Translate."
                    )
                    try:
                        result = await call_google_translate(
                            text, target_lang_code, source_lang_code
                        )
                    except Exception as e4:
                        logger.error(
                            f"All translation methods failed "
                            f"for target={target_lang_code}: {e4}"
                        )
                        return {
                            "value": text,
                            "translated": False,
                            "error": str(e4)
                        }

    # 6 ── TOKEN RESTORATION ──────────────────────────────────────────────────
    result = restore_tokens(result, token_map)

    # 7 ── POST-VALIDATION ────────────────────────────────────────────────────
    quality_warning = False

    if target_lang_code == "ar":
        # Verify at least one Arabic Unicode character (U+0600–U+06FF) is present
        if not re.search(r"[\u0600-\u06FF]", result):
            logger.warning(
                "Arabic output contains no Arabic script — possible mistranslation"
            )
            quality_warning = True

    if len(result.strip()) < len(text.strip()) * 0.2:
        logger.warning(
            f"Translation suspiciously short for target={target_lang_code}. "
            f"Input={len(text)}, Output={len(result)}"
        )
        quality_warning = True

    # 8 ── CACHE STORE & RETURN ───────────────────────────────────────────────
    output: dict = {"value": result, "translated": True}
    if quality_warning:
        output["quality_warning"] = True

    _translation_cache[key] = output
    return output


# =============================================================================
# SECTION 6b — VALUE + NESTED DICT HELPERS
# =============================================================================

async def translate_value(
    value,
    target_lang_code: str,
    source_lang_code: str,
    field_type: str = "product text",
):
    """
    Translate a single value regardless of its type.
    Handles: str, list of str / dicts, nested dict.
    Primitive types (None, bool, int, float) are returned as-is.
    Returns the same type as input.
    """
    # Primitives — pass through unchanged
    if value is None or isinstance(value, (bool, int, float)):
        return value

    # String — delegate to translate_single_field
    if isinstance(value, str):
        if not value.strip():
            return value
        result = await translate_single_field(
            text=value,
            target_lang_code=target_lang_code,
            source_lang_code=source_lang_code,
            field_type=field_type,
        )
        return result["value"]

    # List — translate each element recursively
    if isinstance(value, list):
        translated = []
        for item in value:
            if isinstance(item, str) and item.strip():
                result = await translate_single_field(
                    text=item,
                    target_lang_code=target_lang_code,
                    source_lang_code=source_lang_code,
                    field_type=field_type,
                )
                translated.append(result["value"])
            elif isinstance(item, dict):
                translated.append(
                    await translate_nested_dict(
                        item, target_lang_code, source_lang_code
                    )
                )
            else:
                translated.append(item)
        return translated

    # Dict — recurse
    if isinstance(value, dict):
        return await translate_nested_dict(value, target_lang_code, source_lang_code)

    # Anything else (e.g. bytes, custom objects) — pass through
    return value


async def translate_nested_dict(
    input_dict: dict,
    target_lang_code: str,
    source_lang_code: str,
) -> dict:
    """
    Recursively translate all values in a dict.
    Preserves exact key names (including language-tagged keys like
    product_name_fr — the key is the exporter's field identifier,
    not a display label).
    Skips keys matching PASSTHROUGH_KEY_PATTERNS.
    """
    result: dict = {}
    for key, value in input_dict.items():
        if should_skip_key(key):
            result[key] = value
            continue
        field_type = get_field_type(key)
        result[key] = await translate_value(
            value=value,
            target_lang_code=target_lang_code,
            source_lang_code=source_lang_code,
            field_type=field_type,
        )
    return result


# =============================================================================
# SECTION 7 — TOP-LEVEL ENTRY POINTS
# =============================================================================

async def translate_dict(input_json: dict) -> dict:
    """
    Translate a full JSON into one translated JSON per target language.
    Works for both JSON types and both pipeline approaches transparently.

    Input:
    {
      "source_language": "EN",
      "target_languages": ["FR", "ES", "AR"],
      "payload": { ... any nested structure ... }
    }

    Output:
    {
      "FR": {
        "source_language": "EN",
        "target_language": "FR",
        "payload": { ... same structure, FR text ... }
      },
      "ES": { ... },
      "AR": { ... }
    }
    """

    # 1 ── SOURCE LANGUAGE ─────────────────────────────────────────────────────
    source_lang = input_json.get("source_language", "").lower()
    if not source_lang:
        # Auto-detect from all string values found inside the payload
        payload_for_detect = input_json.get("payload", {})
        def _collect_strings(obj) -> list[str]:
            strings = []
            if isinstance(obj, str) and obj.strip():
                strings.append(obj)
            elif isinstance(obj, dict):
                for v in obj.values():
                    strings.extend(_collect_strings(v))
            elif isinstance(obj, list):
                for item in obj:
                    strings.extend(_collect_strings(item))
            return strings
        combined = " ".join(_collect_strings(payload_for_detect))
        source_lang = detect_source_language(combined)
        logger.warning(f"source_language missing, detected: {source_lang}")
    else:
        logger.info(f"Source language: {source_lang}")

    # 2 ── TARGET LANGUAGES ───────────────────────────────────────────────────
    raw_targets = input_json.get("target_languages", [])
    if not raw_targets:
        raise ValueError(
            "input_json must contain non-empty 'target_languages' list"
        )
    target_langs = [t.lower() for t in raw_targets]
    logger.info(f"Targets: {target_langs}")

    # 3 ── EXTRACT PAYLOAD ─────────────────────────────────────────────────────
    payload = input_json.get("payload", {})
    if not payload:
        logger.warning("Empty payload received")
        return {}

    # 4 ── TRANSLATE PER TARGET LANGUAGE ──────────────────────────────────────
    results: dict = {}
    for target_lang in target_langs:
        logger.info(f"Translating payload to {target_lang}...")
        translated_payload = await translate_nested_dict(
            input_dict=payload,
            target_lang_code=target_lang,
            source_lang_code=source_lang,
        )
        results[target_lang.upper()] = {
            "source_language": source_lang.upper(),
            "target_language": target_lang.upper(),
            "payload": translated_payload,
        }

    # 5 ── SUMMARY LOG ────────────────────────────────────────────────────────
    logger.info(
        f"translate_dict complete — {len(target_langs)} target(s) produced"
    )

    # 6 ── RETURN ─────────────────────────────────────────────────────────────
    return results


async def translate_raw_text(
    raw_text: str,
    target_languages: list[str] | None = None
) -> dict:
    """
    Translate raw OCR text into target languages.

    Args:
        raw_text: Raw noisy string from OCR module
        target_languages: Optional list of language 
          codes to translate into (e.g. ["en"]).
          Defaults to all 6 languages if not provided.

    Returns:
        {
          "raw_text": {
            "en": {"value": "...", "translated": True},
            ...
          }
        }

    Usage in Approach 2 (OCR → EN only):
        await translate_raw_text(ocr_text, ["en"])
    
    Usage in Approach 1 or default:
        await translate_raw_text(ocr_text)
    """

    # 1 ── RESOLVE TARGET LANGUAGES ───────────────────────────────────────────
    langs_to_translate = (
        [l.lower() for l in target_languages]
        if target_languages
        else list(TARGET_LANGUAGES.keys())
    )

    # 2 ── CLEAN OCR NOISE ─────────────────────────────────────────────────────
    cleaned = clean_ocr_text(raw_text)
    logger.info(
        f"OCR text cleaned. Original: {len(raw_text)} chars, "
        f"Cleaned: {len(cleaned)} chars"
    )

    # 3 ── DETECT SOURCE LANGUAGE ──────────────────────────────────────────────
    source_lang = detect_source_language(cleaned)
    logger.info(f"Detected source language: {source_lang}")

    # 4 ── TRANSLATE INTO RESOLVED TARGET LANGUAGES ───────────────────────────
    results: dict = {}
    for lang_code in langs_to_translate:
        results[lang_code] = await translate_single_field(
            text=cleaned,
            target_lang_code=lang_code,
            source_lang_code=source_lang,
            field_type="raw product text",
        )

    # 5 ── RETURN ──────────────────────────────────────────────────────────────
    return {"raw_text": results}

