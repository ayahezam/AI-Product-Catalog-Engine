# ExportConnect AI — Knowledge Model & Metadata Schema

This document defines the strict, governed metadata schema for the ExportConnect Knowledge Base (ChromaDB). 

## Core Principles
1. **Single DB Architecture**: All metadata (including nested JSON structures) is stored directly in ChromaDB.
2. **Deterministic Governance**: No free-text categorical fields. We enforce strict Python Enums.
3. **Simplicity First**: We avoid premature enterprise abstraction (e.g., checksums, analytics, separate registries) in favor of deterministic maintainability.

---

## 1. MANDATORY METADATA FIELDS
These fields provide baseline governance, filtering, and orchestration.

| Field | Purpose | Allowed Values / Format |
|---|---|---|
| `chunk_id` | Unique primary key | String (e.g., `CAT02_HS_INTRO_01`) |
| `title` | Human-readable document name | String |
| `category` | High-level orchestration | `incoterms`, `customs`, `logistics`, `certifications`, etc. |
| `document_type` | Pipeline routing | `regulation`, `standard`, `customs_classification_framework`, etc. |
| `chunk_type` | Retrieval filtering | `conceptual_overview`, `mandatory_requirement`, `definition`, etc. |
| `market` | Geographic filtering | `Global`, `EU`, `USA`, etc. |
| `language` | Localization | `en`, `fr`, `ar` |
| `source_type` | Provenance | `verified_source`, `official_summary`, `official_extract` |
| `source_url` | Traceability | URL String |
| `authority` | Issuing body | String |
| `authority_level`| Trust governance | `official_standard`, `regulatory_guidance`, etc. |
| `publication_date`| Versioning | YYYY or YYYY-MM-DD |
| `last_verified` | Freshness tracking | YYYY-MM-DD |
| `regulation_version`| Regulatory tracking | String |
| `status` | Lifecycle tracking | `active`, `deprecated`, `superseded`, `draft` |
| `confidence` | Extraction quality | `high`, `medium`, `low` |
| `embedding_priority`| Routing/Ranking | `critical`, `high`, `normal`, `low` |
| `embedding_model` | Migration safety | String (e.g. `all-MiniLM-L6-v2`) |

---

## 2. OPTIONAL ORCHESTRATION & COMPLIANCE METADATA
Stored natively in ChromaDB (serialized as strings if nested).

| Field | Purpose | Type |
|---|---|---|
| `use_in_sections` | RAG Prompt Routing | List of Strings (`technical_specs`, etc) |
| `retrieval_keywords`| Semantic Expansion | List of Strings |
| `retrieval_summary` | Embedding boost | String |
| `validation_rules` | Deterministic Rules | List of JSON-serialized dictionaries |

### Validation Rule Schema
```yaml
validation_rules:
  - rule_id: STRING (e.g., HS-CODE-MINIMUM-LENGTH)
    severity: ENUM (critical, warning, info)
    score_impact: INTEGER (e.g., -20)
    message: STRING (User-facing explanation)
```
