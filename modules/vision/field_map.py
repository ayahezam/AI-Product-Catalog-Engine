"""
ExportConnect — Extraction-to-Catalogue Field Mapping.

EXTRACTION_TO_CATALOGUE_MAP:
    Maps every field the vision/extraction pipeline can return
    (keys from ai_structurer.py / validator.py / merger.py)
    to the corresponding catalogue form field name
    (the `name=` attributes in frontend/form.html).

    Value = catalogue field name (str), or None if no catalogue equivalent.

REQUIRED_FIELDS:
    Fields that must be present after extraction.
    If missing, the frontend shows a yellow warning banner before
    the user proceeds to Phase 2 (catalogue form).
    Not a hard block — user can still proceed.
"""

# ---------------------------------------------------------------------------
# General / identification fields
# ---------------------------------------------------------------------------
EXTRACTION_TO_CATALOGUE_MAP: dict[str, str | None] = {
    # Core identification
    "general_info.product_name":    "product_name_fr",
    "general_info.brand":           "brand",
    "general_info.origin":          "country_of_origin",
    "general_info.hs_code":         "hs_code",
    "general_info.certifications":  "certifications",       # JSON list

    # Technical specs
    "technical_specs.ingredients":          "composition",
    "technical_specs.net_weight":           "net_weight",
    "technical_specs.dimensions":          "dimensions",
    "technical_specs.storage_conditions":  "storage_conditions",

    # Logistics
    "logistics.packaging":          "packaging_description",
    "logistics.units_per_carton":   "units_per_carton",
    "logistics.units_per_pallet":   "cartons_per_pallet",   # closest match

    # Pricing
    "pricing.price":       "price_indicative",
    "pricing.currency":    "price_currency",
    "pricing.incoterms":   "incoterms_available",           # JSON list
    "pricing.MOQ":         "moq",

    # Contacts
    "contacts.email":    "commercial_contact_email",
    "contacts.phone":    "commercial_contact_phone",
    "contacts.website":  None,                              # no catalogue field

    # Description / enrichment section (added by enricher.py)
    "description.text":          "description_fr",
    "description.marketing":     "esg_statement_fr",        # closest match
    "description.key_features":  "buyer_benefits_fr",       # JSON list

    # ── Flat fields (some extractors return these without section prefix) ──
    "product_name":        "product_name_fr",
    "brand":               "brand",
    "description":         "description_fr",
    "composition":         "composition",
    "weight":              "net_weight",
    "net_weight":          "net_weight",
    "gross_weight":        "gross_weight",
    "dimensions":          "dimensions",
    "volume":              "net_weight",                    # approximate
    "barcode":             "product_sku",                   # barcode → SKU
    "hs_code":             "hs_code",
    "batch_number":        None,                            # no catalogue field
    "lot_number":          None,                            # no catalogue field
    "expiry_date":         "shelf_life",                    # closest match
    "storage":             "storage_conditions",
    "storage_conditions":  "storage_conditions",
    "temperature":         "storage_conditions",            # merged into storage
    "packaging":           "packaging_description",
    "packaging_description": "packaging_description",
    "packaging_type":      "packaging_type",
    "units_per_carton":    "units_per_carton",
    "carton_dimensions":   "dimensions",                    # closest match
    "carton_weight":       "gross_weight",
    "certifications":      "certifications",
    "regulatory_eu":       "regulatory_compliance_eu",
    "regulatory_usa":      "regulatory_compliance_usa",
    "regulatory_other":    "regulatory_compliance_other",
    "origin_country":      "country_of_origin",
    "manufacturing_date":  None,                            # no catalogue field
    "shelf_life":          "shelf_life",
    "ingredients":         "composition",
    "allergens":           "composition",                   # append to composition
    "nutritional_info":    None,                            # no catalogue field
    "ph_value":            "applicable_norms",              # append to norms
    "viscosity":           None,                            # no catalogue field
    "color":               None,                            # no catalogue field
    "odor":                None,                            # no catalogue field
    "appearance":          None,                            # no catalogue field
    "usage_instructions":  None,                            # no catalogue field
    "warnings":            None,                            # no catalogue field
    "contact_info":        "commercial_contact_name",       # closest match
}

# ---------------------------------------------------------------------------
# Required fields — missing ones trigger a warning banner in the UI
# (not a hard block; user can still proceed to the catalogue form)
# ---------------------------------------------------------------------------
REQUIRED_FIELDS: list[str] = [
    "general_info.product_name",   # product name is mandatory for catalogue
    "general_info.brand",          # brand is mandatory
    "general_info.hs_code",        # HS code is needed for compliance checks
]

# Flat-key aliases of the above (for pipelines that don't use section prefixes)
REQUIRED_FIELDS_FLAT: list[str] = [
    "product_name",
    "brand",
    "hs_code",
]
