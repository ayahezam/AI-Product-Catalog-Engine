"""
ExportConnect — Vision Analysis Engine.
Priority chain: Gemini (free, multimodal) -> OpenAI GPT-4o (paid fallback).

Analyzes product photos for B2B catalogue quality scoring.

Error Tolerance Rule: On any API failure, return a placeholder dict
with neutral scores and log the error. Never crash the pipeline.
"""

import base64
import json
import os
from pathlib import Path

import httpx
import structlog

logger = structlog.get_logger(__name__)

# ── API Configuration ─────────────────────────────────────────────────────
# Keys loaded lazily from Settings to ensure .env is parsed first.
GEMINI_API_URL = "https://generativelanguage.googleapis.com/v1beta/models"
OPENAI_API_URL = "https://api.openai.com/v1/chat/completions"
OPENAI_MODEL = "gpt-4o"

def _get_settings():
    from config import get_settings
    return get_settings()

def _gemini_key():   return _get_settings().GEMINI_API_KEY
def _gemini_model(): return _get_settings().GEMINI_MODEL
def _openai_key():   return _get_settings().OPENAI_API_KEY

_TIMEOUT = 45.0

# ── Vision prompt ─────────────────────────────────────────────────────────
_VISION_PROMPT = (
    "Analyze this product photo for a professional B2B export catalogue. "
    "Rate the photo quality and identify any issues. "
    "Return your analysis as a JSON object with these exact keys:\n"
    '- "overall_score": integer 0-100\n'
    '- "resolution_adequate": boolean\n'
    '- "lighting_quality": "excellent"|"good"|"fair"|"poor"\n'
    '- "background_clean": boolean\n'
    '- "product_centered": boolean\n'
    '- "issues": array of string descriptions of problems\n'
    '- "recommendations": array of improvement suggestions\n\n'
    "Return ONLY the JSON object, no markdown formatting."
)

# ── Placeholder result for failures ───────────────────────────────────────
_PLACEHOLDER_RESULT: dict = {
    "overall_score": 50,
    "resolution_adequate": None,
    "lighting_quality": "unknown",
    "background_clean": None,
    "product_centered": None,
    "issues": ["Photo analysis unavailable - manual review recommended"],
    "recommendations": ["Ensure high-resolution photos with clean backgrounds"],
    "analysis_source": "placeholder",
}


def _encode_image_base64(image_path: str) -> str:
    """Read an image file and return its base64 encoding."""
    path = Path(image_path)
    if not path.exists():
        raise FileNotFoundError(f"Image not found: {image_path}")
    return base64.b64encode(path.read_bytes()).decode("utf-8")


def _get_mime_type(image_path: str) -> str:
    """Infer MIME type from file extension."""
    ext = Path(image_path).suffix.lower()
    mime_map = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".webp": "image/webp",
        ".gif": "image/gif",
    }
    return mime_map.get(ext, "image/jpeg")


def _parse_json_response(raw_content: str) -> dict:
    """Parse JSON from model response, stripping markdown fences if present."""
    raw_content = raw_content.strip()
    if raw_content.startswith("```"):
        raw_content = raw_content.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
    return json.loads(raw_content)


# ═══════════════════════════════════════════════════════════════════════════
# GEMINI VISION (primary — free)
# ═══════════════════════════════════════════════════════════════════════════

async def _analyze_with_gemini(image_path: str) -> dict:
    """Analyze photo using Google Gemini multimodal API."""
    img_b64 = _encode_image_base64(image_path)
    mime_type = _get_mime_type(image_path)

    url = f"{GEMINI_API_URL}/{_gemini_model()}:generateContent"
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": _gemini_key(),
    }
    payload = {
        "contents": [
            {
                "parts": [
                    {"text": _VISION_PROMPT},
                    {
                        "inline_data": {
                            "mime_type": mime_type,
                            "data": img_b64,
                        }
                    },
                ]
            }
        ],
        "generationConfig": {
            "maxOutputTokens": 500,
            "temperature": 0.3,
        },
    }

    # HTTP/2 strips x-goog-api-key — force HTTP/1.1
    async with httpx.AsyncClient(timeout=_TIMEOUT, http2=False) as client:
        resp = await client.post(url, json=payload, headers=headers)
        resp.raise_for_status()
        data = resp.json()

    raw_content = data["candidates"][0]["content"]["parts"][0]["text"]
    result = _parse_json_response(raw_content)
    result["analysis_source"] = "gemini"

    logger.info(
        "vision_analysis_completed",
        provider="gemini",
        image_path=image_path,
        overall_score=result.get("overall_score"),
    )
    return result


# ═══════════════════════════════════════════════════════════════════════════
# OPENAI VISION (paid fallback)
# ═══════════════════════════════════════════════════════════════════════════

async def _analyze_with_openai(image_path: str) -> dict:
    """Analyze photo using OpenAI GPT-4o vision API."""
    img_b64 = _encode_image_base64(image_path)
    mime_type = _get_mime_type(image_path)

    headers = {
        "Authorization": f"Bearer {_openai_key()}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": OPENAI_MODEL,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You are an expert product photographer and B2B catalogue "
                    "quality assessor. Analyze product photos and return structured "
                    "JSON assessments. Be precise and constructive."
                ),
            },
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": _VISION_PROMPT},
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:{mime_type};base64,{img_b64}",
                            "detail": "low",
                        },
                    },
                ],
            },
        ],
        "max_tokens": 500,
        "temperature": 0.3,
    }

    async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
        resp = await client.post(OPENAI_API_URL, json=payload, headers=headers)
        resp.raise_for_status()
        data = resp.json()

    raw_content = data["choices"][0]["message"]["content"]
    result = _parse_json_response(raw_content)
    result["analysis_source"] = "openai"

    logger.info(
        "vision_analysis_completed",
        provider="openai",
        image_path=image_path,
        overall_score=result.get("overall_score"),
    )
    return result


# ═══════════════════════════════════════════════════════════════════════════
# PUBLIC API
# ═══════════════════════════════════════════════════════════════════════════

async def analyze_product_photo(image_path: str) -> dict:
    """
    Analyze a product photo for B2B catalogue quality.
    Priority: Gemini (free) -> OpenAI (paid) -> placeholder.

    Returns a dict with: overall_score, resolution_adequate,
    lighting_quality, background_clean, product_centered,
    issues, recommendations, analysis_source.

    On failure: returns _PLACEHOLDER_RESULT, logs error, never raises.
    """
    # Check if file exists first
    if not Path(image_path).exists():
        logger.warning("vision_file_not_found", image_path=image_path)
        return {**_PLACEHOLDER_RESULT, "issues": ["Photo file not found"]}

    # Try Gemini first (free)
    if _gemini_key():
        try:
            return await _analyze_with_gemini(image_path)
        except Exception as exc:
            logger.warning("gemini_vision_failed", error=str(exc), image_path=image_path)

    # Try OpenAI second (paid)
    if _openai_key():
        try:
            return await _analyze_with_openai(image_path)
        except Exception as exc:
            logger.warning("openai_vision_failed", error=str(exc), image_path=image_path)

    # No provider available
    logger.warning(
        "vision_no_provider",
        reason="No GEMINI_API_KEY or OPENAI_API_KEY set",
        image_path=image_path,
    )
    return {**_PLACEHOLDER_RESULT, "analysis_source": "skipped_no_key"}
