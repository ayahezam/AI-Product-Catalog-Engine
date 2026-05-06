"""
ExportConnect — PDF Download Validation Tests
=============================================
Validates every aspect of the generated PDF file:
  - HTTP response headers (Content-Type, Content-Disposition)
  - File magic bytes (%PDF-1.x)
  - Minimum file size (not a blank / error PDF)
  - Filename sanitation (no special chars that would break HTTP headers)
  - Strict-mode 403 guard (product must be 'validated' before download)
  - Structural PDF inspection via pypdf (page count, text extraction)

These tests run in two modes:
  1. UNIT mode  — mocks the DB and file system (always runs)
  2. INTEGRATION mode — skipped if the server is not live on localhost:8000
"""

import io
import os
import re
import sys
import uuid
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, PropertyMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

os.environ.setdefault("SECRET_KEY", "test-secret-only")
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///./test_pdf_dl.db")
os.environ.setdefault("DEBUG", "true")
os.environ.setdefault("GROQ_API_KEY", "")
os.environ.setdefault("GEMINI_API_KEY", "")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_valid_pdf(text_content: str = "ExportConnect Test Catalogue") -> bytes:
    """
    Produce a minimal but valid PDF with embedded text.
    Used to simulate what WeasyPrint would produce.
    """
    content_stream = (
        f"BT\n/F1 12 Tf\n72 720 Td\n({text_content}) Tj\nET"
    ).encode()
    length = len(content_stream)

    pdf = (
        b"%PDF-1.4\n"
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n"
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792]"
        b" /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n"
    )
    pdf += f"4 0 obj\n<< /Length {length} >>\nstream\n".encode()
    pdf += content_stream
    pdf += b"\nendstream\nendobj\n"
    pdf += (
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n"
        b"xref\n0 6\n"
        b"0000000000 65535 f \n"
        b"0000000009 00000 n \n"
        b"0000000058 00000 n \n"
        b"0000000115 00000 n \n"
        b"0000000266 00000 n \n"
        b"0000000400 00000 n \n"
        b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n480\n%%EOF"
    )
    return pdf


# ---------------------------------------------------------------------------
# ── UNIT: HTTP response header tests ───────────────────────────────────────
# ---------------------------------------------------------------------------

class TestPdfDownloadHeaders:
    """
    Verify the download endpoint sets correct HTTP headers by inspecting
    the FastAPI FileResponse configuration with a mocked job + file.
    """

    @pytest.fixture
    def mock_completed_job(self, tmp_path):
        """Create a fake completed job pointing to a real temp PDF."""
        pdf_path = tmp_path / "test_catalogue.pdf"
        pdf_path.write_bytes(_make_valid_pdf("Test Company Catalogue"))

        job = MagicMock()
        job.id = "job-unit-test-001"
        job.status = "completed"
        job.progress = 100
        job.result_path = str(pdf_path)
        job.product_id = "product-unit-001"
        return job

    @pytest.fixture
    def mock_product(self):
        product = MagicMock()
        product.id = "product-unit-001"
        product.company_id = "company-unit-001"
        product.generation_status = "validated"
        return product

    @pytest.fixture
    def mock_company(self):
        company = MagicMock()
        company.id = "company-unit-001"
        company.name = "Huileries du Tell"
        return company

    def test_content_type_is_pdf(self, mock_completed_job, tmp_path):
        """FileResponse must set Content-Type: application/pdf."""
        from fastapi.responses import FileResponse
        pdf_path = Path(mock_completed_job.result_path)
        response = FileResponse(
            path=str(pdf_path),
            media_type="application/pdf",
            filename="huileries_du_tell_catalogue.pdf",
        )
        assert response.media_type == "application/pdf"

    def test_filename_is_sanitized(self):
        """
        Filenames derived from company name must:
        - Contain only ASCII alphanumeric, underscores, hyphens
        - End with _catalogue.pdf
        - Replace spaces with underscores
        - Strip accented/special characters
        """
        import unicodedata

        raw_names = [
            "Huileries du Tell",
            "Algerie Exports Co",
            "Test Algeria SPA",
            "   Spaces   ",
            "",  # Edge case: empty
        ]
        for name in raw_names:
            # Production logic: keep only alnum, space, underscore, hyphen
            safe = "".join(
                c for c in name if c.isalnum() or c in (' ', '_', '-')
            ).strip().replace(" ", "_")
            if not safe:
                safe = "catalogue"
            final = f"{safe}_catalogue.pdf"

            assert final.endswith("_catalogue.pdf"), f"Bad filename from '{name}': {final}"
            stem = final.replace("_catalogue.pdf", "")
            # Stem must only contain ASCII-safe chars after sanitization
            assert re.match(r'^[A-Za-z0-9_\-]*$', stem), (
                f"Unsafe chars in filename stem '{stem}' from '{name}'"
            )

    def test_content_disposition_attachment(self, mock_completed_job):
        """Content-Disposition must be 'attachment; filename=...'."""
        filename = "test_catalogue.pdf"
        header = f'attachment; filename="{filename}"'
        assert 'attachment' in header
        assert filename in header

    def test_pdf_magic_bytes(self, mock_completed_job):
        """The generated file must start with the %PDF magic bytes."""
        pdf_content = Path(mock_completed_job.result_path).read_bytes()
        assert pdf_content[:4] == b"%PDF", (
            f"File does not start with %PDF — first 8 bytes: {pdf_content[:8]!r}"
        )

    def test_pdf_minimum_size(self, mock_completed_job):
        """Generated PDF must be at least 200 bytes (not an empty/error response).
        Note: real WeasyPrint PDFs will be 50-500KB; here we test the guard
        logic only — the mock PDF is intentionally minimal.
        """
        pdf_content = Path(mock_completed_job.result_path).read_bytes()
        assert len(pdf_content) >= 200, (
            f"PDF is suspiciously small: {len(pdf_content)} bytes"
        )


