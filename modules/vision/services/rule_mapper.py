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
    field-name → {value, confidence, source}.
    """
    results: dict[str, dict] = {}

    # ── Ingredients / Composition ─────────────────────────────────────────────
    for kw in ["ingredients", "composition", "ingrédients", "composants", "contains"]:
        val = _line_after(text, kw)
        if val:
            results["ingredients"] = _field(val, 0.80)
            break

    # ── Origin ───────────────────────────────────────────────────────────────
    for kw in ["origin", "made in", "country of origin", "fabriqué en", "origine", "produced in"]:
        val = _line_after(text, kw)
        if val:
            results["origin"] = _field(val, 0.85)
            break
            
    # Heuristic for "PRODUIT [COUNTRY]" or "PRODUCT OF [COUNTRY]"
    if "origin" not in results:
        m = re.search(r"(?i)(?:produit|product of|fabriqué en)\s+([a-z\s]{3,20})", text)
        if m:
            results["origin"] = _field(m.group(1).strip().capitalize(), 0.70)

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
            
    # Heuristic for Brand: First 1-2 words of the first non-empty line
    if "brand" not in results:
        lines = [l.strip() for l in text.split('\n') if l.strip()]
        if lines:
            first_line = lines[0]
            words = first_line.split()
            if words:
                results["brand"] = _field(words[0].title(), 0.50)

    # ── Packaging type ───────────────────────────────────────────────────────
    for kw in ["packaging", "emballage", "pack", "packaged in"]:
        val = _line_after(text, kw)
        if val:
            results["packaging"] = _field(val, 0.75)
            break

    # ── Weight ───────────────────────────────────────────────────────────────
    for kw in ["net weight", "poids net", "peso neto", "netto", "weight", "poids"]:
        val = _line_after(text, kw)
        if val:
            results["net_weight"] = _field(val, 0.90)
            break

    for kw in ["gross weight", "poids brut", "peso bruto"]:
        val = _line_after(text, kw)
        if val:
            results["gross_weight"] = _field(val, 0.85)
            break

    # ── HS Code ──────────────────────────────────────────────────────────────
    for kw in ["hs code", "code sh", "sh code", "tariff code", "nomenclature"]:
        val = _line_after(text, kw)
        if val:
            results["hs_code"] = _field(val, 0.90)
            break
            
    # Regex for HS code (at least 6 digits, possibly dots)
    if "hs_code" not in results:
        m = re.search(r"\b(\d{2}\.\d{2}\.\d{2}(?:\.\d{2,4})?|\d{6,10})\b", text)
        if m:
            results["hs_code"] = _field(m.group(1), 0.70)

    # ── Shelf Life / Expiry ──────────────────────────────────────────────────
    for kw in ["shelf life", "durée de conservation", "best before", "exp date", "expiration"]:
        val = _line_after(text, kw)
        if val:
            results["shelf_life"] = _field(val, 0.85)
            break

    # ── MOQ ──────────────────────────────────────────────────────────────────
    for kw in ["moq", "minimum order", "quantité minimale"]:
        val = _line_after(text, kw)
        if val:
            results["moq"] = _field(val, 0.80)
            break

    # ── Certifications (keyword presence) ────────────────────────────────────
    cert_keywords = [
        "halal", "kosher", "organic", "bio", "iso", "fda",
        "haccp", "ce ", "brc", "ifs", "fssc", "ecocert", "usda"
    ]
    found = [c.strip().upper() for c in cert_keywords if re.search(rf"\b{c}\b", text, re.IGNORECASE)]
    if found:
        results["certifications"] = _field(found, 0.85)

    return results
