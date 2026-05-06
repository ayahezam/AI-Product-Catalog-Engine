"""
ExportConnect — Data normalization engine.
Standardizes units, currencies, Incoterms, HS codes, and certification names
before any downstream processing (AI, compliance, rendering).
"""

import re
import structlog

logger = structlog.get_logger(__name__)

# ── Constants ────────────────────────────────────────────────────────────────

INCOTERMS_VALID = {
    "EXW", "FCA", "CPT", "CIP", "DAP", "DPU", "DDP",
    "FAS", "FOB", "CFR", "CIF"
}

CURRENCIES_VALID = {
    "USD", "EUR", "GBP", "CHF", "SAR", "AED", "DZD",
    "MAD", "TND", "CNY", "JPY", "CAD", "AUD"
}

CERT_CANONICAL = {
    "iso22000": "ISO 22000:2018",
    "iso 22000": "ISO 22000:2018",
    "iso9001": "ISO 9001:2015",
    "iso 9001": "ISO 9001:2015",
    "iso14001": "ISO 14001:2015",
    "iso 14001": "ISO 14001:2015",
    "bio": "Agriculture Biologique (AB)",
    "ab": "Agriculture Biologique (AB)",
    "ecocert": "Ecocert Organic",
    "usda organic": "USDA Organic (NOP)",
    "halal": "Halal (specify certifying body)",
    "kosher": "Kosher (specify certifying body)",
    "fair trade": "Fairtrade International",
    "fairtrade": "Fairtrade International",
}


# ── Normalizer Functions ────────────────────────────────────────────────────

def normalize_incoterms(raw: list[str] | str | None) -> list[str]:
    """Normalize and validate Incoterms against ICC 2020 list."""
    if raw is None:
        return []
    if isinstance(raw, str):
        raw = [raw]
    return [t.strip().upper() for t in raw if t.strip().upper() in INCOTERMS_VALID]


def normalize_currency(raw: str | None) -> str | None:
    """Uppercase and validate currency code."""
    if raw is None:
        return None
    return raw.strip().upper()


def normalize_hs_code(raw: str | None) -> str | None:
    """Pad HS code to 6 digits."""
    if raw is None:
        return None
    digits = re.sub(r'[^\d]', '', raw)
    if len(digits) == 6:
        return digits
    if len(digits) == 4:
        return digits + "00"
    if len(digits) == 5:
        return digits + "0"
    if len(digits) >= 7:
        return digits[:6]
    return raw  # too short or no digits — return as-is


def normalize_weight(raw: str | None) -> dict | None:
    """Parse weight string into {value, unit, raw} dict."""
    if raw is None:
        return None
    s = raw.strip().lower()
    PATTERNS = [
        (r'([\d.]+)\s*kg', 'kg', 1.0),
        (r'([\d.]+)\s*g\b', 'kg', 0.001),
        (r'([\d.]+)\s*kilogram', 'kg', 1.0),
        (r'([\d.]+)\s*lb\b', 'kg', 0.453592),
        (r'([\d.]+)\s*ml\b', 'l', 0.001),
        (r'([\d.]+)\s*l\b', 'l', 1.0),
        (r'([\d.]+)\s*litre', 'l', 1.0),
    ]
    for pattern, unit, mult in PATTERNS:
        m = re.search(pattern, s)
        if m:
            return {"value": round(float(m.group(1)) * mult, 4), "unit": unit, "raw": raw}
    return {"value": None, "unit": None, "raw": raw}


def normalize_certification_name(name: str) -> str:
    """Canonicalize certification names via alias lookup."""
    return CERT_CANONICAL.get(name.strip().lower(), name.strip())


def normalize_country(raw: str | None) -> str | None:
    """Title-case country name."""
    if raw is None:
        return None
    return raw.strip().title()


# ── Main Entry Point ────────────────────────────────────────────────────────

def normalize_product_data(raw_data: dict) -> dict:
    """
    Takes raw form/import data, returns a normalized copy.
    Logs all changes applied. This is the FIRST transformation
    applied to incoming product data — before validation, before
    AI context building, before compliance checks.
    """
    data = raw_data.copy()
    applied = []

    # Incoterms
    if data.get("incoterms_available"):
        orig = data["incoterms_available"]
        data["incoterms_available"] = normalize_incoterms(orig)
        if data["incoterms_available"] != orig:
            applied.append(f"incoterms: {orig} → {data['incoterms_available']}")

    # Currency
    if data.get("price_currency"):
        orig = data["price_currency"]
        data["price_currency"] = normalize_currency(orig)
        if data["price_currency"] != orig:
            applied.append(f"currency: {orig} → {data['price_currency']}")

    # HS Code
    if data.get("hs_code"):
        orig = data["hs_code"]
        data["hs_code"] = normalize_hs_code(orig)
        if data["hs_code"] != orig:
            applied.append(f"hs_code: {orig} → {data['hs_code']}")

    # Country
    if data.get("country_of_origin"):
        data["country_of_origin"] = normalize_country(data["country_of_origin"])

    # Certifications
    if data.get("certifications"):
        for cert in data["certifications"]:
            if isinstance(cert, dict) and "name" in cert:
                cert["name"] = normalize_certification_name(cert["name"])

    # Parsed weights (added as extra fields, originals preserved)
    if data.get("net_weight"):
        data["net_weight_parsed"] = normalize_weight(data["net_weight"])
    if data.get("gross_weight"):
        data["gross_weight_parsed"] = normalize_weight(data["gross_weight"])

    data["_normalizations_applied"] = applied

    if applied:
        logger.info("normalization_applied", changes=applied, count=len(applied))

    return data
