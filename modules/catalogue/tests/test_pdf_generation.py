"""
ExportConnect — PDF generation tests.
Tests that require WeasyPrint system libraries (GTK/Pango) are marked
with skipif to allow the template-only tests to pass without GTK installed.
"""

import pytest
from pathlib import Path

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

# Check if WeasyPrint can load (requires GTK system libraries)
_weasyprint_available = True
try:
    from weasyprint import HTML
except (OSError, ImportError):
    _weasyprint_available = False

weasyprint_required = pytest.mark.skipif(
    not _weasyprint_available,
    reason="WeasyPrint requires GTK3/Pango system libraries (not installed)"
)


@weasyprint_required
@pytest.mark.asyncio
async def test_product_sheet_pdf_generated_not_empty(sample_assembled_data):
    """Call generate_product_sheet_pdf with sample data. Assert non-empty bytes."""
    from modules.catalogue.services.pdf.generator import generate_product_sheet_pdf

    pdf_bytes = await generate_product_sheet_pdf(sample_assembled_data)

    assert pdf_bytes is not None
    assert len(pdf_bytes) > 5000, f"PDF too small: {len(pdf_bytes)} bytes"


def test_all_10_sections_present_in_pdf(sample_assembled_data):
    """Render product_sheet.html. Assert all 10 section headers present."""
    # Use the generator's pre-configured Jinja2 env (has default_missing filter)
    from modules.catalogue.services.pdf.generator import _jinja_env
    template = _jinja_env.get_template("product_sheet.html")

    html = template.render(**sample_assembled_data)

    section_headers = [
        "Executive Summary",
        "General Information",
        "Technical Specifications",
        "Key Buyer Benefits",
        "Why Source From Algeria?",
        "Quality & Compliance",
        "Certifications & Labels",
        "ESG & Traceability",
        "Logistics & Packaging",
        "Commercial Conditions",
    ]

    for header in section_headers:
        assert header in html, f"Section '{header}' not found in rendered HTML"


def test_missing_field_shows_not_provided(sample_assembled_data):
    """Pass None for composition. Assert 'Not provided' appears."""
    from modules.catalogue.services.pdf.generator import _jinja_env
    template = _jinja_env.get_template("product_sheet.html")

    data = dict(sample_assembled_data)
    data["composition"] = None

    html = template.render(**data)

    assert 'class="missing-field"' in html, "Missing field indicator class not found"
    assert "Not provided" in html, "'Not provided' text not found"


def test_sensitive_fields_appear_in_pdf(sample_assembled_data):
    """Pass moq and price_indicative. Assert both appear in rendered HTML."""
    from modules.catalogue.services.pdf.generator import _jinja_env
    template = _jinja_env.get_template("product_sheet.html")

    data = dict(sample_assembled_data)
    data["moq"] = "500 units"
    data["price_indicative"] = "12 USD/kg"

    html = template.render(**data)

    assert "500 units" in html, "MOQ value not found in rendered HTML"
    assert "12 USD/kg" in html, "Price value not found in rendered HTML"


@weasyprint_required
@pytest.mark.asyncio
async def test_full_catalogue_pdf_generated(sample_assembled_data):
    """Generate full catalogue with company + 2 products. Assert large PDF."""
    from modules.catalogue.services.pdf.generator import generate_full_catalogue_pdf

    company_data = {k: v for k, v in sample_assembled_data.items() if k.startswith("company_")}
    company_data.update({
        "generation_timestamp": sample_assembled_data["generation_timestamp"],
        "generation_year": sample_assembled_data["generation_year"],
        "compliance_score": sample_assembled_data["compliance_score"],
        "logo_path": "",
    })

    # Create two product datasets
    product1 = dict(sample_assembled_data)
    product2 = dict(sample_assembled_data)
    product2["product_name_en"] = "Organic Olive Oil — Premium"
    product2["product_sku"] = "HVOO-PR-1000"

    pdf_bytes = await generate_full_catalogue_pdf(
        company_data=company_data,
        products_data=[product1, product2],
        overall_compliance={
            "score": 85,
            "flags": [],
            "blocking_issues": [],
            "market_gaps": {},
            "cert_verification_results": [],
            "passed": True,
        },
    )

    assert pdf_bytes is not None
    assert len(pdf_bytes) > 10000, f"Full catalogue PDF too small: {len(pdf_bytes)} bytes"
