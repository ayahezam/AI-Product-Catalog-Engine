"""
Rule-based mapping module.
Uses keyword detection + line-following heuristics to extract
ingredients, origin, storage, brand, packaging, expiry, and certifications.
"""
import re


def _line_after(text: str, keyword: str) -> str | None:
    pattern = rf"(?i){re.escape(keyword)}\s*[:\-]?\s*(.+?)(?:\n|$)"
    m = re.search(pattern, text)
    if m:
        value = m.group(1).strip()
        return value if value else None
    return None


def _field(value, confidence: float) -> dict:
    return {"value": value, "confidence": confidence, "source": "rules"}


def extract_rule_fields(text: str) -> dict:
    results: dict[str, dict] = {}

    # ── Ingredients / Composition ─────────────────────────────────────────────
    for kw in ["ingredients", "composition", "ingr\u00e9dients", "composants", "contains", "ingr\u00e9dient"]:
        val = _line_after(text, kw)
        if val:
            results["ingredients"] = _field(val, 0.80)
            break

    # ── Origin / Country of Origin ───────────────────────────────────────────
    for kw in [
        "origin", "made in", "country of origin", "fabriqu\u00e9 en",
        "origine", "produced in", "product of", "produit du",
        "manufactured in", "origine du produit",
    ]:
        val = _line_after(text, kw)
        if val:
            results["origin"] = _field(val, 0.85)
            break

    # ── Storage conditions ───────────────────────────────────────────────────
    for kw in ["storage", "storage conditions", "conservation", "stockage"]:
        val = _line_after(text, kw)
        if val:
            results["storage_conditions"] = _field(val, 0.80)
            break

    # Fallback: "store at", "store in", "keep in" (more specific than bare "store")
    if "storage_conditions" not in results:
        for kw in ["store in", "store at", "keep in", "conserver", "store between"]:
            val = _line_after(text, kw)
            if val:
                results["storage_conditions"] = _field(val, 0.70)
                break

    # ── Brand / Manufacturer ─────────────────────────────────────────────────
    for kw in ["brand", "manufacturer", "marque", "fabricant", "produced by", "distributed by"]:
        val = _line_after(text, kw)
        if val:
            results["brand"] = _field(val, 0.75)
            break

    # ── Packaging type ───────────────────────────────────────────────────────
    for kw in ["packaging", "emballage", "pack", "packaged in", "packaging type"]:
        val = _line_after(text, kw)
        if val:
            results["packaging"] = _field(val, 0.75)
            break

    # ── Net weight (by keyword) ──────────────────────────────────────────────
    for kw in ["net weight", "net wt", "poids net", "net", "weight"]:
        val = _line_after(text, kw)
        if val:
            results["weight_by_keyword"] = _field(val, 0.70)
            break

    # ── Expiry / Best Before ─────────────────────────────────────────────────
    for kw in ["best before", "expiry", "exp", "use by", "BBE", "\u00e0 consommer"]:
        val = _line_after(text, kw)
        if val:
            results["expiry_date"] = _field(val, 0.80)
            break

    # ── Certifications (keyword presence) ────────────────────────────────────
    cert_keywords = [
        "halal", "kosher", "organic", "bio", "iso", "fda",
        "haccp", "brc", "ifs", "fssc",
        "gmp", "gras", "ecocert", "cosmos", "demeter",
        "fair trade", "commerce \u00e9quitable", "msc", "asc",
    ]
    found = [c.strip().upper() for c in cert_keywords if re.search(rf"\b{c}\b", text, re.IGNORECASE)]
    if found:
        results["certifications"] = _field(found, 0.85)

    return results
