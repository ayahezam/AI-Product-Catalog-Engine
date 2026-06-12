"""
ExportConnect — NLP Generation Engine.
Priority chain: Groq (fastest) → Gemini (free fallback) → Ollama (local dev).

All public functions are async and follow the Error Tolerance Rule:
  -> On any API failure, return a placeholder string and log the error.
  -> Never raise exceptions that would crash the Celery pipeline.

RAG Integration: Each generation function retrieves section-specific context
from the vector knowledge base before building its prompt.
"""

import json
import math
from typing import Any

import httpx
import structlog

logger = structlog.get_logger(__name__)

# ── API Configuration ─────────────────────────────────────────────────────
GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"
GEMINI_API_URL = "https://generativelanguage.googleapis.com/v1beta/models"

def _get_settings():
    """Lazy-load settings so .env is always parsed before we read keys."""
    from config import get_settings
    return get_settings()

def _groq_key():    return _get_settings().GROQ_API_KEY
def _groq_model():  return _get_settings().GROQ_MODEL
def _gemini_key():   return _get_settings().GEMINI_API_KEY
def _gemini_model(): return _get_settings().GEMINI_MODEL
def _ollama_url():   return _get_settings().OLLAMA_BASE_URL
def _ollama_model(): return _get_settings().OLLAMA_MODEL

# ── Import prompts ────────────────────────────────────────────────────────
from modules.catalogue.services.ai.prompts import (
    SYSTEM_PROMPT,
    COMMERCIAL_DESCRIPTION_PROMPT,
    BUYER_BENEFITS_PROMPT,
    EXPORT_ARGUMENTS_PROMPT,
    ESG_STATEMENT_PROMPT,
    HS_CODE_SUGGESTION_PROMPT,
    PRODUCT_NAME_EN_PROMPT,
    build_query_for_section,
    get_market_filter_for_section,
)

# HTTP timeout (seconds)
_TIMEOUT = 30.0

# ═══════════════════════════════════════════════════════════════════════════
# TOKEN BUDGET MANAGEMENT (Item 1)
# ═══════════════════════════════════════════════════════════════════════════

def count_tokens(text: str) -> int:
    """Estimate token count. Uses tiktoken if available, word-based fallback."""
    try:
        import tiktoken
        encoding = tiktoken.get_encoding("cl100k_base")
        return len(encoding.encode(text))
    except ImportError:
        # Fallback for Ollama/Local: word count * 1.3
        return math.ceil(len(text.split()) * 1.3)
    except Exception:
        return math.ceil(len(text.split()) * 1.3)


def compress_chunks_to_budget(
    chunks: list[dict],
    max_tokens: int,
    preserve_top_n: int = 2
) -> list[dict]:
    """
    Applies two-phase compression (truncation then dropping).
    Returns chunks that fit within budget.
    Adds 'was_compressed': True to metadata of any truncated chunk.
    Never drops chunks ranked 0 or 1 (preserve_top_n).
    """
    if not chunks:
        return []

    # Calculate initial tokens
    total_tokens = sum(count_tokens(c["content"]) for c in chunks)
    if total_tokens <= max_tokens:
        return chunks

    # PHASE 1: Compression before dropping
    # Truncate each chunk to its first 200 words
    compressed_chunks = []
    for chunk in chunks:
        words = chunk["content"].split()
        if len(words) > 200:
            truncated_content = " ".join(words[:200]) + "..."
            new_chunk = {
                **chunk,
                "content": truncated_content,
                "metadata": {**chunk.get("metadata", {}), "was_compressed": True}
            }
            compressed_chunks.append(new_chunk)
        else:
            compressed_chunks.append(chunk)

    # Re-measure total context size after Phase 1
    total_tokens = sum(count_tokens(c["content"]) for c in compressed_chunks)
    if total_tokens <= max_tokens:
        return compressed_chunks

    # PHASE 2: Drop only after compression still exceeds budget
    # Drop from lowest score upward, preserving top-N
    # Assuming chunks are already sorted by relevance score
    while total_tokens > max_tokens and len(compressed_chunks) > preserve_top_n:
        # Never drop top-2, always preserve at least 1
        # Chunks are expected to be sorted descending by relevance score
        removed = compressed_chunks.pop() 
        total_tokens -= count_tokens(removed["content"])

    return compressed_chunks


