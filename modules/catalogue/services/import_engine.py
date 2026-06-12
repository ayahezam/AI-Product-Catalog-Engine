"""
ExportConnect — Bulk Import Engine using Pandas.
Parses Excel files, maps columns to DB fields, and normalizes data.
"""

import io
from typing import Any

import pandas as pd
import structlog
from fastapi import UploadFile

from modules.catalogue.services.normalization import normalize_product_data

logger = structlog.get_logger(__name__)

# Column mapping from expected Excel French headers to DB fields
COLUMN_MAP = {
    "Nom du Produit (FR)": "product_name_fr",
    "Product Name (EN)": "product_name_en",
    "SKU": "product_sku",
    "Code SH": "hs_code",
    "Marque": "brand",
    "Pays d'Origine": "country_of_origin",
    "Composition": "composition",
    "Dimensions": "dimensions",
    "Poids Net": "net_weight",
    "Poids Brut": "gross_weight",
    "Type d'Emballage": "packaging_type",
    "Unités par Carton": "units_per_carton",
    "Incoterms Disponibles": "incoterms_available",
    "Ports de Départ": "departure_ports",
    "Capacité Mensuelle": "monthly_capacity",
    "MOQ": "moq",
    "Devise": "price_currency",
    "Prix Indicatif": "price_indicative",
    "Email Contact Commercial": "commercial_contact_email",
    "Téléphone Contact Commercial": "commercial_contact_phone",
}


async def process_excel_import(file: UploadFile, company_id: str) -> dict[str, Any]:
    """
    Parse an uploaded Excel file, map columns, normalize, and return parsed rows.
    """
    content = await file.read()
    
    try:
        df = pd.read_excel(io.BytesIO(content), engine="openpyxl")
    except Exception as e:
        logger.error("excel_parse_error", error=str(e))
        raise ValueError(f"Could not parse Excel file: {str(e)}")

    # Clean headers (strip whitespace)
    df.columns = df.columns.str.strip()

    valid_rows = []
    errors = []

    for idx, row in df.iterrows():
        row_num = idx + 2  # 1-indexed + header row
        
        # Build raw dict using column map
        raw_dict = {"company_id": company_id}
        for excel_col, db_field in COLUMN_MAP.items():
            if excel_col in df.columns:
                val = row[excel_col]
                # Convert pandas nan/NaT to None
                if pd.isna(val):
                    val = None
                elif isinstance(val, str):
                    val = val.strip()
                raw_dict[db_field] = val

        # Handle JSON fields if they are comma-separated strings
        if raw_dict.get("incoterms_available") and isinstance(raw_dict["incoterms_available"], str):
            raw_dict["incoterms_available"] = [x.strip() for x in raw_dict["incoterms_available"].split(",")]
        
        if raw_dict.get("departure_ports") and isinstance(raw_dict["departure_ports"], str):
            raw_dict["departure_ports"] = [x.strip() for x in raw_dict["departure_ports"].split(",")]

        # Mandatory fields check BEFORE normalization
        if not raw_dict.get("product_name_fr") or not raw_dict.get("product_sku"):
            errors.append(f"Row {row_num}: Missing mandatory 'Nom du Produit (FR)' or 'SKU'")
            continue

        # Run normalization
        try:
            normalized_dict = normalize_product_data(raw_dict)
            valid_rows.append(normalized_dict)
        except Exception as e:
            errors.append(f"Row {row_num}: Normalization error: {str(e)}")

    logger.info(
        "excel_import_processed",
        filename=file.filename,
        total_rows=len(df),
        valid=len(valid_rows),
        errors=len(errors)
    )

    return {
        "valid_rows": valid_rows,
        "errors": errors,
        "total_processed": len(df),
        "total_imported": len(valid_rows),
        "total_failed": len(errors)
    }
