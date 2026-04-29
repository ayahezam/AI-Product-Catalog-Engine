"""
OCR module — sends image bytes to OCR.space and returns plain text.
Resilient version: retries on E500 and falls back Engine 2 → Engine 1.
"""
import io
import logging
import os
import time

import requests

# DO NOT read os.getenv() at module level — frozen at import time.
# Key is read lazily inside the function.

OCR_API_URL = "https://api.ocr.space/parse/image"
logger = logging.getLogger(__name__)


def extract_text(image_bytes: bytes, filename: str = "image.jpg") -> str:
    """
    Send image bytes to OCR.space and return plain text.

    Strategy:
      1. Try Engine 2 (best quality).
      2. On E500 / server error, wait briefly and retry once.
      3. If still failing, fall back to Engine 1.
    Raises RuntimeError only if all attempts fail.
    """
    api_key = os.environ.get("OCR_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("OCR_API_KEY is not set. Add it to your .env file.")

    # Try engine 2 with one retry, then engine 1 as last resort
    attempts = [
        {"engine": 2, "delay": 0},
        {"engine": 2, "delay": 2},   # retry engine 2 after 2s
        {"engine": 1, "delay": 0},   # fallback engine
    ]

    last_error = ""
    for attempt in attempts:
        if attempt["delay"]:
            logger.info("[ocr] Waiting %ds before retry...", attempt["delay"])
            time.sleep(attempt["delay"])

        engine = attempt["engine"]
        logger.info("[ocr] Trying OCR engine %d for %s", engine, filename)

        try:
            result, error = _call_ocr(api_key, image_bytes, filename, engine)
            if result is not None:
                return result
            last_error = error or "unknown error"
            logger.warning("[ocr] Engine %d failed: %s", engine, last_error)

        except requests.RequestException as exc:
            last_error = str(exc)
            logger.warning("[ocr] Request error on engine %d: %s", engine, exc)

    raise RuntimeError(f"OCR failed after all attempts. Last error: {last_error}")


def _call_ocr(
    api_key: str,
    image_bytes: bytes,
    filename: str,
    engine: int,
) -> tuple[str | None, str | None]:
    """
    Make one OCR.space API call.
    Returns (text, None) on success, (None, error_message) on failure.
    """
    payload = {
        "apikey":            api_key,
        "language":          "eng",
        "isOverlayRequired": True,
        "OCREngine":         engine,
    }
    files    = {"file": (filename, io.BytesIO(image_bytes), "image/jpeg")}
    response = requests.post(OCR_API_URL, data=payload, files=files, timeout=30)

    if response.status_code != 200:
        return None, f"HTTP {response.status_code}: {response.text[:200]}"

    result = response.json()

    if result.get("IsErroredOnProcessing"):
        error_msg = str(result.get("ErrorMessage", "unknown"))
        # E500 = server resource exhaustion — worth retrying
        return None, f"OCR.space error: {error_msg}"

    try:
        text = _build_text(result)
        return text, None
    except RuntimeError as exc:
        return None, str(exc)


def _build_text(result: dict) -> str:
    """Reconstruct text from the OCR overlay (preserves reading order)."""
    parsed_results = result.get("ParsedResults", [])
    if not parsed_results:
        raise RuntimeError("OCR.space returned no parsed results.")

    lines_out: list[str] = []
    for page in parsed_results:
        exit_code = page.get("FileParseExitCode")
        if exit_code != 1:
            raise RuntimeError(
                f"Page parse error (code {exit_code}): {page.get('ErrorMessage')}"
            )
        overlay = page.get("TextOverlay")
        if overlay and overlay.get("HasOverlay"):
            for line in overlay.get("Lines", []):
                words    = sorted(line.get("Words", []), key=lambda w: w["Left"])
                sentence = " ".join(w["WordText"] for w in words)
                lines_out.append(sentence)
        else:
            lines_out.append(page.get("ParsedText", "").strip())

    return "\n".join(lines_out)