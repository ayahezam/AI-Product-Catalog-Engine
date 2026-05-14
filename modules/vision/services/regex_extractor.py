"""
Regex extraction module.
Extracts deterministic fields (weight, email, HS code, dates, dimensions,
percentages) from raw OCR text.  Each result carries a confidence score
and its source label.
"""
import re
from typing import Any


def _field(value: Any, confidence: float) -> dict:
    return {"value": value, "confidence": confidence, "source": "regex"}


def extract_regex_fields(text: str) -> dict:
    """
    Run all regex patterns against *text* and return a flat dict of
    field-name → {value, confidence, source}.
    Patterns are applied case-insensitively where appropriate.
    """
    results: dict[str, Any] = {"_raw_text": text}

    # ── Net weight ────────────────────────────────────────────────────────────
    # e.g. "500g", "1 kg", "2.5kg", "1,5 kg"
    m = re.search(
        r"\b(\d+(?:[.,]\d+)?\s*(?:kg|g|lb|oz|ml|l|cl))\b",
        text,
        re.IGNORECASE,
    )
    if m:
        results["net_weight"] = _field(m.group(1).strip(), 0.95)

    # ── Email ─────────────────────────────────────────────────────────────────
    m = re.search(r"[\w.\-+]+@[\w.\-]+\.[a-zA-Z]{2,}", text)
    if m:
        results["email"] = _field(m.group(0), 0.99)

    # ── HS Code ───────────────────────────────────────────────────────────────
    # e.g. "1902.20.00" or "190220"
    m = re.search(r"\b(\d{4}\.\d{2}(?:\.\d{2})?)\b", text)
    if m:
        results["hs_code"] = _field(m.group(1), 0.95)

    # ── Dates ─────────────────────────────────────────────────────────────────
    # e.g. "12/2025", "2025-06-01", "01.06.2025"
    m = re.search(
        r"\b(\d{1,2}[\/\-\.]\d{1,2}[\/\-\.]\d{2,4}"
        r"|\d{4}[\/\-\.]\d{1,2}[\/\-\.]\d{1,2}"
        r"|\d{2}\/\d{4})\b",
        text,
    )
    if m:
        results["date"] = _field(m.group(1), 0.85)

    # ── Dimensions ────────────────────────────────────────────────────────────
    # e.g. "30x20x10 cm", "300×200×100mm", "30 x 20 x 10"
    m = re.search(
        r"(\d+(?:\.\d+)?\s*[xX×]\s*\d+(?:\.\d+)?(?:\s*[xX×]\s*\d+(?:\.\d+)?)?)"
        r"(?:\s*(cm|mm|m|in|inch))?",
        text,
    )
    if m:
        value = m.group(1).strip()
        unit = m.group(2) or ""
        results["dimensions"] = _field(f"{value} {unit}".strip(), 0.90)

    # ── Percentages (useful for ingredient breakdowns) ────────────────────────
    percentages = re.findall(r"\d+(?:\.\d+)?\s*%", text)
    if percentages:
        results["percentages"] = _field(percentages, 0.90)

    # ── Phone number ──────────────────────────────────────────────────────────
    # e.g. "+1-555-123-4567", "(555) 123 4567", "+33 1 23 45 67 89"
    phone_patterns = [
        r"\+\d{1,3}\s?[\d\s\-\(\)]{8,}",  # International format
        r"\(?[\d\s\-]{10,}\)?",  # Domestic format
    ]
    for pattern in phone_patterns:
        m = re.search(pattern, text)
        if m:
            phone = m.group(0).strip()
            # Validate it has at least 7 digits
            if len(re.findall(r'\d', phone)) >= 7:
                results["phone"] = _field(phone, 0.85)
                break

    # ── Website ───────────────────────────────────────────────────────────────
    # e.g. "www.example.com", "https://example.com", "example.com"
    m = re.search(
        r"(?:https?://)?(?:www\.)?[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?(?:\.[a-zA-Z]{2,})+",
        text,
        re.IGNORECASE,
    )
    if m and m.group(0) != text[:len(m.group(0))]:  # Avoid matching just domain parts
        website = m.group(0)
        # Ensure it has at least 2 dots or is clearly a domain
        if website.count('.') >= 1 or website.startswith(('http://', 'https://', 'www.')):
            results["website"] = _field(website, 0.90)

    return results
