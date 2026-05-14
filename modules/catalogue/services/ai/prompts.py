"""
ExportConnect — Prompt Templates for AI Generation.
Each prompt includes a {retrieved_context} block for RAG injection.
Context is injected by nlp_engine.py before sending to the LLM.
"""

# ═══════════════════════════════════════════════════════════════════════════
# SYSTEM PROMPT
# ═══════════════════════════════════════════════════════════════════════════

SYSTEM_PROMPT = (
    "You are a senior B2B export product manager with 15 years of experience "
    "in international trade, specializing in Algerian export products destined for EU, "
    "Gulf, and African markets. You write compelling, professional commercial content "
    "for export catalogues. Your tone is authoritative yet accessible, always factual, "
    "and tailored for international B2B buyers. You never fabricate certifications, "
    "regulatory claims, or statistics — you only enhance and structure the information provided.\n\n"
    "CRITICAL: Always output your responses in English. Even if the input contains "
    "French or Arabic, your task is to generate the English master version. "
    "Translation will be handled in a separate phase.\n\n"
    "CRITICAL: When RETRIEVED COMPLIANCE CONTEXT is provided, you MUST reference "
    "the specific regulations, standards, and requirements mentioned in that context. "
    "Cite specific article numbers, standard codes, or regulation names where relevant. "
    "Do not ignore the retrieved context."
)


# ═══════════════════════════════════════════════════════════════════════════
# SECTION PROMPTS — each includes {retrieved_context} and {product_data}
# ═══════════════════════════════════════════════════════════════════════════

COMMERCIAL_DESCRIPTION_PROMPT = """RETRIEVED COMPLIANCE CONTEXT:
{retrieved_context}

[If the above section is empty, ignore it and generate based only on product data.]
─────────────────────────────────────
PRODUCT DATA:
{product_data}
─────────────────────────────────────
TASK:
Write a compelling commercial description for a B2B export catalogue.
The description must be 150-200 words, in English, professional, factual,
and highlight product strengths for international buyers.
Reference specific standards, certifications, or regulations from the
retrieved context where applicable.
Follow international trade documentation standards.

Write ONLY the description text, no titles or headings."""


BUYER_BENEFITS_PROMPT = """RETRIEVED COMPLIANCE CONTEXT:
{retrieved_context}

[If the above section is empty, ignore it and generate based only on product data.]
─────────────────────────────────────
PRODUCT DATA:
{product_data}
─────────────────────────────────────
TASK:
Generate exactly 4 concise buyer benefit bullet points for a B2B export catalogue.
Each bullet should be a single compelling sentence highlighting a concrete,
verifiable advantage for international B2B buyers.
Include specific standards, certifications, or metrics where available.
Where the retrieved context provides regulatory advantages or compliance benefits,
incorporate them as concrete buyer benefits.

Return ONLY a JSON array of 4 strings.
Example: ["benefit1", "benefit2", "benefit3", "benefit4"]"""


EXPORT_ARGUMENTS_PROMPT = """RETRIEVED COMPLIANCE CONTEXT:
{retrieved_context}

[If the above section is empty, ignore it and generate based only on product data.]
─────────────────────────────────────
PRODUCT DATA:
{product_data}
─────────────────────────────────────
TASK:
Generate 3 to 4 compelling export arguments for international B2B buyers.
Focus on competitive advantages: geography, pricing, certifications,
regulatory compliance, trade agreements, and logistics.
Reference specific trade standards, preferential tariff agreements,
or market access advantages from the retrieved context where applicable.

Return ONLY a JSON array of strings."""


ESG_STATEMENT_PROMPT = """RETRIEVED COMPLIANCE CONTEXT:
{retrieved_context}

[If the above section is empty, ignore it and generate based only on product data.]
─────────────────────────────────────
PRODUCT DATA:
{product_data}
─────────────────────────────────────
TASK:
Write a professional ESG (Environmental, Social, Governance) statement
of 3 to 5 sentences for a B2B export catalogue.
Be factual — only reference sustainability practices that are implied
or stated in the data.
Where the retrieved context mentions anti-greenwashing regulations or
permitted ESG claims, ensure your statement complies with those standards.
Follow GRI (Global Reporting Initiative) language standards.

Write ONLY the ESG statement text."""


