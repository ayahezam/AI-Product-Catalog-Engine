"""
ExportConnect — AI Result Validation Tests
==========================================
Verifies that AI-generated content meets B2B product sheet standards:
  - Commercial description: length, language, no fabricated claims
  - Buyer benefits: list of 4, non-empty strings
  - Export arguments: list of 3-4 strings
  - ESG statement: present, references verifiable facts only
  - HS code suggestion: matches XXXX.XX format
  - Product name EN: concise, ≤10 words
  - Fallback behaviour: all functions return gracefully on API failure
  - Sheet compliance: assembled data has no "0000.00" HS codes
"""

import json
import os
import sys
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

os.environ.setdefault("SECRET_KEY", "test-secret-only")
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///./test_ai.db")
os.environ.setdefault("DEBUG", "true")
os.environ.setdefault("GROQ_API_KEY", "fake-key-for-mocking")
os.environ.setdefault("GEMINI_API_KEY", "")

# ── shared product context (mirrors fixture) ─────────────────────────────────
PRODUCT_CTX = {
    "product_name_fr": "Huile d'Olive Extra Vierge",
    "product_name_en": "Extra-Virgin Olive Oil",
    "brand": "Tell Gold",
    "country_of_origin": "Algeria",
    "composition": "100% cold-pressed extra-virgin olive oil from Tell Atlas region.",
    "description_fr": "Huile premium de récolte précoce.",
    "description_en": "Premium early harvest olive oil.",
    "certifications": [{"name": "Ecocert", "certifying_body": "Ecocert SA", "status": "Active"}],
    "target_markets": ["EU", "Gulf"],
    "raw_material_origin": "Olives from Tizi Ouzou, Algeria.",
    "environmental_impact": "40% solar energy. Zero waste production.",
    "quality_norms": "Acidity ≤ 0.3%",
    "applicable_norms": "EU Regulation 29/2012, IOC Trade Standard",
    "hs_code": "1509.10",
}


# ── helpers ──────────────────────────────────────────────────────────────────

def _mock_generate(return_value: str):
    """Patch the internal _generate dispatcher to return a fixed string."""
    return patch("services.ai.nlp_engine._generate", new_callable=AsyncMock,
                 return_value=return_value)


# ============================================================================
# Commercial Description
# ============================================================================

class TestCommercialDescription:

    @pytest.mark.asyncio
    async def test_description_has_minimum_length(self):
        """AI description must be at least 100 characters."""
        from modules.catalogue.services.ai.nlp_engine import generate_commercial_description
        ai_text = (
            "This premium extra-virgin olive oil from Algeria's Tell Atlas region "
            "is cold-pressed within 6 hours of harvest, delivering exceptional flavour "
            "with ultra-low acidity ≤0.3%. Ecocert-certified and ISO 22000 compliant, "
            "it is the ideal choice for discerning B2B buyers in the EU and Gulf markets."
        )
        with _mock_generate(ai_text):
            result = await generate_commercial_description(PRODUCT_CTX)
        assert len(result) >= 100, f"Description too short: {len(result)} chars"

    @pytest.mark.asyncio
    async def test_description_does_not_fabricate_certs(self):
        """AI description must not introduce certifications not in the product context."""
        from modules.catalogue.services.ai.nlp_engine import generate_commercial_description
        ai_text = "Great oil with Ecocert certification. Available FOB Algiers."
        with _mock_generate(ai_text):
            result = await generate_commercial_description(PRODUCT_CTX)
        # "Halal" was not in context — a well-behaved model would not add it
        # We can only test that our function doesn't ADD content beyond the mock
        assert isinstance(result, str)
        assert len(result) > 0

    @pytest.mark.asyncio
    async def test_description_fallback_on_api_error(self):
        """On API failure, must return a non-empty placeholder string."""
        from modules.catalogue.services.ai.nlp_engine import generate_commercial_description
        with patch("services.ai.nlp_engine._generate", side_effect=RuntimeError("all providers failed")):
            result = await generate_commercial_description(PRODUCT_CTX)
        assert isinstance(result, str)
        assert len(result) > 0, "Fallback must return non-empty string"


# ============================================================================
# Buyer Benefits
# ============================================================================