def build_context_block(chunks: list[dict], section_name: str) -> tuple[str, bool]:
    """
    Builds the formatted context string for prompt injection.
    Calls compress_chunks_to_budget before formatting.
    Returns (formatted_string, was_truncated_flag).
    """
    settings = _get_settings()
    max_tokens = settings.TOKEN_BUDGET_CONTEXT_MAX
    
    final_chunks = compress_chunks_to_budget(chunks, max_tokens)
    
    if not final_chunks:
        return "", False

    any_compressed = any(c.get("metadata", {}).get("was_compressed") for c in final_chunks)
    any_dropped = len(final_chunks) < len(chunks)

    lines = []
    for i, chunk in enumerate(final_chunks, 1):
        meta = chunk.get("metadata", {})
        source_url = meta.get("source_url", "internal")
        lines.append(
            f"[Source {i}: {meta.get('title', 'Unknown')} "
            f"({meta.get('authority', '')}) "
            f"— Relevance: {chunk.get('relevance_score', 0)}]\n"
            f"{chunk['content']}\n"
        )
        
        if meta.get("was_compressed") or any_dropped:
             lines.append(f"[NOTE: Context truncated to fit token budget. Full source available at: {source_url}]\n")

    return "\n".join(lines), (any_compressed or any_dropped)


# ═══════════════════════════════════════════════════════════════════════════
# PROVIDER IMPLEMENTATIONS
# ═══════════════════════════════════════════════════════════════════════════

async def _call_groq(user_prompt: str, max_tokens: int = 600) -> str:
    """Call Groq API (OpenAI-compatible endpoint)."""
    headers = {
        "Authorization": f"Bearer {_groq_key()}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": _groq_model(),
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        "max_tokens": max_tokens,
        "temperature": 0.7,
    }
    async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
        resp = await client.post(GROQ_API_URL, json=payload, headers=headers)
        resp.raise_for_status()
        data = resp.json()
        return data["choices"][0]["message"]["content"].strip()


async def _call_gemini(user_prompt: str, max_tokens: int = 600) -> str:
    """Call Google Gemini REST API with retry on 429."""
    import asyncio as _aio

    url = f"{GEMINI_API_URL}/{_gemini_model()}:generateContent"
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": _gemini_key(),
    }
    payload = {
        "system_instruction": {
            "parts": [{"text": SYSTEM_PROMPT}]
        },
        "contents": [
            {
                "parts": [{"text": user_prompt}]
            }
        ],
        "generationConfig": {
            "maxOutputTokens": max_tokens,
            "temperature": 0.7,
        },
    }

    max_retries = 3
    # HTTP/2 strips x-goog-api-key — force HTTP/1.1
    http2 = False
    for attempt in range(max_retries + 1):
        async with httpx.AsyncClient(timeout=_TIMEOUT, http2=http2) as client:
            resp = await client.post(url, json=payload, headers=headers)

            if resp.status_code == 429 and attempt < max_retries:
                wait = (attempt + 1) * 5  # 5s, 10s, 15s
                logger.info("gemini_rate_limit_retry", attempt=attempt + 1, wait_seconds=wait)
                await _aio.sleep(wait)
                continue

            resp.raise_for_status()
            data = resp.json()
            return data["candidates"][0]["content"]["parts"][0]["text"].strip()


async def _call_ollama(user_prompt: str) -> str:
    """Fallback: Call local Ollama (Mistral)."""
    payload = {
        "model": _ollama_model(),
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        "stream": False,
    }
    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(
            f"{_ollama_url()}/api/chat", json=payload
        )
        resp.raise_for_status()
        data = resp.json()
        return data["message"]["content"].strip()


