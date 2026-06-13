"""
ExportConnect — Compliance scoring & flagging engine.
Scans product data for forbidden terms, controlled allegations,
verifies certifications, and calculates a compliance score.
"""

import json
import re
from pathlib import Path
from typing import Any

import structlog

from modules.catalogue.services.compliance.cert_verifier import verify_certification_from_pdf

logger = structlog.get_logger(__name__)

# Load rules at module level
_RULES_PATH = Path(__file__).parent / "rules.json"
with open(_RULES_PATH, "r", encoding="utf-8") as f:
    RULES = json.load(f)


# Fields that are AI-generated narrative — scanning them for allegation keywords
# produces false positives since the AI may mention cert names based on data the
# user actually provided. Only user-supplied structured fields are scanned.
_AI_GENERATED_FIELDS = {
    "description_fr", "description_en",
    "buyer_benefits_fr", "buyer_benefits_en",
    "export_arguments_fr", "export_arguments_en",
    "esg_statement_fr", "esg_statement_en",
}


def _get_all_text_fields(product_data: dict) -> list[str]:
    """Extract all string-type values from user-supplied product_data for text scanning.
    AI-generated narrative fields are excluded to avoid false allegation positives."""
    texts = []
    for key, value in product_data.items():
        if key in _AI_GENERATED_FIELDS:
            continue
        if isinstance(value, str) and value.strip():
            texts.append(value)
        elif isinstance(value, list):
            for item in value:
                if isinstance(item, str) and item.strip():
                    texts.append(item)
    return texts


def _scan_forbidden_terms(texts: list[str]) -> list[str]:
    """Check all text fields for forbidden terms. Returns list of found terms."""
    forbidden = RULES.get("forbidden_terms", [])
    found = []
    for term in forbidden:
        term_lower = term.lower()
        for text in texts:
            if term_lower in text.lower():
                if term not in found:
                    found.append(term)
                break
    return found


def _scan_controlled_allegations(
    texts: list[str],
    verified_cert_names: set[str],
    declared_cert_names: set[str] | None = None,
) -> list[str]:
    """
    Check text fields for controlled allegations.
    If an allegation is found without a matching verified OR declared cert → blocking issue.
    Declared certs are those the user explicitly listed in their certifications field,
    even if no PDF document has been uploaded yet.
    """
    controlled = RULES.get("controlled_allegations", {})
    issues = []
    combined_text = " ".join(texts).lower()
    all_accepted_names = (verified_cert_names or set()) | (declared_cert_names or set())

    for allegation, config in controlled.items():
        allegation_lower = allegation.lower()
        # Check if the allegation appears in any text field
        if allegation_lower in combined_text:
            if config.get("requires_verified_cert", False):
                # Check if any accepted cert name is in the verified OR declared set
                accepted = config.get("accepted_cert_names", [])
                has_cert = any(
                    name.lower() in {v.lower() for v in all_accepted_names}
                    for name in accepted
                )
                if not has_cert:
                    issue = (
                        f"Controlled allegation '{allegation}' found in text "
                        f"without a verified certification. "
                        f"Required: one of {accepted}"
                    )
                    issues.append(issue)
                    logger.warning(
                        "controlled_allegation_without_cert",
                        allegation=allegation,
                        accepted_certs=accepted,
                    )

    return issues


def _check_mandatory_fields(
    product_data: dict,
    target_markets: list[str],
) -> dict[str, list[str]]:
    """Check mandatory fields for each target market. Returns gaps per market."""
    mandatory_by_market = RULES.get("mandatory_fields_by_market", {})
    market_gaps: dict[str, list[str]] = {}

    for market in target_markets:
        required_fields = mandatory_by_market.get(market, [])
        missing = []
        for field in required_fields:
            value = product_data.get(field)
            if value is None or (isinstance(value, str) and not value.strip()):
                missing.append(field)
            elif isinstance(value, list) and len(value) == 0:
                missing.append(field)
        if missing:
            market_gaps[market] = missing

    return market_gaps


def _calculate_score(
    product_data: dict,
    certifications: list[dict],
    cert_results: list[dict],
    market_gaps: dict[str, list[str]],
    target_markets: list[str],
) -> int:
    """Calculate compliance score 0-100 using scoring_weights from rules."""
    weights = RULES.get("scoring_weights", {})
    total_weight = sum(weights.values())
    score = 0

    # 1. Certifications verified (30 points)
    cert_weight = weights.get("certifications_verified", 30)
    if certifications and len(certifications) > 0:
        verified_count = sum(1 for r in cert_results if r.get("verified", False))
        total_certs = len(certifications)
        cert_ratio = verified_count / total_certs if total_certs > 0 else 0
        score += int(cert_weight * cert_ratio)
    else:
        # No certifications at all — partial credit (they may not need any)
        score += cert_weight // 2

    # 2. Mandatory fields complete (25 points)
    field_weight = weights.get("mandatory_fields_complete", 25)
    if target_markets:
        mandatory_by_market = RULES.get("mandatory_fields_by_market", {})
        total_required = 0
        total_present = 0
        for market in target_markets:
            fields = mandatory_by_market.get(market, [])
            total_required += len(fields)
            missing = len(market_gaps.get(market, []))
            total_present += len(fields) - missing
        if total_required > 0:
            field_ratio = total_present / total_required
            score += int(field_weight * field_ratio)
        else:
            score += field_weight
    else:
        score += field_weight

    # 3. Description present (15 points)
    desc_weight = weights.get("description_present", 15)
    desc_fr = product_data.get("description_fr")
    desc_en = product_data.get("description_en")
    if desc_fr and desc_en:
        score += desc_weight
    elif desc_fr or desc_en:
        score += desc_weight // 2

    # 4. ESG section present (15 points)
    esg_weight = weights.get("esg_section_present", 15)
    esg_fields = [
        product_data.get("esg_statement_fr"),
        product_data.get("esg_statement_en"),
        product_data.get("raw_material_origin"),
        product_data.get("environmental_impact"),
    ]
    esg_present = sum(1 for f in esg_fields if f and str(f).strip())
    if esg_present > 0:
        score += int(esg_weight * (esg_present / len(esg_fields)))

    # 5. Photos present and suitable (15 points)
    photo_weight = weights.get("photos_present_and_suitable", 15)
    photos = product_data.get("photo_paths", [])
    if photos and len(photos) > 0:
        # More photos = higher score, max at 3+
        photo_ratio = min(len(photos) / 3, 1.0)
        score += int(photo_weight * photo_ratio)

    # Normalize to 0-100
    return min(max(score, 0), 100)


