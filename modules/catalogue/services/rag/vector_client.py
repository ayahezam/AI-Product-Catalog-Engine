"""
ExportConnect — RAG Vector Client.
Uses ChromaDB and sentence-transformers to index and search
trade regulations and export documentation.

Ingestion: Parses YAML frontmatter as metadata (never embedded).
           Embeds only the text content below the frontmatter.
           Ensures idempotent ingestion with deterministic IDs.
Retrieval: Supports filtering by market, category, confidence level.
"""

import os
import hashlib
import json
import time
import re
from pathlib import Path
from collections import Counter
from datetime import datetime, timezone
from typing import Any

import frontmatter
import structlog

from config import get_settings

logger = structlog.get_logger(__name__)

# Constants
COLLECTION_NAME = "export_knowledge"
# Minimum relevance score (below this, results are discarded)
MIN_RELEVANCE_SCORE = 0.3

_OTEL_WARNED = False
_chroma_bundle: tuple[Any, Any] | None = None
_chroma_import_error: str | None = None

_OTEL_PIP_HINT = (
    "pip install 'opentelemetry-api==1.41.1' 'opentelemetry-sdk==1.41.1' "
    "'opentelemetry-semantic-conventions==0.62b1'"
)


def _warn_if_opentelemetry_incompatible() -> None:
    """ChromaDB expects a recent opentelemetry-api (context recursion guard)."""
    global _OTEL_WARNED
    if _OTEL_WARNED:
        return
    _OTEL_WARNED = True
    try:
        from opentelemetry.context import _ON_EMIT_RECURSION_COUNT_KEY  # noqa: F401
    except ImportError as exc:
        logger.error(
            "opentelemetry_incompatible_chromadb_rag",
            error=str(exc),
            fix_cmd=_OTEL_PIP_HINT,
        )


def _ensure_chromadb_loaded() -> tuple[Any, Any]:
    """Lazy-import ChromaDB so a bad OTEL stack fails with a clear message."""
    global _chroma_bundle, _chroma_import_error
    _warn_if_opentelemetry_incompatible()
    if _chroma_bundle is not None:
        return _chroma_bundle
    if _chroma_import_error is not None:
        raise RuntimeError(_chroma_import_error)
    try:
        import chromadb as _chromadb
        from chromadb.utils import embedding_functions as _embedding_functions
    except Exception as exc:
        _chroma_import_error = (
            f"ChromaDB could not be loaded ({exc!r}). "
            f"If you see OpenTelemetry errors, run: {_OTEL_PIP_HINT}"
        )
        logger.error("chromadb_import_failed", error=str(exc))
        raise RuntimeError(_chroma_import_error) from exc
    _chroma_bundle = (_chromadb, _embedding_functions)
    return _chroma_bundle


def get_chroma_client() -> Any:
    """Initialize or retrieve the ChromaDB client pointing to persistent storage."""
    chromadb, _ = _ensure_chromadb_loaded()
    settings = get_settings()
    persist_dir = settings.CHROMA_PERSIST_DIR
    os.makedirs(persist_dir, exist_ok=True)
    try:
        return chromadb.PersistentClient(path=str(persist_dir))
    except Exception as exc:
        logger.error("chromadb_persistent_client_failed", error=str(exc))
        raise RuntimeError(
            f"ChromaDB PersistentClient failed ({exc!r}). Try: {_OTEL_PIP_HINT}"
        ) from exc


def get_embedding_function(model_name: str | None = None):
    """Retrieve the sentence-transformers embedding function."""
    _, embedding_functions = _ensure_chromadb_loaded()
    settings = get_settings()
    model = model_name or settings.EMBEDDING_MODEL
    return embedding_functions.SentenceTransformerEmbeddingFunction(
        model_name=model
    )