async def _generate(user_prompt: str, max_tokens: int = 600) -> str:
    """
    Route to the best available provider.
    Priority: Groq → Gemini → Ollama.
    """
    # Try Groq first (fastest)
    if _groq_key():
        try:
            result = await _call_groq(user_prompt, max_tokens)
            logger.info("nlp_provider_used", provider="groq", model=_groq_model())
            return result
        except Exception as groq_err:
            logger.warning("groq_failed_trying_next", error=str(groq_err))

    # Try Gemini second (free, good quality)
    if _gemini_key():
        try:
            result = await _call_gemini(user_prompt, max_tokens)
            logger.info("nlp_provider_used", provider="gemini", model=_gemini_model())
            return result
        except Exception as gemini_err:
            logger.warning("gemini_failed_trying_next", error=str(gemini_err))

    # Try Ollama last (local)
    try:
        logger.info("nlp_fallback_ollama", reason="cloud APIs unavailable")
        result = await _call_ollama(user_prompt)
        logger.info("nlp_provider_used", provider="ollama", model=_ollama_model())
        return result
    except Exception as ollama_err:
        logger.error("all_nlp_providers_failed", error=str(ollama_err))
        raise RuntimeError(
            f"All NLP providers failed. "
            f"Groq: {'no key' if not _groq_key() else 'error'}, "
            f"Gemini: {'no key' if not _gemini_key() else 'error'}, "
            f"Ollama: {ollama_err}"
        )


# ═══════════════════════════════════════════════════════════════════════════
# RAG CONTEXT RETRIEVAL
# ═══════════════════════════════════════════════════════════════════════════

def _retrieve_section_context(section: str, ctx: dict) -> tuple[str, int]:
    """
    Retrieve RAG context for a specific generation section.
    Returns (formatted_context_string, chunk_count).
    """
    try:
        try:
            from modules.catalogue.services.rag.vector_client import retrieve_context
        except ImportError:
            from modules.catalogue.services.rag.vector_client import retrieve_context

        query = build_query_for_section(section, ctx)
        market_filter = get_market_filter_for_section(ctx)

        result = retrieve_context(
            query=query,
            n_results=5,
            filter_market=market_filter,
            min_confidence="medium",
            section_name=section,
        )

        formatted, _truncated = build_context_block(result["chunks"], section)
        
        chunk_count = len(result["chunks"])
        if formatted:
            logger.info(
                "rag_context_retrieved",
                section=section,
                chunks=chunk_count,
                query=query[:80],
            )
        return formatted, chunk_count

    except Exception as e:
        logger.warning("rag_retrieval_failed", section=section, error=str(e))
        return "", 0


