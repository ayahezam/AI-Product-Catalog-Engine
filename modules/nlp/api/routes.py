import logging

from fastapi import APIRouter
from pydantic import BaseModel

from modules.nlp.services.translation import translate_raw_text, translate_dict

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/translate", tags=["translation"])


# ── REQUEST MODELS ────────────────────────────────────────────────────────────

class TranslateRawRequest(BaseModel):
    """Request body for raw OCR text translation."""
    text: str
    target_languages: list[str] | None = None


class TranslateDictRequest(BaseModel):
    """
    Request body for structured JSON translation.
    Works for both TYPE 1 (language-tagged keys, single target) and
    TYPE 2 (ai_generated_content lists, multiple targets) JSON formats.
    """
    source_language: str
    target_languages: list[str]
    payload: dict


# ── RESPONSE MODEL ────────────────────────────────────────────────────────────

class TranslationResponse(BaseModel):
    """Unified response envelope for all translation endpoints."""
    status: str
    data: dict


# ── ROUTES ────────────────────────────────────────────────────────────────────

@router.post("/raw", response_model=TranslationResponse)
async def translate_raw(request: TranslateRawRequest) -> TranslationResponse:
    """
    Translate a raw OCR text string into all 6 target languages.

    The text is cleaned, language-detected, and translated via the
    Mistral → Google Translate fallback chain.

    Returns a nested dict keyed by 'raw_text' → {lang_code: {value, translated}}.
    """
    try:
        data = await translate_raw_text(
            request.text,
            request.target_languages
        )
        return TranslationResponse(status="success", data=data)
    except Exception as e:
        logger.error(f"Translation error on /translate/raw: {e}")
        return TranslationResponse(status="error", data={"message": str(e)})


@router.post("/dict", response_model=TranslationResponse)
async def translate_dict_endpoint(request: TranslateDictRequest) -> TranslationResponse:
    """
    Translate a structured product JSON into one output per target language.

    The full request body is passed as-is to translate_dict(), which reads
    source_language, target_languages, and payload transparently.

    Returns a dict keyed by uppercase language code → {source_language,
    target_language, payload (translated copy)}.
    """
    try:
        data = await translate_dict(request.model_dump())
        return TranslationResponse(status="success", data=data)
    except Exception as e:
        logger.error(f"Translation error on /translate/dict: {e}")
        return TranslationResponse(status="error", data={"message": str(e)})