def _get_guarded_collection(client, settings, emb_fn):
    """
    Retrieves the collection while enforcing embedding model consistency.
    If no model is recorded, it 'claims' the collection for the current model.
    If a mismatch is detected, it raises a RuntimeError.
    """
    collection = client.get_or_create_collection(
        name=COLLECTION_NAME,
        embedding_function=emb_fn,
    )

    # Check collection metadata for model consistency
    metadata = collection.metadata or {}
    stored_model = metadata.get("embedding_model")

    if not stored_model:
        # Case A: No model stored - Check if collection has data
        existing_count = collection.count()
        if existing_count > 0:
            warning_msg = (
                f"\nWARNING: ChromaDB collection '{COLLECTION_NAME}' has no embedding model recorded.\n"
                f"Assuming current config model: {settings.EMBEDDING_MODEL}\n"
                f"Writing this model as the permanent model for this collection.\n"
                f"If this assumption is wrong, delete the collection and rebuild.\n"
                f"Collection path: {settings.CHROMA_PERSIST_DIR}\n"
            )
            print(warning_msg)
            logger.warning("rag_claiming_collection_model", model=settings.EMBEDDING_MODEL, count=existing_count)
            
            # Claim it
            new_metadata = {**(metadata or {}), "embedding_model": settings.EMBEDDING_MODEL}
            collection.modify(metadata=new_metadata)
        else:
            # Empty collection - just set the model
            new_metadata = {**(metadata or {}), "embedding_model": settings.EMBEDDING_MODEL}
            collection.modify(metadata=new_metadata)
    
    elif stored_model != settings.EMBEDDING_MODEL:
        # Case C: Mismatch
        error_msg = (
            f"CRITICAL: Embedding model mismatch! "
            f"Index built with [{stored_model}] but config specifies [{settings.EMBEDDING_MODEL}]. "
            f"Blocking operations to prevent index corruption.\n"
            f"TO FIX: Revert config.EMBEDDING_MODEL or run: "
            f"python -m modules.catalogue.services.rag.rebuild_collection --confirm --new-model \"{settings.EMBEDDING_MODEL}\""
        )
        logger.error("rag_model_mismatch", stored=stored_model, current=settings.EMBEDDING_MODEL)
        raise RuntimeError(error_msg)

    return collection


# ═══════════════════════════════════════════════════════════════════════════
# ID & HASH UTILS
# ═══════════════════════════════════════════════════════════════════════════

def generate_chunk_id(source_url: str, chunk_index: int, content: str) -> str:
    """
    Generates a deterministic ID for a chunk.
    Ensures that same content from same source always has same ID.
    """
    fingerprint = f"{source_url}::{chunk_index}::{content[:100]}"
    return hashlib.sha256(fingerprint.encode()).hexdigest()[:16]


def generate_content_hash(content: str) -> str:
    """Generates a hash of the content to detect changes."""
    return hashlib.sha256(content.encode()).hexdigest()


# ═══════════════════════════════════════════════════════════════════════════
# INGESTION
# ═══════════════════════════════════════════════════════════════════════════