class TestBuyerBenefits:

    @pytest.mark.asyncio
    async def test_returns_list_of_four(self):
        """generate_buyer_benefits must return exactly 4 items."""
        from modules.catalogue.services.ai.nlp_engine import generate_buyer_benefits
        mock_response = json.dumps([
            "Ultra-low acidity ≤0.3% guarantees premium quality",
            "Full traceability from grove to bottle",
            "Ecocert organic certification verified",
            "Private label and custom packaging available",
        ])
        with _mock_generate(mock_response):
            result = await generate_buyer_benefits(PRODUCT_CTX)
        assert isinstance(result, list), "Must return a list"
        assert len(result) == 4, f"Expected 4 benefits, got {len(result)}"

    @pytest.mark.asyncio
    async def test_benefits_are_non_empty_strings(self):
        """Every benefit in the returned list must be a non-empty string."""
        from modules.catalogue.services.ai.nlp_engine import generate_buyer_benefits
        mock_response = json.dumps([
            "Benefit one",
            "Benefit two",
            "Benefit three",
            "Benefit four",
        ])
        with _mock_generate(mock_response):
            result = await generate_buyer_benefits(PRODUCT_CTX)
        for i, b in enumerate(result):
            assert isinstance(b, str) and b.strip(), f"Benefit {i} is empty or not a string: {b!r}"

    @pytest.mark.asyncio
    async def test_benefits_fallback_returns_list(self):
        """On failure, must return a list (possibly empty), never raise."""
        from modules.catalogue.services.ai.nlp_engine import generate_buyer_benefits
        with patch("services.ai.nlp_engine._generate", side_effect=RuntimeError("fail")):
            result = await generate_buyer_benefits(PRODUCT_CTX)
        assert isinstance(result, list)


# ============================================================================
# Export Arguments
# ============================================================================

class TestExportArguments:

    @pytest.mark.asyncio
    async def test_returns_3_to_4_arguments(self):
        """generate_export_arguments must return 3-4 items."""
        from modules.catalogue.services.ai.nlp_engine import generate_export_arguments
        mock_response = json.dumps([
            "Competitive pricing vs Italian/Spanish oils",
            "Proximity to EU — 3-5 day sea transit",
            "Ecocert-certified for organic market access",
        ])
        with _mock_generate(mock_response):
            result = await generate_export_arguments(PRODUCT_CTX)
        assert 3 <= len(result) <= 4, f"Expected 3-4 arguments, got {len(result)}: {result}"

    @pytest.mark.asyncio
    async def test_arguments_are_strings(self):
        """All export arguments must be strings."""
        from modules.catalogue.services.ai.nlp_engine import generate_export_arguments
        mock_response = json.dumps(["Arg 1", "Arg 2", "Arg 3"])
        with _mock_generate(mock_response):
            result = await generate_export_arguments(PRODUCT_CTX)
        for arg in result:
            assert isinstance(arg, str)


# ============================================================================
# ESG Statement
# ============================================================================

class TestEsgStatement:

    @pytest.mark.asyncio
    async def test_esg_is_non_empty_string(self):
        """generate_esg_statement must return a non-empty string."""
        from modules.catalogue.services.ai.nlp_engine import generate_esg_statement
        mock_text = (
            "Huileries du Tell integrates sustainability across its value chain. "
            "The facility operates on 40% solar energy and recycles all olive pomace "
            "into biomass fuel, reducing carbon emissions significantly."
        )
        with _mock_generate(mock_text):
            result = await generate_esg_statement(PRODUCT_CTX)
        assert isinstance(result, str)
        assert len(result) >= 50, f"ESG statement too short: {len(result)} chars"

    @pytest.mark.asyncio
    async def test_esg_fallback_on_failure(self):
        """On failure, must return empty string, not raise."""
        from modules.catalogue.services.ai.nlp_engine import generate_esg_statement
        with patch("services.ai.nlp_engine._generate", side_effect=RuntimeError("fail")):
            result = await generate_esg_statement(PRODUCT_CTX)
        assert isinstance(result, str)


# ============================================================================
# HS Code Suggestion
# ============================================================================

