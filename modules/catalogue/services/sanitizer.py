"""
ExportConnect — Data Sanitizer for AI Prompt Safety.
Strips sensitive commercial, financial, and contact data before sending
product context to external LLM APIs (Groq, OpenAI, Ollama).

The sanitization list is deliberately strict — any field that could leak
pricing strategy, volume capacity, or direct contact information to a
third-party model is removed.
"""

import copy
from typing import Any

import structlog

logger = structlog.get_logger(__name__)

# ── Sensitive keys that MUST be removed before LLM context ────────────────
SENSITIVE_KEYS: set[str] = {
    "monthly_capacity",
    "moq",
    "lead_time_days",
    "volume_flexibility",
    "price_currency",
    "price_indicative",
    "payment_conditions",
    "volume_discounts",
    "commercial_contact_email",
    "commercial_contact_phone",
    "quality_contact_email",
    "moq_enc",
    "monthly_capacity_enc",
    "lead_time_days_enc",
    "volume_flexibility_enc",
    "price_currency_enc",
    "price_indicative_enc",
    "payment_conditions_enc",
    "volume_discounts_enc",
    "commercial_contact_email_enc",
    "commercial_contact_phone_enc",
    "quality_contact_email_enc",
}


def build_safe_prompt_context(product_data: dict[str, Any]) -> dict[str, Any]:
    """
    Create a sanitized copy of `product_data` that is safe for external LLMs.

    - Deep-copies the input to avoid mutation.
    - Removes every key listed in SENSITIVE_KEYS.
    - Asserts that none of the sensitive keys remain, raising ValueError
      if any are found (defensive guard against future regressions).

    Parameters
    ----------
    product_data : dict
        The raw product data dictionary (may include company-prefixed keys).

    Returns
    -------
    dict
        A sanitized copy with all sensitive keys removed.

    Raises
    ------
    ValueError
        If any sensitive key is still present in the returned dict
        (indicates a bug in the sanitization logic).
    """
    sanitized = copy.deepcopy(product_data)

    removed: list[str] = []
    for key in SENSITIVE_KEYS:
        if key in sanitized:
            del sanitized[key]
            removed.append(key)

    if removed:
        logger.info(
            "sanitizer_removed_keys",
            removed_keys=sorted(removed),
            remaining_keys_count=len(sanitized),
        )

    # ── Strict assertion: raise ValueError if any sensitive key survives ──
    leaked = SENSITIVE_KEYS & set(sanitized.keys())
    if leaked:
        raise ValueError(
            f"SECURITY VIOLATION: Sensitive keys found in sanitized output: "
            f"{sorted(leaked)}. This should never happen — check sanitizer logic."
        )

    return sanitized