def _build_product_summary(ctx: dict[str, Any]) -> str:
    """Build a compact product summary string from the sanitized context."""
    parts = []
    if ctx.get("product_name_fr"):
        parts.append(f"Product (FR): {ctx['product_name_fr']}")
    if ctx.get("product_name_en"):
        parts.append(f"Product (EN): {ctx['product_name_en']}")
    if ctx.get("brand"):
        parts.append(f"Brand: {ctx['brand']}")
    if ctx.get("country_of_origin"):
        parts.append(f"Origin: {ctx['country_of_origin']}")
    if ctx.get("composition"):
        parts.append(f"Composition: {ctx['composition']}")
    if ctx.get("description_fr"):
        parts.append(f"Description (FR): {ctx['description_fr'][:300]}")
    if ctx.get("description_en"):
        parts.append(f"Description (EN): {ctx['description_en'][:300]}")
    if ctx.get("hs_code"):
        parts.append(f"HS Code: {ctx['hs_code']}")
    if ctx.get("applicable_norms"):
        parts.append(f"Applicable Norms: {ctx['applicable_norms'][:200]}")
    if ctx.get("quality_norms"):
        parts.append(f"Quality Norms: {ctx['quality_norms'][:200]}")
    if ctx.get("certifications"):
        certs = ctx["certifications"]
        if isinstance(certs, str):
            try:
                certs = json.loads(certs)
            except (json.JSONDecodeError, TypeError):
                certs = []
        cert_names = [c.get("name", "") for c in certs if isinstance(c, dict)]
        if cert_names:
            parts.append(f"Certifications: {', '.join(cert_names)}")
    if ctx.get("target_markets"):
        markets = ctx["target_markets"]
        if isinstance(markets, str):
            try:
                markets = json.loads(markets)
            except (json.JSONDecodeError, TypeError):
                markets = [markets]
        parts.append(f"Target Markets: {', '.join(markets)}")
    if ctx.get("incoterms_available"):
        inco = ctx["incoterms_available"]
        if isinstance(inco, str):
            try:
                inco = json.loads(inco)
            except (json.JSONDecodeError, TypeError):
                inco = [inco]
        if isinstance(inco, list):
            parts.append(f"Incoterms: {', '.join(inco)}")
    if ctx.get("raw_material_origin"):
        parts.append(f"Raw Material Origin: {ctx['raw_material_origin'][:200]}")
    if ctx.get("environmental_impact"):
        parts.append(f"Environmental Impact: {ctx['environmental_impact'][:200]}")
    if ctx.get("shelf_life"):
        parts.append(f"Shelf Life: {ctx['shelf_life']}")
    if ctx.get("storage_conditions"):
        parts.append(f"Storage: {ctx['storage_conditions'][:200]}")
    if ctx.get("packaging_type"):
        parts.append(f"Packaging: {ctx['packaging_type']}")
    
    summary = "\n".join(parts)
    
    # PRODUCT DATA BUDGET CHECK
    settings = _get_settings()
    if count_tokens(summary) > settings.TOKEN_BUDGET_PRODUCT_JSON_MAX:
        # Simple truncation if too large
        summary = summary[:settings.TOKEN_BUDGET_PRODUCT_JSON_MAX * 4] + "..."
        
    return summary


def _apply_compliance_safety_guard(content: str, chunk_count: int, section: str, ctx: dict) -> str:
    """
    Appends compliance warning if context is sparse for critical sections.
    Updates ctx with compliance_generated_without_context flag.
    """
    # Compliance-critical sections (mapping from plan: 4, 5, 7, 9)
    CRITICAL_SECTIONS = {
        "commercial_description",  # 4
        "buyer_benefits",          # 5
        "esg_statement",           # 7
        "hs_code",                 # 9
    }

    if section in CRITICAL_SECTIONS and chunk_count < 2:
        warning = (
            "\n\n⚠ COMPLIANCE NOTE: This section was generated without sufficient "
            "regulatory context. Manual review by a compliance expert is required "
            "before publication."
        )
        content += warning
        ctx["compliance_generated_without_context"] = True
        logger.warning("compliance_guard_triggered", section=section, chunks=chunk_count)
    
    return content


# ═══════════════════════════════════════════════════════════════════════════
# PUBLIC API — Each function returns a string or list, never raises.
# ═══════════════════════════════════════════════════════════════════════════

async def generate_commercial_description(ctx: dict[str, Any]) -> str:
    """Generate a 150-200 word commercial description in English."""
    summary = _build_product_summary(ctx)
    rag_context, chunk_count = _retrieve_section_context("commercial_description", ctx)

    prompt = COMMERCIAL_DESCRIPTION_PROMPT.format(
        retrieved_context=rag_context or "[No context available]",
        product_data=summary,
    )

    try:
        result = await _generate(prompt, max_tokens=400)
        result = _apply_compliance_safety_guard(result, chunk_count, "commercial_description", ctx)
        logger.info("ai_generated", function="commercial_description", length=len(result))
        return result
    except Exception as exc:
        logger.error("ai_generation_failed", function="commercial_description", error=str(exc))
        return "[AI-generated description unavailable - please provide manually]"


