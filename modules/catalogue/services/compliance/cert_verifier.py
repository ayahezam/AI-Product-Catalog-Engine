"""
ExportConnect — Certification PDF verifier.
Extracts text from uploaded PDFs via pypdf and checks for cert name presence.
"""

import structlog
from pathlib import Path

from pypdf import PdfReader

logger = structlog.get_logger(__name__)


async def verify_certification_from_pdf(
    cert_name: str,
    cert_pdf_path: str,
    accepted_names: list[str] | None = None,
) -> dict:
    """
    Extracts text from the uploaded PDF using pypdf.
    Checks if the cert name (or accepted aliases from rules.json) appears in the text.

    Args:
        cert_name: The certification name to look for.
        cert_pdf_path: Filesystem path to the uploaded PDF.
        accepted_names: Optional list of accepted aliases for this cert.

    Returns:
        {
            "cert_name": str,
            "verified": bool,
            "extracted_text_preview": str (first 300 chars),
            "document_checked": str (path)
        }
        If PDF extraction fails:
        {
            "cert_name": str,
            "verified": False,
            "error": str,
            "document_checked": str (path)
        }
    """
    result = {
        "cert_name": cert_name,
        "verified": False,
        "document_checked": cert_pdf_path,
    }

    pdf_path = Path(cert_pdf_path)
    if not pdf_path.exists():
        result["error"] = f"Certificate PDF not found: {cert_pdf_path}"
        logger.warning(
            "cert_pdf_not_found",
            cert_name=cert_name,
            pdf_path=cert_pdf_path,
        )
        return result

    try:
        reader = PdfReader(str(pdf_path))
        full_text = ""
        for page in reader.pages:
            page_text = page.extract_text()
            if page_text:
                full_text += page_text + "\n"

        if not full_text.strip():
            result["error"] = "No text could be extracted from the PDF"
            result["extracted_text_preview"] = ""
            logger.warning(
                "cert_pdf_empty_text",
                cert_name=cert_name,
                pdf_path=cert_pdf_path,
            )
            return result

        result["extracted_text_preview"] = full_text[:300]

        # Build the list of names to search for
        search_names = [cert_name]
        if accepted_names:
            search_names.extend(accepted_names)

        text_lower = full_text.lower()
        for name in search_names:
            if name.lower() in text_lower:
                result["verified"] = True
                logger.info(
                    "cert_verified",
                    cert_name=cert_name,
                    matched_name=name,
                    pdf_path=cert_pdf_path,
                )
                break

        if not result["verified"]:
            logger.info(
                "cert_not_verified",
                cert_name=cert_name,
                searched_names=search_names,
                pdf_path=cert_pdf_path,
            )

    except Exception as exc:
        result["error"] = f"PDF extraction failed: {str(exc)}"
        logger.error(
            "cert_pdf_extraction_error",
            cert_name=cert_name,
            pdf_path=cert_pdf_path,
            error=str(exc),
        )

    return result