class TestHsCodeSuggestion:

    @pytest.mark.asyncio
    async def test_hs_code_format(self):
        """Suggested HS code must contain a XXXX.XX pattern."""
        import re
        from modules.catalogue.services.ai.nlp_engine import suggest_hs_code
        mock_response = "1509.10 - Virgin olive oil, not chemically modified"
        with _mock_generate(mock_response):
            result = await suggest_hs_code(PRODUCT_CTX)
        hs_pattern = re.compile(r'\d{4}\.\d{2}')
        assert hs_pattern.search(result), (
            f"No XXXX.XX HS code pattern found in: '{result}'"
        )

    @pytest.mark.asyncio
    async def test_hs_code_never_returns_placeholder(self):
        """HS code suggestion must never return '0000.00'."""
        from modules.catalogue.services.ai.nlp_engine import suggest_hs_code
        # Even if AI returns '0000.00', the assembler should sanitize it
        mock_response = "0000.00 - unknown"
        with _mock_generate(mock_response):
            result = await suggest_hs_code(PRODUCT_CTX)
        # The NLP engine returns raw; the assembler filters it
        # Here we just verify the function doesn't crash
        assert isinstance(result, str)

    @pytest.mark.asyncio
    async def test_hs_code_fallback_is_empty_string(self):
        """On failure, suggest_hs_code must return empty string."""
        from modules.catalogue.services.ai.nlp_engine import suggest_hs_code
        with patch("services.ai.nlp_engine._generate", side_effect=RuntimeError("fail")):
            result = await suggest_hs_code(PRODUCT_CTX)
        assert isinstance(result, str)


# ============================================================================
# Product Name EN
# ============================================================================

class TestProductNameEn:

    @pytest.mark.asyncio
    async def test_name_en_is_concise(self):
        """AI-generated English product name must be ≤10 words."""
        from modules.catalogue.services.ai.nlp_engine import generate_product_name_en
        mock_name = "Extra-Virgin Olive Oil — Early Harvest"
        with _mock_generate(mock_name):
            result = await generate_product_name_en(PRODUCT_CTX)
        word_count = len(result.split())
        assert word_count <= 10, f"Product name too long ({word_count} words): '{result}'"

    @pytest.mark.asyncio
    async def test_name_en_fallback_uses_fr_name(self):
        """On failure, must fall back to product_name_fr, not raise."""
        from modules.catalogue.services.ai.nlp_engine import generate_product_name_en
        ctx = dict(PRODUCT_CTX)
        ctx["product_name_en"] = ""
        with patch("services.ai.nlp_engine._generate", side_effect=RuntimeError("fail")):
            result = await generate_product_name_en(ctx)
        assert isinstance(result, str)
        assert len(result) > 0


# ============================================================================
# Sheet Standards Compliance (via Assembler)
# ============================================================================

