"""
ExportConnect — Compliance engine tests.
"""

import pytest
from unittest.mock import patch, MagicMock, AsyncMock

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))


@pytest.mark.asyncio
async def test_verified_cert_passes():
    """Mock pypdf to return cert name in extracted text. Assert verified = True."""
    from modules.catalogue.services.compliance.cert_verifier import verify_certification_from_pdf

    mock_page = MagicMock()
    mock_page.extract_text.return_value = (
        "This document certifies that Huileries du Tell has been awarded "
        "the Ecocert organic certification for olive oil production."
    )

    mock_reader = MagicMock()
    mock_reader.pages = [mock_page]

    with patch("services.compliance.cert_verifier.PdfReader", return_value=mock_reader):
        with patch("services.compliance.cert_verifier.Path") as mock_path:
            mock_path.return_value.exists.return_value = True
            result = await verify_certification_from_pdf(
                cert_name="Ecocert",
                cert_pdf_path="/fake/path/ecocert.pdf",
            )

    assert result["verified"] is True
    assert result["cert_name"] == "Ecocert"


@pytest.mark.asyncio
async def test_unverified_cert_fails():
    """Mock pypdf to return unrelated text. Assert verified = False."""
    from modules.catalogue.services.compliance.cert_verifier import verify_certification_from_pdf

    mock_page = MagicMock()
    mock_page.extract_text.return_value = (
        "This is an invoice for office supplies purchased in January 2026."
    )

    mock_reader = MagicMock()
    mock_reader.pages = [mock_page]

    with patch("services.compliance.cert_verifier.PdfReader", return_value=mock_reader):
        with patch("services.compliance.cert_verifier.Path") as mock_path:
            mock_path.return_value.exists.return_value = True
            result = await verify_certification_from_pdf(
                cert_name="Ecocert",
                cert_pdf_path="/fake/path/invoice.pdf",
            )

    assert result["verified"] is False
    assert result["cert_name"] == "Ecocert"


@pytest.mark.asyncio
async def test_forbidden_term_detected(sample_product_dict):
    """Inject a forbidden term into product_data. Assert blocking_issues."""
    from modules.catalogue.services.compliance.engine import run_compliance_check

    product = dict(sample_product_dict)
    product["description_en"] = "Our product is certified organic and 100% natural."

    result = await run_compliance_check(
        product_data=product,
        target_markets=["EU"],
        certifications=[],
    )

    # "certified organic" is in forbidden_terms
    has_forbidden = any("certified organic" in issue.lower() for issue in result["blocking_issues"])
    assert has_forbidden, f"Expected forbidden term in blocking_issues: {result['blocking_issues']}"


@pytest.mark.asyncio
async def test_controlled_allegation_without_cert_fails(sample_product_dict):
    """Include 'Bio' in description without a verified BIO cert. Assert blocking."""
    from modules.catalogue.services.compliance.engine import run_compliance_check

    product = dict(sample_product_dict)
    product["description_en"] = "This is a premium Bio olive oil product."
    product["description_fr"] = "Huile d'olive Bio premium."

    result = await run_compliance_check(
        product_data=product,
        target_markets=["EU"],
        certifications=[
            {
                "name": "SomeOtherCert",
                "certifying_body": "Unknown",
                "status": "Active",
                "document_path": "",
                "verified": False,
            }
        ],
    )

    assert len(result["blocking_issues"]) > 0, "Should have blocking issues for unverified BIO allegation"


@pytest.mark.asyncio
async def test_score_calculation_all_fields_present(sample_product_dict):
    """Pass a complete product_data dict. Assert high score."""
    from modules.catalogue.services.compliance.engine import run_compliance_check

    product = dict(sample_product_dict)

    # Mock cert verification to return verified
    with patch("services.compliance.engine.verify_certification_from_pdf") as mock_verify:
        mock_verify.return_value = {
            "cert_name": "Ecocert",
            "verified": True,
            "extracted_text_preview": "Ecocert certification...",
            "document_checked": "/fake/path.pdf",
        }

        result = await run_compliance_check(
            product_data=product,
            target_markets=["EU", "Gulf"],
            certifications=[
                {
                    "name": "Ecocert",
                    "certifying_body": "Ecocert SA",
                    "status": "Active",
                    "document_path": "/fake/path.pdf",
                    "verified": False,
                },
                {
                    "name": "ISO 22000",
                    "certifying_body": "Bureau Veritas",
                    "status": "Active",
                    "document_path": "/fake/path2.pdf",
                    "verified": False,
                },
            ],
        )

    assert result["score"] >= 70, f"Expected high score, got {result['score']}"
    assert isinstance(result["passed"], bool)


@pytest.mark.asyncio
async def test_market_gap_detected_eu(sample_product_dict):
    """Pass product without hs_code, target EU. Assert market gap."""
    from modules.catalogue.services.compliance.engine import run_compliance_check

    product = dict(sample_product_dict)
    product["hs_code"] = None  # Remove HS code

    result = await run_compliance_check(
        product_data=product,
        target_markets=["EU"],
        certifications=[],
    )

    assert "EU" in result["market_gaps"], f"Expected EU market gap, got {result['market_gaps']}"
    assert "hs_code" in result["market_gaps"]["EU"], f"Expected hs_code missing for EU"
