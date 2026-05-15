"""
Rule-based mapping module.
Uses keyword detection + line-following heuristics to extract
ingredients, origin, storage conditions, brand, and certifications.
"""
import re


def _line_after(text: str, keyword: str) -> str | None:
    """
    Return the text that follows *keyword* on the same line
    (after an optional colon/dash/space).
    """
    pattern = rf"(?i){re.escape(keyword)}\s*[:\-]?\s*(.+?)(?:\n|$)"
    m = re.search(pattern, text)
    if m:
        value = m.group(1).strip()
        return value if value else None
    return None


def _field(value, confidence: float) -> dict:
    return {"value": value, "confidence": confidence, "source": "rules"}


def extract_rule_fields(text: str) -> dict:
    """
    Apply keyword rules and return a flat dict of
    field-name \u2192 {value, confidence, source}.
    """
    results: dict[str, dict] = {}

    # ── Ingredients / Composition ─────────────────────────────────────────────
    for kw in ["ingredients", "composition", "ingr\u00e9dients", "composants", "contains"]:
        val = _line_after(text, kw)
        if val:
            results["ingredients"] = _field(val, 0.80)
            break

    # ── Origin ───────────────────────────────────────────────────────────────
    for kw in ["origin", "made in", "country of origin", "fabriqu\u00e9 en", "origine", "produced in"]:
        val = _line_after(text, kw)
        if val:
            results["origin"] = _field(val, 0.85)
            break

    # ── Storage conditions ───────────────────────────────────────────────────
    for kw in ["storage", "store", "conservation", "keep in", "stockage", "conserver"]:
        val = _line_after(text, kw)
        if val:
            results["storage_conditions"] = _field(val, 0.80)
            break

    # ── Brand / Manufacturer ─────────────────────────────────────────────────
    for kw in ["brand", "manufacturer", "marque", "fabricant", "produced by", "by "]:
        val = _line_after(text, kw)
        if val:
            results["brand"] = _field(val, 0.75)
            break

    # ── Packaging type ───────────────────────────────────────────────────────
    for kw in ["packaging", "emballage", "pack", "packaged in"]:
        val = _line_after(text, kw)
        if val:
            results["packaging"] = _field(val, 0.75)
            break

    # ── Certifications (keyword presence) ────────────────────────────────────
    cert_keywords = [
        "halal", "kosher", "organic", "bio", "iso", "fda",
        "haccp", "ce ", "brc", "ifs", "fssc",
    ]
    found = [c.strip().upper() for c in cert_keywords if re.search(rf"\b{c}\b", text, re.IGNORECASE)]
    if found:
        results["certifications"] = _field(found, 0.85)

    return results