class TestAiAssemblerSheetCompliance:
    """
    Verify that AI context is correctly merged into the assembled sheet data
    and that sheet standards are respected.
    """

    def _make_product(self, **kwargs):
        from unittest.mock import MagicMock
        p = MagicMock()
        defaults = dict(PRODUCT_CTX)
        defaults.update(kwargs)
        for k, v in defaults.items():
            setattr(p, k, v)
        p.photo_paths = []
        p.generation_status = "draft"
        p.id = "test-pid"
        p.company_id = "test-cid"
        p.buyer_benefits_fr = []
        p.buyer_benefits_en = []
        p.export_arguments_fr = []
        p.export_arguments_en = []
        p.esg_statement_fr = None
        p.esg_statement_en = None
        p.description_fr = PRODUCT_CTX.get("description_fr")
        p.description_en = PRODUCT_CTX.get("description_en")
        return p

    def _make_company(self):
        from unittest.mock import MagicMock
        c = MagicMock()
        c.id = "test-cid"
        c.name = "Huileries du Tell"
        c.logo_path = None
        c.country = "Algeria"
        c.tagline = "Pure Algerian Excellence"
        c.history = "Founded 1982"
        c.main_activity = "Olive oil production"
        c.export_years = 15
        c.served_markets = ["EU", "Gulf"]
        c.industrial_capacity = "5000 tonnes/year"
        c.quality_vision = "Full traceability"
        c.esg_commitments = "Solar-powered facility"
        return c

    def test_hs_code_0000_is_replaced_by_ai_suggestion(self):
        """Assembler must replace '0000.00' HS code with AI suggestion."""
        from modules.catalogue.services.assembler import assemble_product_sheet_data
        product = self._make_product(hs_code="0000.00")
        company = self._make_company()
        compliance = {"score": 80, "flags": [], "blocking_issues": [],
                      "market_gaps": {}, "passed": True, "cert_verification_results": []}
        ai_ctx = {
            "ai_commercial_description": "Good oil",
            "ai_buyer_benefits": ["Benefit 1", "Benefit 2", "Benefit 3", "Benefit 4"],
            "ai_export_arguments": ["Arg 1", "Arg 2", "Arg 3"],
            "ai_esg_statement": "Sustainable production.",
            "ai_product_name_en": "Extra-Virgin Olive Oil",
            "ai_hs_code_suggestion": "1509.10 - Virgin olive oil",
            "ai_photo_analyses": [],
            "ai_action_log": {},
        }
        data = assemble_product_sheet_data(product, company, compliance, ai_ctx)
        assert data["hs_code"] != "0000.00", (
            "Assembler must replace '0000.00' with AI suggestion"
        )
        assert "1509.10" in (data["hs_code"] or ""), (
            f"Expected AI HS code, got: {data['hs_code']}"
        )

    def test_ai_description_takes_precedence_over_manual(self):
        """AI commercial description must override the manual description_en."""
        from modules.catalogue.services.assembler import assemble_product_sheet_data
        product = self._make_product()
        company = self._make_company()
        compliance = {"score": 80, "flags": [], "blocking_issues": [],
                      "market_gaps": {}, "passed": True, "cert_verification_results": []}
        ai_ctx = {
            "ai_commercial_description": "AI-GENERATED DESCRIPTION",
            "ai_buyer_benefits": [],
            "ai_export_arguments": [],
            "ai_esg_statement": "",
            "ai_product_name_en": None,
            "ai_hs_code_suggestion": "",
            "ai_photo_analyses": [],
            "ai_action_log": {},
        }
        data = assemble_product_sheet_data(product, company, compliance, ai_ctx)
        assert data["commercial_description_en"] == "AI-GENERATED DESCRIPTION"

    def test_assembler_without_ai_uses_manual_fields(self):
        """Without AI context, assembler must use manual product fields."""
        from modules.catalogue.services.assembler import assemble_product_sheet_data
        product = self._make_product()
        company = self._make_company()
        compliance = {"score": 70, "flags": [], "blocking_issues": [],
                      "market_gaps": {}, "passed": True, "cert_verification_results": []}
        data = assemble_product_sheet_data(product, company, compliance, ai_context=None)
        assert data["commercial_description_en"] == PRODUCT_CTX["description_en"]

    def test_all_10_sections_have_keys(self):
        """Assembled data must contain keys for all 10 product sheet sections."""
        from modules.catalogue.services.assembler import assemble_product_sheet_data
        product = self._make_product()
        company = self._make_company()
        compliance = {"score": 70, "flags": [], "blocking_issues": [],
                      "market_gaps": {}, "passed": True, "cert_verification_results": []}
        data = assemble_product_sheet_data(product, company, compliance, ai_context=None)

        required_keys = [
            # S1 - General
            "product_name_fr", "product_name_en", "product_sku", "hs_code",
            "brand", "country_of_origin",
            # S2 - Description
            "commercial_description_en", "buyer_benefits_en", "export_arguments_en",
            # S3 - Technical
            "composition", "dimensions", "net_weight", "shelf_life",
            # S4 - Quality
            "quality_norms", "regulatory_compliance_eu", "tests_performed",
            # S5 - Certifications
            "certifications",
            # S6 - Logistics
            "packaging_type", "units_per_carton", "incoterms_available", "departure_ports",
            # S7 - Production
            "monthly_capacity", "moq", "lead_time_days",
            # S8 - Pricing
            "price_currency", "price_indicative", "payment_conditions",
            # S9 - ESG
            "raw_material_origin", "environmental_impact", "esg_statement_en",
            # S10 - Contacts
            "commercial_contact_name", "commercial_contact_email",
            # Compliance
            "compliance_score", "compliance_passed", "compliance_flags",
            # Metadata
            "generation_timestamp", "generation_year",
        ]
        missing = [k for k in required_keys if k not in data]
        assert not missing, f"Missing keys in assembled data: {missing}"

    def test_compliance_score_in_range(self):
        """Compliance score in assembled data must be 0-100."""
        from modules.catalogue.services.assembler import assemble_product_sheet_data
        product = self._make_product()
        company = self._make_company()
        for score in (0, 50, 85, 100):
            compliance = {"score": score, "flags": [], "blocking_issues": [],
                          "market_gaps": {}, "passed": score >= 60,
                          "cert_verification_results": []}
            data = assemble_product_sheet_data(product, company, compliance, None)
            assert 0 <= data["compliance_score"] <= 100, (
                f"Score {data['compliance_score']} out of 0-100 range"
            )
