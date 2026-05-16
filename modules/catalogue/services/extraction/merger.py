"""
Merger module.
Combines regex, rule-based, and AI results with confidence-based merging.
Returns the complete nested JSON structure with alternative candidates for user review.
"""
import copy
import logging

logger = logging.getLogger(__name__)

_EMPTY_OUTPUT = {
    "general_info": {
        "product_name": "",
        "brand": "",
        "origin": "",
        "hs_code": "",
        "certifications": [],
        "expiry_date": "",
    },
    "technical_specs": {
        "ingredients": "",
        "net_weight": "",
        "dimensions": "",
        "storage_conditions": "",
    },
    "logistics": {
        "packaging": "",
        "units_per_carton": "",
        "units_per_pallet": "",
    },
    "pricing": {
        "price": "",
        "currency": "",
        "incoterms": "",
        "MOQ": "",
    },
    "description": {
        "text": "",
        "key_features": [],
        "marketing": "",
        "ai_generated": False,
    },
    "contacts": {
        "email": "",
        "phone": "",
        "website": "",
    },
    "metadata": {
        "confidence_score": {},
        "missing_fields": [],
        "sources": {},
        "field_candidates": {},
    },
}

_REGEX_MAP = {
    "net_weight": ("technical_specs", "net_weight"),
    "email": ("contacts", "email"),
    "phone": ("contacts", "phone"),
    "website": ("contacts", "website"),
    "hs_code": ("general_info", "hs_code"),
    "dimensions": ("technical_specs", "dimensions"),
    "price": ("pricing", "price"),
}

_RULE_MAP = {
    "ingredients": ("technical_specs", "ingredients"),
    "origin": ("general_info", "origin"),
    "storage_conditions": ("technical_specs", "storage_conditions"),
    "brand": ("general_info", "brand"),
    "certifications": ("general_info", "certifications"),
    "packaging": ("logistics", "packaging"),
    "weight_by_keyword": ("technical_specs", "net_weight"),
    "expiry_date": ("general_info", "expiry_date"),
}


def merge_results(regex_fields: dict, rule_fields: dict, ai_fields: dict, ocr_confidence: float = 1.0, multi_image_data: dict | None = None) -> dict:
    """
    Confidence-based merge with candidate tracking, OCR weighting, and multi-image consistency.

    For each field, collect all candidates from regex, rules, and AI.
    Select the highest confidence candidate based on OCR quality.
    Return alternative candidates if confidence differs or values differ.

    Args:
        regex_fields: Regex-extracted fields
        rule_fields: Rule-based extracted fields
        ai_fields: AI-extracted fields
        ocr_confidence: 0.0-1.0 OCR quality (reduces regex/rule confidence)
        multi_image_data: Dict with per-image extraction results for consistency checking

    Returns dict with:
    - Selected values (highest confidence per field)
    - Metadata including field_candidates for user review (JSON-safe format)
    """
    merged = copy.deepcopy(_EMPTY_OUTPUT)
    field_candidates: dict[str, list] = {}
    consistency_flags: dict[str, dict] = {}

    # Collect ALL fields from all sources to build complete candidate lists
    all_fields = set()
    all_fields.update(_REGEX_MAP.values())
    all_fields.update(_RULE_MAP.values())

    # Also collect AI fields from nested structure
    ai_raw: dict = ai_fields.get("_raw", {})
    for section in ("general_info", "technical_specs", "logistics", "pricing", "contacts"):
        section_data = ai_raw.get(section, {})
        if isinstance(section_data, dict):
            for key in section_data.keys():
                all_fields.add((section, key))

    for section, key in all_fields:
        dotted = f"{section}.{key}"
        candidates: list[tuple] = []

        # Check regex sources (apply OCR confidence discount)
        for regex_field, (regex_sec, regex_key) in _REGEX_MAP.items():
            if (section, key) == (regex_sec, regex_key) and regex_field in regex_fields:
                value = regex_fields[regex_field]["value"]
                conf = regex_fields[regex_field].get("confidence", 0.95)
                conf = conf * ocr_confidence
                candidates.append((value, conf, "regex"))

        # Check rule sources (apply OCR confidence discount)
        for rule_field, (rule_sec, rule_key) in _RULE_MAP.items():
            if (section, key) == (rule_sec, rule_key) and rule_field in rule_fields:
                value = rule_fields[rule_field]["value"]
                conf = rule_fields[rule_field].get("confidence", 0.75)
                conf = conf * ocr_confidence
                candidates.append((value, conf, "rules"))

        # Check AI sources (no OCR discount - AI reads images directly)
        if section in ai_raw and isinstance(ai_raw[section], dict):
            if key in ai_raw[section]:
                value = ai_raw[section][key]
                if value and value != [] and value != "":
                    candidates.append((value, 0.70, "ai"))

        # Deduplicate candidates
        deduplicated: dict[str, tuple] = {}
        for value, conf, source in candidates:
            value_key = str(value).lower() if isinstance(value, str) else str(value)
            if value_key not in deduplicated or conf > deduplicated[value_key][1]:
                deduplicated[value_key] = (value, conf, source)

        candidates = list(deduplicated.values())

        # Check multi-image consistency
        if multi_image_data and dotted in multi_image_data:
            consistency_info = multi_image_data[dotted]
            consistency_flags[dotted] = consistency_info
            if consistency_info.get("consistent"):
                best_conf = max(c[1] for c in candidates) if candidates else 0
                if best_conf > 0:
                    candidates = [(c[0], min(0.99, c[1] * 1.1), c[2]) for c in candidates]

        # Store all candidates and select best
        if candidates:
            field_candidates[dotted] = candidates

            best_value, best_conf, best_source = max(candidates, key=lambda x: x[1])

            merged[section][key] = best_value
            merged["metadata"]["confidence_score"][dotted] = round(best_conf, 2)
            merged["metadata"]["sources"][dotted] = best_source

    # Store field candidates for UI (JSON-safe format)
    safe_candidates = {}
    for dotted, candidates in field_candidates.items():
        if len(candidates) == 1:
            continue

        regex_candidates = [c for c in candidates if c[2] == "regex"]
        ai_candidates = [c for c in candidates if c[2] == "ai"]

        if regex_candidates and ai_candidates:
            regex_value = str(regex_candidates[0][0]).lower().strip()
            ai_value = str(ai_candidates[0][0]).lower().strip()
            if regex_value == ai_value:
                continue

        if len(candidates) > 1:
            safe_candidates[dotted] = [
                {
                    "value": str(c[0]),
                    "confidence": round(c[1], 2),
                    "source": c[2]
                }
                for c in candidates
            ]

    merged["metadata"]["field_candidates"] = safe_candidates
    merged["metadata"]["consistency_flags"] = consistency_flags

    return merged
