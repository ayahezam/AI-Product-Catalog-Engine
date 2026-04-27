"""
OCR module — adapted from aya-feature/text-extraction-ocr.py.
Accepts raw image bytes instead of a file path so it integrates
cleanly with the Flask upload endpoint.
"""
import io
import os
import requests

OCR_API_KEY = os.getenv("OCR_API_KEY", "")
OCR_API_URL = "https://api.ocr.space/parse/image"


def extract_text(image_bytes: bytes, filename: str = "image.jpg") -> str:
    """
    Send image bytes to OCR.space and return a single plain-text string.
    Raises an exception on any API or parsing error.
    """
    if not OCR_API_KEY:
        raise RuntimeError(
            "OCR_API_KEY is not set. Add it to your .env file."
        )

    payload = {
        "apikey": OCR_API_KEY,
        "language": "eng",
        "isOverlayRequired": True,
        "OCREngine": 2,
    }
    files = {"file": (filename, io.BytesIO(image_bytes), "image/jpeg")}
    response = requests.post(OCR_API_URL, data=payload, files=files, timeout=30)

    if response.status_code != 200:
        raise RuntimeError(
            f"OCR.space HTTP error {response.status_code}: {response.text}"
        )

    result = response.json()

    if result.get("IsErroredOnProcessing"):
        raise RuntimeError(f"OCR.space error: {result.get('ErrorMessage')}")

    return _build_text(result)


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
                words = sorted(line.get("Words", []), key=lambda w: w["Left"])
                sentence = " ".join(w["WordText"] for w in words)
                lines_out.append(sentence)
        else:
            lines_out.append(page.get("ParsedText", "").strip())

    return "\n".join(lines_out)
