"""
ExportConnect AI — Metadata Enums Registry.
Single source of truth for all controlled vocabularies used in the RAG Knowledge Base.
"""

# ── Core Enums ─────────────────────────────────────────────────────────────
VALID_CATEGORIES = [
    "incoterms", "logistics", "customs", "eu_regulations",
    "gulf_requirements", "certifications", "esg", "codex", "iso_standards"
]

VALID_DOCUMENT_TYPES = [
    "regulation", "standard", "trade_rules", "guidance",
    "certification", "customs_requirement", "customs_classification_framework"
]

VALID_CHUNK_TYPES = [
    "conceptual_overview", "mandatory_requirement", "procedural_guidance",
    "definition", "exception_rule", "scoring_logic"
]

VALID_AUTHORITY_LEVELS = [
    "official_standard", "regulatory_guidance", "industry_best_practice", "internal_rule"
]

VALID_MARKETS = [
    "global", "eu", "gulf", "usa", "africa", "algeria"
]

VALID_CONFIDENCE = [
    "high", "medium", "low"
]

VALID_SOURCE_TRUST_LEVELS = [
    "official_primary", "official_secondary", "verified_aggregator", "unverified"
]

VALID_CONTENT_AUTHORITATIVENESS = [
    "direct_extract", "editorial_summary", "ai_interpreted"
]

VALID_SOURCE_TYPES = [
    "verified_source", "official_extract", "official_summary"
]

VALID_STATUS = [
    "active", "deprecated", "superseded", "draft"
]

VALID_EMBEDDING_PRIORITIES = [
    "critical", "high", "normal", "low"
]

VALID_RULE_TYPES = [
    "mandatory_requirement", "recommendation", "optimization", "prohibition", "risk_warning"
]

VALID_RETRIEVAL_INTENTS = [
    "hs_code_identification", "tariff_lookup", "customs_compliance", 
    "export_documentation", "duty_estimation", "logistics_planning",
    "general_knowledge"
]

# ── Weighting Policies ─────────────────────────────────────────────────────
WEIGHTING_BOUNDS = {
    "minimum": 0.8,
    "default": 1.0,
    "maximum": 1.2
}

# ── Required Core Fields (Snake Case) ──────────────────────────────────────
REQUIRED_METADATA_FIELDS = [
    "chunk_id", "title", "category", "document_type", "chunk_type", "market",
    "language", "source_type", "source_url", "authority", "authority_level", 
    "publication_date", "last_verified", "regulation_version", "status", 
    "effective_date", "expiry_date", "superseded_by",
    "confidence", "embedding_priority"
]
