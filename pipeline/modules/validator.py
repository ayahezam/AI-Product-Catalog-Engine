"""
Validation module.
Adds per-field confidence scores and detects missing required fields.
"""

_REQUIRED_FIELDS = [
    ("general_info", "product_name"),
    ("general_info", "brand"),
    ("general_info", "origin"),
    ("general_info", "hs_code"),
    ("technical_specs", "ingredients"),
    ("technical_specs", "net_weight"),
    ("pricing", "price"),
    ("pricing", "MOQ"),
    ("pricing", "incoterms"),
    ("logistics", "packaging"),
    ("contacts", "email"),
]


def validate_and_score(merged: dict) -> dict:
    """
    Populate metadata.missing_fields and metadata.overall_confidence.
    Returns the same dict (mutated in-place).
    """
    missing: list[str] = []

    for section, key in _REQUIRED_FIELDS:
        value = merged.get(section, {}).get(key)
        if not value or value == []:
            missing.append(f"{section}.{key}")

    merged["metadata"]["missing_fields"] = missing

    # Overall confidence = average of all per-field scores (0 if none extracted)
    scores = merged["metadata"].get("confidence_score", {})
    if scores:
        merged["metadata"]["overall_confidence"] = round(
            sum(scores.values()) / len(scores), 2
        )
    else:
        merged["metadata"]["overall_confidence"] = 0.0

    # Flag AI-generated fields so the UI can show a warning
    merged["metadata"]["ai_fields"] = [
        dotted
        for dotted, src in merged["metadata"].get("sources", {}).items()
        if src == "ai"
    ]

    return merged
