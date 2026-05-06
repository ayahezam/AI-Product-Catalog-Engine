"""
ExportConnect — Test configuration and fixtures.

pytest-asyncio mode: auto (all async tests run automatically).
"""

import json
import os
import sys
from pathlib import Path

import pytest
import pytest_asyncio

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

# Set test environment variables before importing app modules
os.environ["SECRET_KEY"] = "test-secret-key-for-testing-only"
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./test_catalogue.db"
os.environ["DEBUG"] = "true"


@pytest.fixture
def sample_product_data():
    """Load sample product data from fixture file."""
    fixture_path = Path(__file__).parent / "fixtures" / "sample_product.json"
    with open(fixture_path, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture
def sample_product_dict(sample_product_data):
    """Return a flat product dict suitable for compliance checks."""
    return sample_product_data["product"]


@pytest.fixture
def sample_company_dict(sample_product_data):
    """Return company dict from fixture."""
    return sample_product_data["company"]


@pytest.fixture
def sample_assembled_data(sample_product_data):
    """Return an assembled data dict merging company + product + compliance."""
    company = sample_product_data["company"]
    product = sample_product_data["product"]

    data = {}
    # Company fields
    for k, v in company.items():
        data[f"company_{k}"] = v

    # Product fields
    data.update(product)

    # Add compliance data
    data["compliance_score"] = 85
    data["compliance_flags"] = []
    data["compliance_blocking_issues"] = []
    data["compliance_market_gaps"] = {}
    data["compliance_passed"] = True
    data["cert_verification_results"] = [
        {"cert_name": "Ecocert", "verified": True, "document_checked": ""},
        {"cert_name": "ISO 22000", "verified": True, "document_checked": ""},
    ]

    # Generation metadata
    data["generation_timestamp"] = "2026-04-14T16:00:00+00:00"
    data["generation_year"] = 2026
    data["id"] = "test-product-id"
    data["company_id"] = "test-company-id"
    data["generation_status"] = "draft"

    # Logo path
    data["logo_path"] = ""
    data["company_logo_path"] = ""

    # AI-generated content (mirroring what assembler injects)
    data["commercial_description_en"] = product.get("description_en", "")
    data["ai_photo_analyses"] = []
    data["ai_action_log"] = {}
    data["product_photo_path"] = None
    data["photo_is_ai_generated"] = False
    data["photo_is_placeholder"] = True

    return data