HS_CODE_SUGGESTION_PROMPT = """RETRIEVED COMPLIANCE CONTEXT:
{retrieved_context}

[If the above section is empty, ignore it and generate based only on product data.]
─────────────────────────────────────
PRODUCT DATA:
Product: {product_name}
Composition: {composition}
Current HS Code: {hs_code}
─────────────────────────────────────
TASK:
Verify the HS code or suggest the most accurate 6-digit HS code
for this product in international trade (WCO Harmonized System).
Use the retrieved context for specific HS chapter guidance if available.
Return the HS code in format XXXX.XX followed by a brief one-line explanation.
Example: '1509.10 - Virgin olive oil, not chemically modified'"""


PRODUCT_NAME_EN_PROMPT = """Given this product:
- French name: {name_fr}
- Current English name: {name_en}
- Brand: {brand}

Provide a polished, professional English product name suitable for
an international B2B catalogue. Keep it concise (max 10 words).
Return ONLY the product name, no quotes or explanation."""


# ═══════════════════════════════════════════════════════════════════════════
# SECTION-SPECIFIC QUERY BUILDERS
# ═══════════════════════════════════════════════════════════════════════════

def build_query_for_section(section: str, ctx: dict) -> str:
    """
    Build a specific RAG search query for each generation section.
    Returns a well-crafted query string for semantic search.
    """
    product_name = ctx.get("product_name_en") or ctx.get("product_name_fr", "")
    markets = ctx.get("target_markets", "")
    if isinstance(markets, list):
        markets = ", ".join(markets)
    hs_code = ctx.get("hs_code", "")
    certifications = ctx.get("certifications", "")
    if isinstance(certifications, list):
        cert_names = [c.get("name", "") for c in certifications if isinstance(c, dict)]
        certifications = ", ".join(cert_names)
    elif isinstance(certifications, str):
        import json as _json
        try:
            certs_parsed = _json.loads(certifications)
            cert_names = [c.get("name", "") for c in certs_parsed if isinstance(c, dict)]
            certifications = ", ".join(cert_names)
        except Exception:
            pass
    incoterms = ctx.get("incoterms_available", "")
    if isinstance(incoterms, list):
        incoterms = ", ".join(incoterms)
    composition = ctx.get("composition", "")

    queries = {
        "commercial_description": (
            f"{product_name} export requirements {markets} "
            f"B2B food product labeling regulations"
        ),
        "buyer_benefits": (
            f"{product_name} certifications {certifications} "
            f"market advantages {markets} quality standards"
        ),
        "export_arguments": (
            f"export advantages Algeria {markets} trade agreements "
            f"preferential tariffs {hs_code} market access"
        ),
        "esg_statement": (
            f"ESG sustainability claims {certifications} "
            f"anti-greenwashing regulations {markets} permitted environmental claims"
        ),
        "hs_code": (
            f"HS code {hs_code} classification {composition} "
            f"customs harmonized system chapter"
        ),
        "compliance": (
            f"{hs_code} import regulations {markets} "
            f"food labeling compliance requirements certifications"
        ),
    }

    return queries.get(section, f"{product_name} {markets} export regulations")


def get_market_filter_for_section(ctx: dict) -> str | None:
    """
    Determine the primary market filter for RAG queries.
    If multiple markets, return the most restrictive one (EU > Gulf > others).
    """
    markets = ctx.get("target_markets", [])
    if isinstance(markets, str):
        import json as _json
        try:
            markets = _json.loads(markets)
        except Exception:
            markets = [markets]

    # Priority order: EU is most regulated, then Gulf
    priority = ["EU", "Gulf", "USA", "Africa"]
    for m in priority:
        if m in markets:
            return m
    return None