def ingest_documents(docs_dir: Path | str) -> dict:
    """
    Reads all .txt files from docs_dir recursively.
    Parses YAML frontmatter as metadata.
    Enforces idempotency using deterministic IDs and content hashes.
    Upserts only new or changed chunks into ChromaDB.

    Returns ingestion report dict.
    """
    t0 = time.time()
    settings = get_settings()
    client = get_chroma_client()
    emb_fn = get_embedding_function()

    # Guarded collection retrieval
    collection = _get_guarded_collection(client, settings, emb_fn)

    docs_path = Path(docs_dir)
    if not docs_path.exists():
        logger.warning("rag_docs_dir_not_found", path=str(docs_path))
        return _empty_report()

    # ── Phase 0: Migration (Item 4) ─────────────────────────────────────
    # Ensure legacy chunks have a status field
    existing_all = collection.get(include=["metadatas"])
    needs_migration = [
        id_ for id_, meta in zip(existing_all["ids"], existing_all["metadatas"])
        if "status" not in meta
    ]
    if needs_migration:
        logger.info("rag_status_migration_started", count=len(needs_migration))
        for i in range(0, len(needs_migration), 100):
            batch_ids = needs_migration[i:i+100]
            # Fetch fresh metadatas for this batch
            batch_data = collection.get(ids=batch_ids, include=["metadatas"])
            batch_metas = [
                {**meta, "status": "active"}
                for meta in batch_data["metadatas"]
            ]
            collection.update(ids=batch_ids, metadatas=batch_metas)
        logger.info("rag_status_migration_complete", migrated=len(needs_migration))

    # ── Phase 1: Prepare Chunks ──────────────────────────────────────────
    prepared_chunks = []
    category_counter = Counter()
    market_counter = Counter()
    confidence_counter = Counter()
    status_counter = Counter()
    missing_effective_date = 0
    total_words = 0
    total_files = 0
    errors = []

    all_files = list(docs_path.rglob("*.txt")) + list(docs_path.rglob("*.md"))
    for file_path in sorted(all_files):
        total_files += 1
        try:
            post = frontmatter.load(str(file_path))
            content = post.content.strip()
            meta_dict = dict(post.metadata)

            if not content:
                errors.append({"file": file_path.name, "error": "Empty content"})
                continue

            # Check for missing effective_date
            if not meta_dict.get("effective_date"):
                missing_effective_date += 1

            # Generate IDs and hashes
            source_url = meta_dict.get("source_url", file_path.name)
            # Find index if it's a part of a document (doc_01.txt -> 1)
            chunk_index = 0
            match = re.search(r"_(\d+)$", file_path.stem)
            if match:
                chunk_index = int(match.group(1))

            chunk_id = generate_chunk_id(source_url, chunk_index, content)
            content_hash = generate_content_hash(content)

            # Normalize metadata
            meta_normalized = {}
            for k, v in meta_dict.items():
                key_lower = k.lower()
                if isinstance(v, list) and len(v) == 1 and isinstance(v[0], (str, int, float, bool)):
                    meta_normalized[key_lower] = v[0]
                elif isinstance(v, (dict, list)):
                    meta_normalized[key_lower] = json.dumps(v)
                elif isinstance(v, (str, int, float, bool)):
                    meta_normalized[key_lower] = v
                else:
                    meta_normalized[key_lower] = str(v)

            meta_normalized.setdefault("source", file_path.name)
            meta_normalized.setdefault("title", file_path.stem.replace("_", " ").title())
            meta_normalized["content_hash"] = content_hash

            # Track stats
            category = meta_normalized.get("category", "uncategorized")
            market = meta_normalized.get("market", "unknown")
            confidence = meta_normalized.get("confidence", "unknown")
            status = meta_normalized.get("status", "active")
            word_count = len(content.split())

            category_counter[category] += 1
            market_counter[market] += 1
            confidence_counter[confidence] += 1
            status_counter[status] += 1
            total_words += word_count

            prepared_chunks.append({
                "id": chunk_id,
                "document": content,
                "metadata": meta_normalized,
                "content_hash": content_hash
            })

        except Exception as e:
            errors.append({"file": file_path.name, "error": str(e)})
            logger.error("rag_prepare_file_error", file=file_path.name, error=str(e))

    # ── Phase 2: Idempotent Pre-check (Batched) ─────────────────────────
    new_count = 0
    updated_count = 0
    skipped_count = 0

    to_upsert_ids = []
    to_upsert_docs = []
    to_upsert_metas = []

    # Batch IDs for checking existing chunks (Batch size 50)
    CHECK_BATCH_SIZE = 50
    for i in range(0, len(prepared_chunks), CHECK_BATCH_SIZE):
        batch = prepared_chunks[i:i + CHECK_BATCH_SIZE]
        batch_ids = [c["id"] for c in batch]
        
        existing = collection.get(ids=batch_ids, include=["metadatas"])
        existing_metas = {id: meta for id, meta in zip(existing["ids"], existing["metadatas"])} if existing else {}

        for chunk in batch:
            cid = chunk["id"]
            if cid not in existing_metas:
                # Completely new
                new_count += 1
                to_upsert_ids.append(cid)
                to_upsert_docs.append(chunk["document"])
                to_upsert_metas.append(chunk["metadata"])
            else:
                # Exists - check if content hash matches
                stored_hash = existing_metas[cid].get("content_hash")
                if stored_hash == chunk["content_hash"]:
                    skipped_count += 1
                else:
                    updated_count += 1
                    to_upsert_ids.append(cid)
                    to_upsert_docs.append(chunk["document"])
                    to_upsert_metas.append(chunk["metadata"])

    # ── Phase 3: Execute Upsert (Batched) ───────────────────────────────
    if to_upsert_ids:
        UPSERT_BATCH_SIZE = 100
        for i in range(0, len(to_upsert_ids), UPSERT_BATCH_SIZE):
            collection.upsert(
                ids=to_upsert_ids[i:i + UPSERT_BATCH_SIZE],
                documents=to_upsert_docs[i:i + UPSERT_BATCH_SIZE],
                metadatas=to_upsert_metas[i:i + UPSERT_BATCH_SIZE],
            )
        logger.info(
            "rag_upsert_complete", 
            new=new_count, 
            updated=updated_count, 
            skipped=skipped_count
        )
    else:
        logger.info("rag_ingestion_no_changes", skipped=skipped_count)

    duration = time.time() - t0
    report = {
        "total_files": total_files,
        "total_chunks": len(prepared_chunks),
        "new": new_count,
        "updated": updated_count,
        "skipped": skipped_count,
        "failed": len(errors),
        "errors": errors,
        "by_category": dict(category_counter),
        "by_market": dict(market_counter),
        "by_confidence": dict(confidence_counter),
        "by_status": dict(status_counter),
        "missing_effective_date": missing_effective_date,
        "total_words_ingested": total_words,
        "duration_seconds": round(duration, 2)
    }

    _log_ingestion_event(report, settings)
    _print_ingestion_report(report)
    return report