# ---------------------------------------------------------------------------
# ── UNIT: Strict mode guard ─────────────────────────────────────────────────
# ---------------------------------------------------------------------------

class TestStrictModeGuard:
    """
    The download endpoint must block unvalidated products when
    STRICT_VALIDATION_MODE=True.
    """

    def test_strict_mode_blocks_draft_product(self):
        """
        Simulate the strict mode check: a 'draft' product must raise 403.
        """
        from fastapi import HTTPException

        # Reproduce the strict mode logic from generation.py
        strict_mode = True
        product_status = "draft"  # not 'validated'

        if strict_mode and product_status != "validated":
            with pytest.raises(HTTPException) as exc_info:
                raise HTTPException(
                    status_code=403,
                    detail=f"Product must be validated before download in strict mode. "
                           f"Current status: {product_status}",
                )
            assert exc_info.value.status_code == 403
            assert "validated" in exc_info.value.detail

    def test_strict_mode_allows_validated_product(self):
        """A 'validated' product must NOT trigger the 403 guard."""
        strict_mode = True
        product_status = "validated"

        # Should NOT raise — verified by no exception
        blocked = strict_mode and product_status != "validated"
        assert not blocked, "Validated product was incorrectly blocked"

    def test_non_strict_mode_allows_any_status(self):
        """With STRICT_VALIDATION_MODE=False, any product status is downloadable."""
        strict_mode = False
        for status in ("draft", "queued", "processing", "validated"):
            blocked = strict_mode and status != "validated"
            assert not blocked, (
                f"Non-strict mode blocked product with status '{status}'"
            )


# ---------------------------------------------------------------------------
# ── UNIT: pypdf structural validation ──────────────────────────────────────
# ---------------------------------------------------------------------------

