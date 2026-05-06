"""
ExportConnect — Data completeness scoring engine.
Calculates a 0-100 completeness score based on field presence,
categorized into Critical, High-Value, Recommended, and Enrichment tiers.
Used to gate AI generation and display progress in the PDF.
"""

import structlog

logger = structlog.get_logger(__name__)

# ── Field Weight Tiers ───────────────────────────────────────────────────────

CRITICAL_FIELDS = {
    "product_name_fr": 10,
    "product_sku": 10,
    "country_of_origin": 10,
}

HIGH_VALUE_FIELDS = {
    "composition": 7,
    "applicable_norms": 7,
    "quality_norms": 7,
    "hs_code": 7,
    "incoterms_available": 7,
    "departure_ports": 7,
    "certifications": 7,
}

RECOMMENDED_FIELDS = {
    "product_name_en": 4,
    "brand": 4,
    "dimensions": 4,
    "net_weight": 4,
    "shelf_life": 4,
    "storage_conditions": 4,
    "packaging_type": 4,
    "units_per_carton": 4,
    "target_markets": 4,
}

ENRICHMENT_FIELDS = {
    "regulatory_compliance_eu": 2,
    "tests_performed": 2,
    "raw_material_origin": 2,
    "batch_traceability": 2,
    "environmental_impact": 2,
    "social_commitments": 2,
    "packaging_description": 2,
    "cartons_per_pallet": 2,
    "cbm_volume": 2,
}


def _present(data: dict, field: str) -> bool:
    """Check if a field has meaningful data."""
    val = data.get(field)
    if val is None:
        return False
    if isinstance(val, str):
        return len(val.strip()) > 0
    if isinstance(val, (list, dict)):
        return len(val) > 0
    return bool(val)


def calculate_data_completeness(product_data: dict) -> dict:
    """
    Calculate a data completeness score (0-100) and determine
    which AI generation sections can be enabled.

    Returns:
        {
            "score": int (0-100),
            "level": int (0-3),
            "level_label": str,
            "filled_fields": int,
            "total_fields": int,
            "missing_critical": list[str],
            "missing_recommended": list[str],
            "can_generate_description": bool,
            "can_generate_benefits": bool,
            "can_generate_arguments": bool,
            "can_generate_esg": bool,
        }
    """
    score = 0
    filled = 0
    all_fields = {
        **CRITICAL_FIELDS, **HIGH_VALUE_FIELDS,
        **RECOMMENDED_FIELDS, **ENRICHMENT_FIELDS
    }
    total = len(all_fields)
    missing_critical = []
    missing_recommended = []

    # Critical fields
    for field, pts in CRITICAL_FIELDS.items():
        if _present(product_data, field):
            score += pts
            filled += 1
        else:
            missing_critical.append(field)

    # High-value + Recommended fields
    for field, pts in {**HIGH_VALUE_FIELDS, **RECOMMENDED_FIELDS}.items():
        if _present(product_data, field):
            score += pts
            filled += 1
        else:
            missing_recommended.append(field)

    # Enrichment fields
    for field, pts in ENRICHMENT_FIELDS.items():
        if _present(product_data, field):
            score += pts
            filled += 1

    # Normalize to 0-100
    max_score = sum(all_fields.values())
    score = min(100, round((score / max_score) * 100))

    # Determine level
    if score <= 20 or missing_critical:
        if missing_critical:
            level, label = 0, f"Blocked — missing: {', '.join(missing_critical)}"
        else:
            level, label = 0, "Insufficient data"
    elif score <= 50:
        level, label = 1, "Minimal — basic description only"
    elif score <= 75:
        level, label = 2, "Good — full generation enabled"
    else:
        level, label = 3, "Rich — full generation with high confidence"

    all_critical_present = len(missing_critical) == 0

    result = {
        "score": score,
        "level": level,
        "level_label": label,
        "filled_fields": filled,
        "total_fields": total,
        "missing_critical": missing_critical,
        "missing_recommended": missing_recommended[:10],
        "can_generate_description": score >= 21 and all_critical_present,
        "can_generate_benefits": score >= 51 and _present(product_data, "composition"),
        "can_generate_arguments": score >= 51 and (
            _present(product_data, "incoterms_available") or
            _present(product_data, "certifications")
        ),
        "can_generate_esg": score >= 51 and any(
            _present(product_data, f)
            for f in ["raw_material_origin", "batch_traceability",
                      "environmental_impact", "social_commitments"]
        ),
    }

    logger.info(
        "completeness_calculated",
        score=result["score"],
        level=result["level"],
        missing_critical=result["missing_critical"],
    )

    return result