def _log_ingestion_event(report: dict, settings):
    """Appends ingestion metadata to a JSONL log file."""
    log_path = Path(settings.INGESTION_LOG_PATH)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    
    event = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "embedding_model": settings.EMBEDDING_MODEL,
        "new": report["new"],
        "updated": report["updated"],
        "skipped": report["skipped"],
        "total_chunks": report["total_chunks"],
        "duration_seconds": report["duration_seconds"],
    }
    
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(event) + "\n")


def _empty_report() -> dict:
    return {
        "total_files": 0, "total_chunks": 0, "new": 0, "updated": 0, 
        "skipped": 0, "failed": 0, "errors": [], "by_category": {}, 
        "by_market": {}, "by_confidence": {}, "by_status": {},
        "missing_effective_date": 0, "total_words_ingested": 0,
        "duration_seconds": 0
    }


def _print_ingestion_report(report: dict):
    """Print a formatted ingestion report to console."""
    cat_lines = "\n".join(
        f"  {cat + ':':25s} {count} chunks"
        for cat, count in sorted(report["by_category"].items())
    )
    mkt_lines = "\n".join(
        f"  {mkt + ':':25s} {count} chunks"
        for mkt, count in sorted(report["by_market"].items())
    )
    conf_lines = "\n".join(
        f"  {conf + ':':25s} {count} chunks"
        for conf, count in sorted(report["by_confidence"].items())
    )
    status_lines = "\n".join(
        f"  {stat + ':':25s} {count} chunks"
        for stat, count in sorted(report["by_status"].items())
    )
    err_lines = ""
    if report["errors"]:
        err_lines = "\nErrors:\n" + "\n".join(
            f"  X {e['file']}: {e['error']}" for e in report["errors"]
        )

    print(f"""
===============================================
RAG INGESTION COMPLETE
---------------------------------------------
Total files processed: {report['total_files']}
Total chunks analyzed: {report['total_chunks']}
  - New:               {report['new']}
  - Updated:           {report['updated']}
  - Skipped (Unchanged): {report['skipped']}
  - Failed:            {report['failed']}

By category:
{cat_lines}

By market:
{mkt_lines}

By confidence level:
{conf_lines}

By status:
{status_lines}

Missing effective_date: {report['missing_effective_date']}
Total words in knowledge base: {report['total_words_ingested']}
Duration: {report['duration_seconds']}s
{err_lines}
===============================================
""")


# ═══════════════════════════════════════════════════════════════════════════
# RETRIEVAL
# ═══════════════════════════════════════════════════════════════════════════

QUERY_CATEGORY_HINTS = {
    "reach": "eu_chemical_regulations",
    "svhc": "eu_chemical_regulations",
    "echa": "eu_chemical_regulations",
}