async def run_compliance_check(
    product_data: dict,
    target_markets: list[str],
    certifications: list[dict],
) -> dict:
    """
    Run full compliance check pipeline.

    Returns:
    {
        "score": int (0-100),
        "flags": list[str],
        "blocking_issues": list[str],
        "market_gaps": {market: [missing fields]},
        "cert_verification_results": [{cert_name, verified, document_checked}],
        "passed": bool (score >= 60 and no blocking_issues)
    }

    Pipeline:
    1. Verify each certification against its uploaded PDF
    2. Scan ALL text fields for forbidden_terms → blocking_issues
    3. Scan text fields for controlled_allegations without verified cert → blocking_issues
    4. For each target_market: check mandatory fields → market_gaps
    5. Calculate score using scoring_weights
    6. passed = score >= 60 AND len(blocking_issues) == 0
    """
    flags: list[str] = []
    blocking_issues: list[str] = []
    cert_results: list[dict] = []

    logger.info(
        "compliance_check_started",
        target_markets=target_markets,
        cert_count=len(certifications),
    )

    # ── Step 1: Verify certifications ─────────────────────────────────────
    verified_cert_names: set[str] = set()
    controlled = RULES.get("controlled_allegations", {})

    for cert in certifications:
        cert_name = cert.get("name", "")
        doc_path = cert.get("document_path", "")

        if not doc_path:
            result = {
                "cert_name": cert_name,
                "verified": False,
                "document_checked": "",
                "error": "No document uploaded for this certification",
            }
            flags.append(f"Certification '{cert_name}' has no uploaded document")
        else:
            # Find accepted names for this cert type
            accepted_names = None
            for _allegation, config in controlled.items():
                if cert_name in config.get("accepted_cert_names", []):
                    accepted_names = config["accepted_cert_names"]
                    break

            try:
                result = await verify_certification_from_pdf(
                    cert_name=cert_name,
                    cert_pdf_path=doc_path,
                    accepted_names=accepted_names,
                )
            except Exception as exc:
                result = {
                    "cert_name": cert_name,
                    "verified": False,
                    "document_checked": doc_path,
                    "error": str(exc),
                }
                logger.error(
                    "cert_verification_exception",
                    cert_name=cert_name,
                    error=str(exc),
                )

        cert_results.append(result)

        if result.get("verified", False):
            verified_cert_names.add(cert_name)
        else:
            flags.append(
                f"Certification '{cert_name}' could not be verified"
            )

        logger.info(
            "cert_verification_result",
            cert_name=cert_name,
            verified=result.get("verified", False),
            pdf_path=doc_path,
        )

    # ── Step 2: Scan for forbidden terms ──────────────────────────────────
    texts = _get_all_text_fields(product_data)
    forbidden_found = _scan_forbidden_terms(texts)
    for term in forbidden_found:
        blocking_issues.append(
            f"Forbidden term detected: '{term}'. "
            f"This claim cannot be used without modification."
        )

    # ── Step 3: Scan for controlled allegations ───────────────────────────
    # Build a set of cert names the user has explicitly declared (even without a PDF).
    declared_cert_names: set[str] = set()
    for cert in certifications:
        name = cert.get("name", "")
        if name:
            declared_cert_names.add(name)

    allegation_issues = _scan_controlled_allegations(texts, verified_cert_names, declared_cert_names)
    blocking_issues.extend(allegation_issues)

    # ── Step 4: Check mandatory fields per market ─────────────────────────
    market_gaps = _check_mandatory_fields(product_data, target_markets)
    for market, missing in market_gaps.items():
        flags.append(
            f"Market '{market}': missing fields — {', '.join(missing)}"
        )

    # ── Step 5: Calculate score ───────────────────────────────────────────
    score = _calculate_score(
        product_data=product_data,
        certifications=certifications,
        cert_results=cert_results,
        market_gaps=market_gaps,
        target_markets=target_markets,
    )

    # ── Step 6: Determine pass/fail ───────────────────────────────────────
    passed = score >= 60 and len(blocking_issues) == 0

    logger.info(
        "compliance_check_completed",
        score=score,
        flags_count=len(flags),
        blocking_count=len(blocking_issues),
        passed=passed,
    )

    return {
        "score": score,
        "flags": flags,
        "blocking_issues": blocking_issues,
        "market_gaps": market_gaps,
        "cert_verification_results": cert_results,
        "passed": passed,
    }
