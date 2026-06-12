"""
ExportConnect — PDF generator using WeasyPrint + Jinja2.
Renders HTML templates and converts to professional A4 PDF documents.
"""

import json
import re
import time
from pathlib import Path
from typing import Any

import structlog
from jinja2 import Environment, FileSystemLoader
from markupsafe import Markup
from weasyprint import HTML, CSS

logger = structlog.get_logger(__name__)

# Template and CSS paths
_TEMPLATES_DIR = Path(__file__).parent / "templates"
_CSS_PATH = Path(__file__).parent / "catalogue.css"

# Jinja2 environment
_jinja_env = Environment(
    loader=FileSystemLoader(str(_TEMPLATES_DIR)),
    autoescape=True,
)


def default_missing(value, text="Not provided"):
    """
    Standardizes the rendering of missing data in templates.
    Never leave a table cell or card empty.
    """
    if value is None or value == "" or value == [] or value == {}:
        return Markup(f'<span class="missing-field">{text}</span>')
    return value

def is_empty(value):
    if value is None:
        return True
    return str(value).strip().lower() in (
        '', 'none', 'n/a', 'na', 'null', '-', 'tbd', 'tbc'
    )

_jinja_env.filters["default_missing"] = default_missing
_jinja_env.filters["is_empty"] = is_empty


class PDFGenerationError(Exception):
    """Raised when PDF generation fails."""
    pass


def strip_compliance_note(text: Any) -> Any:
    if not isinstance(text, str) or not text:
        return text
    # Remove the full compliance warning
    pattern = r'[⚠️⚠]?\s*COMPLIANCE NOTE:.*?publication\.?'
    cleaned = re.sub(pattern, '', text, flags=re.IGNORECASE | re.DOTALL)
    
    # Also strip the leftover leak phrase if it was partially removed before
    LEAK_PHRASE = ". Manual review by a compliance expert is required before publication"
    cleaned = cleaned.replace(LEAK_PHRASE, "").replace("  ", " ").strip()
    return cleaned

def _clean_data_dict(data: dict) -> dict:
    return {k: strip_compliance_note(v) if isinstance(v, str) else v for k, v in data.items()}

def _read_css() -> str:
    """Read the catalogue CSS file."""
    return _CSS_PATH.read_text(encoding="utf-8")


def _render_template(template_name: str, data: dict[str, Any]) -> str:
    """Render a Jinja2 template with the given data."""
    cleaned_data = _clean_data_dict(data)
    template = _jinja_env.get_template(template_name)
    return template.render(**cleaned_data)


async def generate_product_sheet_pdf(assembled_data: dict) -> bytes:
    """
    Renders product_sheet.html with assembled_data via Jinja2.
    Converts to PDF via WeasyPrint HTML class.

    Returns PDF bytes.

    Logs: product_id, page count, duration_ms, file_size_bytes.
    On WeasyPrint error: log full traceback, raise PDFGenerationError.
    """
    product_id = assembled_data.get("id", "unknown")
    start_time = time.time()

    try:
        # Render the product sheet template
        html_content = _render_template("product_sheet.html", assembled_data)
        css_content = _read_css()

        # Build the full HTML with embedded CSS
        full_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <style>{css_content}</style>
</head>
<body>
{html_content}
</body>
</html>"""

        # Convert to PDF
        html_doc = HTML(
            string=full_html,
            base_url=str(_TEMPLATES_DIR),
        )
        pdf_bytes = html_doc.write_pdf()

        duration_ms = int((time.time() - start_time) * 1000)

        logger.info(
            "product_sheet_pdf_generated",
            product_id=product_id,
            duration_ms=duration_ms,
            file_size_bytes=len(pdf_bytes),
        )

        return pdf_bytes

    except Exception as exc:
        logger.error(
            "product_sheet_pdf_generation_failed",
            product_id=product_id,
            error=str(exc),
            exc_info=True,
        )
        raise PDFGenerationError(
            f"Failed to generate product sheet PDF for {product_id}: {exc}"
        ) from exc


async def generate_full_catalogue_pdf(
    company_data: dict,
    products_data: list[dict],
    overall_compliance: dict,
    template_style: str = "default"
) -> bytes:
    """
    Assembles all pages in order:
      cover → company → vision → certifications (if any) →
      [product_sheet × N] → logistics → commercial_conditions → contact_rfq

    Renders each section as HTML, concatenates into one document,
    converts entire catalogue to a single PDF via WeasyPrint.

    Returns PDF bytes.
    """
    start_time = time.time()
    company_name = company_data.get("company_name", "Unknown Company")

    try:
        css_content = _read_css()

        # Build a merged data context for common templates
        common_data = {**company_data}
        if products_data:
            common_data.update({
                k: v for k, v in products_data[0].items()
                if k not in common_data
            })
        common_data.update(overall_compliance)

        # Render each section
        sections_html = []

        # 1. Cover page
        cover_html = _render_template("cover.html", common_data)
        sections_html.append(cover_html)

        # 2. Company profile
        company_html = _render_template("company.html", common_data)
        sections_html.append(company_html)

        # 3. Vision & ESG
        vision_html = _render_template("vision.html", common_data)
        sections_html.append(vision_html)

        # 4. Certifications overview is now inline in product sheet.
        # certifications = common_data.get("certifications", [])
        # if certifications and len(certifications) > 0:
        #     certs_html = _render_template("certifications.html", common_data)
        #     sections_html.append(certs_html)

        # 5. Product sheets (one per product)
        for product_data in products_data:
            sheet_html = _render_template("product_sheet.html", product_data)
            sections_html.append(sheet_html)

        # 6. Logistics
        logistics_html = _render_template("logistics.html", common_data)
        sections_html.append(logistics_html)

        # 7. Commercial conditions
        commercial_html = _render_template("commercial_conditions.html", common_data)
        sections_html.append(commercial_html)

        # 7.5 Compliance Alerts
        alerts_html = _render_template("compliance_alerts.html", common_data)
        sections_html.append(alerts_html)

        # 8. Contact & RFQ
        contact_html = _render_template("contact_rfq.html", common_data)
        sections_html.append(contact_html)

        # Concatenate all sections
        all_sections = "\n".join(sections_html)

        # Build the full HTML document
        full_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>{company_name} — Export-Ready B2B Catalogue</title>
    <style>{css_content}</style>
</head>
<body>
{all_sections}
</body>
</html>"""

        # Convert to PDF
        html_doc = HTML(
            string=full_html,
            base_url=str(_TEMPLATES_DIR),
        )
        pdf_bytes = html_doc.write_pdf()

        duration_ms = int((time.time() - start_time) * 1000)

        logger.info(
            "full_catalogue_pdf_generated",
            company_name=company_name,
            products_count=len(products_data),
            duration_ms=duration_ms,
            file_size_bytes=len(pdf_bytes),
        )

        return pdf_bytes

    except Exception as exc:
        logger.error(
            "full_catalogue_pdf_generation_failed",
            company_name=company_name,
            error=str(exc),
            exc_info=True,
        )
        raise PDFGenerationError(
            f"Failed to generate catalogue PDF for {company_name}: {exc}"
        ) from exc