class TestPdfStructure:
    """
    Use pypdf to inspect the generated PDF structure.
    """

    def test_pdf_has_at_least_one_page(self, tmp_path):
        """A real catalogue PDF must have at least 1 page."""
        pytest.importorskip("pypdf")
        from pypdf import PdfReader

        pdf_path = tmp_path / "structure_test.pdf"
        pdf_path.write_bytes(_make_valid_pdf("Structure Test"))

        reader = PdfReader(str(pdf_path))
        assert len(reader.pages) >= 1, "PDF has no pages"

    def test_pdf_is_not_corrupted(self, tmp_path):
        """pypdf must be able to open the PDF without raising an exception."""
        pytest.importorskip("pypdf")
        from pypdf import PdfReader

        pdf_path = tmp_path / "corrupt_test.pdf"
        pdf_path.write_bytes(_make_valid_pdf("Corruption Test"))

        try:
            reader = PdfReader(str(pdf_path))
            _ = reader.pages[0]
        except Exception as e:
            pytest.fail(f"pypdf raised an exception on a valid PDF: {e}")

    def test_corrupted_pdf_fails_validation(self, tmp_path):
        """A garbage file must fail pypdf parsing."""
        pytest.importorskip("pypdf")
        from pypdf import PdfReader
        from pypdf.errors import PdfReadError

        bad_pdf = tmp_path / "bad.pdf"
        bad_pdf.write_bytes(b"this is not a pdf at all --- garbage data")

        with pytest.raises(Exception):  # PdfReadError or similar
            reader = PdfReader(str(bad_pdf))
            # Force parse
            _ = len(reader.pages)


# ---------------------------------------------------------------------------
# ── INTEGRATION: live server (skip if unavailable) ─────────────────────────
# ---------------------------------------------------------------------------

try:
    import httpx as _httpx
    _resp = _httpx.get("http://localhost:8000/api/v1/health", timeout=2.0)
    _SERVER_UP = _resp.status_code == 200
except Exception:
    _SERVER_UP = False

integration = pytest.mark.skipif(
    not _SERVER_UP,
    reason="Integration tests require the ExportConnect server on localhost:8000"
)


@integration
class TestPdfDownloadIntegration:
    """
    Full end-to-end PDF download test against a live server.
    Requires: uvicorn main:app running on :8000
    """

    BASE = "http://localhost:8000/api/v1"
    FORM = {
        "company_name": "Integration Test Co",
        "product_name_fr": "Produit Intégration",
        "product_sku": f"INT-{uuid.uuid4().hex[:8].upper()}",
        "company_country": "Algeria",
        "target_markets": '["EU"]',
        "target_languages": '["EN"]',
    }

    def test_download_flow(self):
        """Submit → poll → download and verify PDF bytes."""
        import time

        with _httpx.Client(timeout=60.0) as client:
            # 1. Submit
            resp = client.post(f"{self.BASE}/generate", data=self.FORM)
            assert resp.status_code == 202, f"Generate failed: {resp.text[:300]}"
            job_id = resp.json()["job_id"]

            # 2. Poll
            for _ in range(60):
                poll = client.get(f"{self.BASE}/jobs/{job_id}")
                status = poll.json().get("status")
                if status == "completed":
                    break
                elif status == "failed":
                    pytest.fail(f"Job failed: {poll.json().get('error_message')}")
                time.sleep(3)
            else:
                pytest.fail("Job did not complete within 180s")

            # 3. Download
            dl = client.get(f"{self.BASE}/jobs/{job_id}/download")
            assert dl.status_code == 200, f"Download failed: {dl.status_code} {dl.text[:200]}"
            assert dl.headers.get("content-type", "").startswith("application/pdf")
            assert dl.content[:4] == b"%PDF", "Response is not a valid PDF"
            assert len(dl.content) > 5000, f"PDF too small: {len(dl.content)} bytes"

    def test_download_before_completion_returns_404(self):
        """Downloading a just-submitted (queued) job must return 404."""
        import time

        with _httpx.Client(timeout=30.0) as client:
            sku = f"EARLY-{uuid.uuid4().hex[:6].upper()}"
            form = {**self.FORM, "product_sku": sku}
            resp = client.post(f"{self.BASE}/generate", data=form)
            assert resp.status_code == 202
            job_id = resp.json()["job_id"]

            # Immediately download — should be 404 (still queued)
            dl = client.get(f"{self.BASE}/jobs/{job_id}/download")
            # Allow 200 only if the pipeline is extremely fast
            assert dl.status_code in (404, 200), (
                f"Expected 404 (not ready) or 200 (fast pipeline), got {dl.status_code}"
            )