def retrieve_context(
    query: str,
    n_results: int = 5,
    filter_market: str | None = None,
    filter_category: str | None = None,
    min_confidence: str = "medium",
    section_name: str | None = None,
    include_superseded: bool = False,
) -> dict:
    """
    Retrieves relevant knowledge chunks for a given query.
    """
    # Apply category routing hint if no explicit category is provided
    if not filter_category:
        lower_query = query.lower()
        for hint_word, hint_category in QUERY_CATEGORY_HINTS.items():
            if hint_word in lower_query:
                filter_category = hint_category
                break

    settings = get_settings()
    client = get_chroma_client()
    emb_fn = get_embedding_function()

    try:
        # Guarded collection retrieval
        collection = _get_guarded_collection(client, settings, emb_fn)
    except ValueError:
        logger.warning("rag_search_no_collection", query=query)
        return {"chunks": [], "query_used": query, "filters_applied": {}, "total_found": 0}
    except RuntimeError as e:
        # Re-raise guard exceptions directly
        raise e

    # ── Build ChromaDB where filter ────────────────────────────────────
    where_clauses = []
    if filter_market:
        where_clauses.append({"market": filter_market.lower()})
    if filter_category:
        where_clauses.append({"category": filter_category.lower()})
    if section_name:
        where_clauses.append({"section_name": section_name.lower()})
    
    # Status filtering (Item 4)
    # Whitelist approach to avoid jurisdictional leakage and handle missing fields
    if not include_superseded:
        where_clauses.append({"status": {"$in": ["active", "under_review", "draft", "unknown"]}})

    # Confidence filtering
    if min_confidence == "high":
        where_clauses.append({"confidence": "high"})
    elif min_confidence == "medium":
        where_clauses.append({"confidence": {"$in": ["high", "medium"]}})

    where_filter = None
    if len(where_clauses) == 1:
        where_filter = where_clauses[0]
    elif len(where_clauses) > 1:
        where_filter = {"$and": where_clauses}

    filters_applied = {
        "market": filter_market,
        "category": filter_category,
        "min_confidence": min_confidence,
        "section_name": section_name,
    }

    # ── Query ChromaDB ─────────────────────────────────────────────────
    try:
        results = collection.query(
            query_texts=[query],
            n_results=n_results,
            where=where_filter,
            include=["documents", "metadatas", "distances"],
        )
    except Exception as e:
        # DO NOT fallback to unfiltered query — prevent jurisdictional leakage
        logger.warning("rag_filtered_query_failed", error=str(e), filters=filters_applied)
        return {
            "chunks": [],
            "query_used": query,
            "filters_applied": filters_applied,
            "total_found": 0,
            "error": f"Filtered query failed: {str(e)}. Retry without filters explicitly if needed."
        }

    # ── Process results ────────────────────────────────────────────────
    chunks = []

    if results and results.get("documents") and results["documents"][0]:
        for doc, meta, dist in zip(
            results["documents"][0],
            results["metadatas"][0],
            results["distances"][0],
        ):
            # Convert L2 distance to relevance score: score = 1 / (1 + distance)
            score = 1 / (1 + dist)

            if score < MIN_RELEVANCE_SCORE:
                continue

            chunks.append({
                "content": doc,
                "metadata": meta,
                "relevance_score": round(score, 3),
                "source_url": meta.get("source_url", ""),
                "confidence": meta.get("confidence", "unknown"),
            })

    # ── Fallback if strict confidence filter yields 0 results ──────────
    if not chunks and min_confidence in ["high", "medium"]:
        logger.info("rag_search_fallback", query=query, reason="Zero results with strict confidence filter")
        
        # Strip out the confidence filter but keep others
        fallback_clauses = [c for c in where_clauses if "confidence" not in c]
        fallback_filter = None
        if len(fallback_clauses) == 1:
            fallback_filter = fallback_clauses[0]
        elif len(fallback_clauses) > 1:
            fallback_filter = {"$and": fallback_clauses}
            
        try:
            fallback_results = collection.query(
                query_texts=[query],
                n_results=3,  # Top-3 regardless
                where=fallback_filter,
                include=["documents", "metadatas", "distances"],
            )
            
            if fallback_results and fallback_results.get("documents") and fallback_results["documents"][0]:
                for doc, meta, dist in zip(
                    fallback_results["documents"][0],
                    fallback_results["metadatas"][0],
                    fallback_results["distances"][0],
                ):
                    score = 1 / (1 + dist)
                    if score < MIN_RELEVANCE_SCORE:
                        continue
                        
                    chunks.append({
                        "content": doc,
                        "metadata": meta,
                        "relevance_score": round(score, 3),
                        "source_url": meta.get("source_url", ""),
                        "confidence": "low_confidence_fallback",
                    })
        except Exception as e:
            logger.warning("rag_fallback_query_failed", error=str(e))

    logger.info(
        "rag_search_complete",
        query=query[:80],
        matches=len(chunks),
        filters=filters_applied,
    )

    return {
        "chunks": chunks,
        "query_used": query,
        "filters_applied": filters_applied,
        "total_found": len(chunks),
    }


def format_retrieved_context(chunks: list[dict]) -> str:
    """
    Formats retrieved chunks for injection into prompts.
    Each chunk includes source attribution and relevance score.
    """
    if not chunks:
        return ""

    lines = []
    for i, chunk in enumerate(chunks, 1):
        meta = chunk.get("metadata", {})
        lines.append(
            f"[Source {i}: {meta.get('title', 'Unknown')} "
            f"({meta.get('authority', '')}) "
            f"— Relevance: {chunk['relevance_score']}]\n"
            f"{chunk['content']}\n"
        )
    return "\n".join(lines)


# ═══════════════════════════════════════════════════════════════════════════
# LEGACY COMPATIBILITY
# ═══════════════════════════════════════════════════════════════════════════

def search_knowledge_base(query: str, k: int = 3) -> list[dict]:
    """
    Legacy search function — wraps retrieve_context for backward compatibility
    with existing pipeline.py code.
    """
    result = retrieve_context(query=query, n_results=k, min_confidence="low")
    return [
        {
            "text": chunk["content"],
            "source": chunk["metadata"].get("title", chunk["metadata"].get("source", "Unknown")),
            "distance": 1 / chunk["relevance_score"] - 1 if chunk["relevance_score"] > 0 else 999,
        }
        for chunk in result["chunks"]
    ]