async def generate_buyer_benefits(ctx: dict[str, Any]) -> list[str]:
    """Generate exactly 4 buyer benefit bullet points."""
    summary = _build_product_summary(ctx)
    rag_context, chunk_count = _retrieve_section_context("buyer_benefits", ctx)

    prompt = BUYER_BENEFITS_PROMPT.format(
        retrieved_context=rag_context or "[No context available]",
        product_data=summary,
    )

    try:
        raw = await _generate(prompt, max_tokens=300)
        raw = raw.strip()
        if raw.startswith("```"):
            raw = raw.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
        
        benefits = json.loads(raw)
        if isinstance(benefits, list):
            benefits = [str(b) for b in benefits[:4]]
            # Apply safety guard to the last benefit if needed
            if chunk_count < 2:
                warning = " (⚠ Manual review required: low context)"
                benefits[-1] = benefits[-1] + warning
                ctx["compliance_generated_without_context"] = True
            return benefits
        return [raw]
    except Exception as exc:
        logger.error("ai_generation_failed", function="buyer_benefits", error=str(exc))
        return []


async def generate_export_arguments(ctx: dict[str, Any]) -> list[str]:
    """Generate 3-4 export arguments."""
    summary = _build_product_summary(ctx)
    rag_context, _chunk_count = _retrieve_section_context("export_arguments", ctx)

    prompt = EXPORT_ARGUMENTS_PROMPT.format(
        retrieved_context=rag_context or "[No context available]",
        product_data=summary,
    )

    try:
        raw = await _generate(prompt, max_tokens=300)
        raw = raw.strip()
        if raw.startswith("```"):
            raw = raw.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
        args = json.loads(raw)
        if isinstance(args, list):
            return [str(a) for a in args[:4]]
        return [raw]
    except Exception as exc:
        logger.error("ai_generation_failed", function="export_arguments", error=str(exc))
        return []


async def generate_esg_statement(ctx: dict[str, Any]) -> str:
    """Generate a 3-5 sentence ESG/sustainability statement."""
    summary = _build_product_summary(ctx)
    rag_context, chunk_count = _retrieve_section_context("esg_statement", ctx)

    prompt = ESG_STATEMENT_PROMPT.format(
        retrieved_context=rag_context or "[No context available]",
        product_data=summary,
    )

    try:
        result = await _generate(prompt, max_tokens=300)
        result = _apply_compliance_safety_guard(result, chunk_count, "esg_statement", ctx)
        logger.info("ai_generated", function="esg_statement", length=len(result))
        return result
    except Exception as exc:
        logger.error("ai_generation_failed", function="esg_statement", error=str(exc))
        return ""


async def generate_product_name_en(ctx: dict[str, Any]) -> str:
    """Generate or refine the English product name."""
    name_fr = ctx.get("product_name_fr", "")
    name_en = ctx.get("product_name_en", "")
    brand = ctx.get("brand", "")

    prompt = PRODUCT_NAME_EN_PROMPT.format(
        name_fr=name_fr,
        name_en=name_en,
        brand=brand,
    )

    try:
        result = await _generate(prompt, max_tokens=50)
        return result.strip('"\'')
    except Exception as exc:
        logger.error("ai_generation_failed", function="product_name_en", error=str(exc))
        return name_en or name_fr


async def suggest_hs_code(ctx: dict[str, Any]) -> str:
    """Suggest an HS code based on product characteristics."""
    existing_hs = ctx.get("hs_code", "")
    composition = ctx.get("composition", "")
    name = ctx.get("product_name_en") or ctx.get("product_name_fr", "")

    rag_context, chunk_count = _retrieve_section_context("hs_code", ctx)

    prompt = HS_CODE_SUGGESTION_PROMPT.format(
        retrieved_context=rag_context or "[No context available]",
        product_name=name,
        composition=composition,
        hs_code=existing_hs,
    )

    try:
        result = await _generate(prompt, max_tokens=80)
        # For HS code, we append warning to the explanation line
        if chunk_count < 2:
            result += " (⚠ UNVERIFIED: Insufficient regulatory context)"
            ctx["compliance_generated_without_context"] = True
        return result.strip()
    except Exception as exc:
        logger.error("ai_generation_failed", function="suggest_hs_code", error=str(exc))
        return ""
