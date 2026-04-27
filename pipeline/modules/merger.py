"""
Merger module.
Combines regex, rule-based, and AI results with priority:
  regex (0.95+)  >  rules (0.75-0.85)  >  AI (0.70)
Returns the final nested JSON structure plus metadata.
"""
import copy

_EMPTY_OUTPUT = {
    "general_info": {
        "product_name": "",
        "brand": "",
        "origin": "",
        "hs_code": "",
        "certifications": [],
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
    },
    "metadata": {
        "confidence_score": {},
        "missing_fields": [],
        "sources": {},
    },
}

# Maps flat field names (as returned by extractors) to (section, key) in the schema.
_REGEX_MAP = {
    "net_weight": ("technical_specs", "net_weight"),
    "email": ("contacts", "email"),
    "hs_code": ("general_info", "hs_code"),
    "dimensions": ("technical_specs", "dimensions"),
}

_RULE_MAP = {
    "ingredients": ("technical_specs", "ingredients"),
    "origin": ("general_info", "origin"),
    "storage_conditions": ("technical_specs", "storage_conditions"),
    "brand": ("general_info", "brand"),
    "certifications": ("general_info", "certifications"),
    "packaging": ("logistics", "packaging"),
}


def merge_results(regex_fields: dict, rule_fields: dict, ai_fields: dict) -> dict:
    """
    Priority merge: AI first (lowest), then rules, then regex (highest).
    Returns the complete output dict ready for validation.
    """
    merged = copy.deepcopy(_EMPTY_OUTPUT)

    # 1. AI results (lowest priority — fills base layer)
    ai_raw: dict = ai_fields.get("_raw", {})
    for section in ("general_info", "technical_specs", "logistics", "pricing", "contacts"):
        section_data = ai_raw.get(section, {})
        if not isinstance(section_data, dict):
            continue
        for key, value in section_data.items():
            if value and value != [] and value != "":
                merged[section][key] = value
                dotted = f"{section}.{key}"
                merged["metadata"]["sources"][dotted] = "ai"
                merged["metadata"]["confidence_score"][dotted] = 0.70

    # 2. Rule-based (medium priority — overwrites AI)
    for field, (section, key) in _RULE_MAP.items():
        if field in rule_fields:
            merged[section][key] = rule_fields[field]["value"]
            dotted = f"{section}.{key}"
            merged["metadata"]["sources"][dotted] = "rules"
            merged["metadata"]["confidence_score"][dotted] = rule_fields[field]["confidence"]

    # 3. Regex (highest priority — overwrites everything)
    for field, (section, key) in _REGEX_MAP.items():
        if field in regex_fields:
            merged[section][key] = regex_fields[field]["value"]
            dotted = f"{section}.{key}"
            merged["metadata"]["sources"][dotted] = "regex"
            merged["metadata"]["confidence_score"][dotted] = regex_fields[field]["confidence"]

    return merged
