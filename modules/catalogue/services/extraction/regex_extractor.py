"""
Regex extraction module.
Extracts deterministic fields (weight, email, HS code, dates, dimensions,
percentages, prices, SKUs) from raw OCR text.
"""
import re
from typing import Any


def _field(value: Any, confidence: float) -> dict:
    return {"value": value, "confidence": confidence, "source": "regex"}


def extract_regex_fields(text: str) -> dict:
    results: dict[str, dict] = {}

    # ── Net weight / volume ───────────────────────────────────────────────────
    # e.g. "500g", "1 kg", "2.5kg", "350 ml", "1L", "33cl", "500mg", "5lb"
    m = re.search(
        r"\b(\d+(?:[.,]\d+)?\s*(?:kg|g|mg|\u00b5g|lb|oz|ml|l|cl|dl|fl\s?oz|gal|qt))\b",
        text,
        re.IGNORECASE,
    )
    if m:
        results["net_weight"] = _field(m.group(1).strip(), 0.95)

    # ── Price / currency ──────────────────────────────────────────────────────
    # e.g. "$2.45", "€4,20", "£3.50", "2.45 USD", "4,20 EUR"
    m = re.search(
        r"(?:[\$\u20ac\u00a3]\s*(\d+(?:[.,]\d{1,2})?)|"
        r"(\d+(?:[.,]\d{1,2})?)\s*(?:USD|EUR|EUR|GBP|DZD|TND|MAD))",
        text,
        re.IGNORECASE,
    )
    if m:
        price = m.group(1) or m.group(2) or m.group(0)
        results["price"] = _field(price.strip(), 0.85)

    # ── Email ─────────────────────────────────────────────────────────────────
    m = re.search(r"[\w.\-+]+@[\w.\-]+\.[a-zA-Z]{2,}", text)
    if m:
        results["email"] = _field(m.group(0), 0.99)

    # ── HS Code ───────────────────────────────────────────────────────────────
    # e.g. "1902.20.00" (8+ digit, two+ dots — unambiguous)
    m = re.search(r"\b(\d{4}\.\d{2}\.\d{2}(?:\.\d{2})?)\b", text)
    if m:
        results["hs_code"] = _field(m.group(1), 0.95)
    else:
        # 6-digit format "1902.20" — ambiguous with dates like "2025.06".
        # Only accept when "HS" or "code" keyword is nearby.
        m = re.search(r"\b(\d{4}\.\d{2})\b", text)
        if m:
            start = max(0, m.start() - 40)
            end = min(len(text), m.end() + 40)
            context = text[start:end].lower()
            if any(kw in context for kw in ["hs", "code ", "tariff", "harmoniz"]):
                results["hs_code"] = _field(m.group(1), 0.90)

    # ── SKU / Product reference ───────────────────────────────────────────────
    # e.g. "REF-1234", "SKU45678", "ART.12345", "REF: ABC-123"
    m = re.search(
        r"\b(?:REF|SKU|ART|ITEM|PC|REFERENCE|CODE)\s*[:\-\s]*([A-Za-z0-9][A-Za-z0-9\-_./]{2,20})\b",
        text,
        re.IGNORECASE,
    )
    if m:
        results["sku"] = _field(m.group(1).strip(), 0.85)

    # ── Dates ─────────────────────────────────────────────────────────────────
    # e.g. "12/2025", "2025-06-01", "01.06.2025", "06/2025"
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
        r"(\d+(?:\.\d+)?\s*[xX\u00d7]\s*\d+(?:\.\d+)?(?:\s*[xX\u00d7]\s*\d+(?:\.\d+)?)?)"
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
        r"\+\d{1,3}\s?[\d\s\-\(\)]{8,}",
        r"\(?[\d\s\-]{10,}\)?",
    ]
    for pattern in phone_patterns:
        m = re.search(pattern, text)
        if m:
            phone = m.group(0).strip()
            if len(re.findall(r'\d', phone)) >= 7:
                results["phone"] = _field(phone, 0.85)
                break

    # ── Website ───────────────────────────────────────────────────────────────
    m = re.search(
        r"(?:https?://)?(?:www\.)?[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?(?:\.[a-zA-Z]{2,})+",
        text,
        re.IGNORECASE,
    )
    if m:
        website = m.group(0)
        if website.count('.') >= 1 or website.startswith(('http://', 'https://', 'www.')):
            results["website"] = _field(website, 0.90)

    # ── Batch / Lot number ────────────────────────────────────────────────────
    # e.g. "LOT 2024A", "BATCH: AB12345", "LOT N° 456"
    m = re.search(
        r"\b(?:LOT|BATCH|LOTE|LOT\s*N[O\u00b0])\s*[:\-\s]*([A-Za-z0-9][A-Za-z0-9\-_./]{2,15})\b",
        text,
        re.IGNORECASE,
    )
    if m:
        results["batch_number"] = _field(m.group(1).strip(), 0.85)

    return results
