"""
ExportConnect — Regulatory KB Ingestion Script (ASCII Version)
==============================================================
Downloads 5 core food/agri regulatory PDFs, extracts text,
chunks them (500 tokens / 50 overlap), and ingests into the
existing ChromaDB `export_knowledge` collection.

Run from project root:
    python ingest_regulatory_docs.py

Requirements (already in requirements.txt):
    pdfplumber, chromadb, sentence-transformers, requests
"""

import hashlib
import io
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

# -- Path setup ----------------------------------------------------------------
ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "modules" / "catalogue"))

# -- Load .env ----------------------------------------------------------------
from dotenv import load_dotenv
load_dotenv(ROOT / ".env", override=True)

import requests

# -- Config --------------------------------------------------------------------
COLLECTION_NAME = "export_knowledge"
CHROMA_PERSIST_DIR = str(ROOT / "knowledge_base" / "chroma_db")
EMBEDDING_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

CHUNK_SIZE_TOKENS = 500
CHUNK_OVERLAP_TOKENS = 50
AVG_CHARS_PER_TOKEN = 4  # rough estimate for token budgeting

DOCUMENTS = [
    {
        "id": "codex-stan-1-1985",
        "title": "Codex STAN 1-1985 - General Standard for the Labelling of Prepackaged Foods",
        "source_url": "https://www.fao.org/fao-who-codexalimentarius/sh-proxy/en/?lnk=1&url=https%3A%2F%2Fworkspace.fao.org%2Fsites%2Fcodex%2FStandards%2FCXS%201-1985%2FCXS_001e.pdf",
        "category": "codex",
        "market": "global",
        "authority": "Codex Alimentarius Commission",
        "document_type": "standard",
        "confidence": "high",
        "effective_date": "1985-01-01",
        "status": "active",
    },
    {
        "id": "codex-stan-193-1995",
        "title": "Codex STAN 193-1995 - General Standard for Contaminants and Toxins in Food",
        "source_url": "https://www.fao.org/fao-who-codexalimentarius/sh-proxy/en/?lnk=1&url=https%3A%2F%2Fworkspace.fao.org%2Fsites%2Fcodex%2FStandards%2FCXS%20193-1995%2FCXS_193e.pdf",
        "category": "codex",
        "market": "global",
        "authority": "Codex Alimentarius Commission",
        "document_type": "standard",
        "confidence": "high",
        "effective_date": "1995-01-01",
        "status": "active",
    },
    {
        "id": "codex-stan-240-2003",
        "title": "Codex STAN 240-2003 - Standard for Edible Fats and Oils Not Covered by Individual Standards",
        "source_url": "https://www.fao.org/fao-who-codexalimentarius/sh-proxy/en/?lnk=1&url=https%3A%2F%2Fworkspace.fao.org%2Fsites%2Fcodex%2FStandards%2FCXS%20240-2003%2FCXS_240e.pdf",
        "category": "codex",
        "market": "global",
        "authority": "Codex Alimentarius Commission",
        "document_type": "standard",
        "confidence": "high",
        "effective_date": "2003-01-01",
        "status": "active",
    },
    {
        "id": "eu-reg-1169-2011",
        "title": "EU Regulation 1169/2011 - Provision of Food Information to Consumers",
        "source_url": "https://www.legislation.gov.uk/eur/2011/1169/data.htm",
        "category": "eu_regulations",
        "market": "eu",
        "authority": "European Parliament and Council",
        "document_type": "regulation",
        "confidence": "high",
        "effective_date": "2011-10-25",
        "status": "active",
    },
    {
        "id": "eu-reg-2018-848",
        "title": "EU Organic Regulation 2018/848 - Organic Production and Labelling of Organic Products",
        "source_url": "https://www.legislation.gov.uk/eur/2018/848/data.htm",
        "category": "eu_regulations",
        "market": "eu",
        "authority": "European Parliament and Council",
        "document_type": "regulation",
        "confidence": "high",
        "effective_date": "2018-05-30",
        "status": "active",
    },
]

# -- Utilities -----------------------------------------------------------------

def download_any(url: str, doc_id: str) -> str | bytes | None:
    """Download content from URL. Returns bytes for PDF, str for HTML/Text."""
    print(f"  [-] Downloading {doc_id}...")
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    }
    try:
        resp = requests.get(url, headers=headers, timeout=60, allow_redirects=True)
        if resp.status_code == 200:
            if url.lower().endswith(".pdf") or "pdf" in resp.headers.get("Content-Type", "").lower():
                print(f"  [OK] Downloaded {len(resp.content):,} bytes (PDF)")
                return resp.content
            else:
                print(f"  [OK] Downloaded {len(resp.text):,} characters (HTML/Text)")
                return resp.text
        else:
            print(f"  [ERR] HTTP {resp.status_code}")
    except Exception as e:
        print(f"  [ERR] {e}")
    return None


def extract_text(content: str | bytes) -> str:
    """Extract clean text from PDF bytes or HTML string."""
    if isinstance(content, bytes):
        try:
            import pdfplumber
            text_parts = []
            with pdfplumber.open(io.BytesIO(content)) as pdf:
                for page in pdf.pages:
                    page_text = page.extract_text()
                    if page_text:
                        text_parts.append(page_text.strip())
            return "\n\n".join(text_parts).strip()
        except Exception as e:
            print(f"  [ERR] pdfplumber failed: {e}")
            return ""
    else:
        # Strip HTML tags
        text = re.sub(r'<[^>]+>', ' ', content)
        # Normalize whitespace
        text = re.sub(r'\s+', ' ', text)
        return text.strip()


def split_into_chunks(text: str, chunk_size: int = CHUNK_SIZE_TOKENS, 
                       overlap: int = CHUNK_OVERLAP_TOKENS) -> list[str]:
    """
    Split text into chunks of ~chunk_size tokens with overlap.
    Uses character approximation (4 chars approx 1 token).
    """
    chunk_chars = chunk_size * AVG_CHARS_PER_TOKEN
    overlap_chars = overlap * AVG_CHARS_PER_TOKEN

    paragraphs = re.split(r'\n\n+', text)
    
    chunks = []
    current_chunk = ""
    
    for para in paragraphs:
        para = para.strip()
        if not para:
            continue
            
        if len(current_chunk) + len(para) > chunk_chars:
            if current_chunk.strip():
                chunks.append(current_chunk.strip())
            overlap_text = current_chunk[-overlap_chars:] if len(current_chunk) > overlap_chars else current_chunk
            current_chunk = overlap_text + "\n\n" + para
        else:
            if current_chunk:
                current_chunk += "\n\n" + para
            else:
                current_chunk = para
    
    if current_chunk.strip():
        chunks.append(current_chunk.strip())
    
    final_chunks = []
    for chunk in chunks:
        if len(chunk) > chunk_chars * 1.5:
            sentences = re.split(r'(?<=[.!?])\s+', chunk)
            sub_chunk = ""
            for sent in sentences:
                if len(sub_chunk) + len(sent) > chunk_chars:
                    if sub_chunk.strip():
                        final_chunks.append(sub_chunk.strip())
                    sub_chunk = sent
                else:
                    sub_chunk += " " + sent if sub_chunk else sent
            if sub_chunk.strip():
                final_chunks.append(sub_chunk.strip())
        else:
            final_chunks.append(chunk)
    
    return [c for c in final_chunks if len(c) >= 50]


def make_chunk_id(doc_id: str, chunk_index: int, content: str) -> str:
    """Deterministic chunk ID."""
    fingerprint = f"{doc_id}::{chunk_index}::{content[:100]}"
    return hashlib.sha256(fingerprint.encode()).hexdigest()[:20]


def make_dedup_key(content: str) -> str:
    """Key for deduplication check (first 100 chars hash)."""
    return hashlib.sha256(content[:100].encode()).hexdigest()[:16]

# -- Main Ingestion -------------------------------------------------------------

def main():
    print("\n" + "="*60)
    print("ExportConnect - Regulatory KB Ingestion")
    print("="*60)

    # -- Init ChromaDB -------------------------------------------------
    print("\n[1/4] Connecting to ChromaDB...")
    try:
        import chromadb
        from chromadb.utils import embedding_functions
    except ImportError:
        print("[!] chromadb not installed. Run: pip install chromadb")
        sys.exit(1)

    Path(CHROMA_PERSIST_DIR).mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=CHROMA_PERSIST_DIR)
    
    emb_fn = embedding_functions.SentenceTransformerEmbeddingFunction(
        model_name=EMBEDDING_MODEL
    )
    
    collection = client.get_or_create_collection(
        name=COLLECTION_NAME,
        embedding_function=emb_fn,
    )
    
    existing_count_before = collection.count()
    print(f"  [OK] Connected. Collection '{COLLECTION_NAME}' has {existing_count_before} existing chunks.")

    # -- Build dedup index from existing data --------------------------
    print("\n[2/4] Building deduplication index...")
    existing_dedup_keys = set()
    if existing_count_before > 0:
        batch_size = 500
        offset = 0
        while offset < existing_count_before:
            batch = collection.get(
                limit=batch_size,
                offset=offset,
                include=["documents"]
            )
            for doc in batch.get("documents", []):
                if doc:
                    existing_dedup_keys.add(make_dedup_key(doc))
            offset += batch_size
        print(f"  [OK] Indexed {len(existing_dedup_keys)} existing chunks for dedup.")
    else:
        print("  [OK] Collection is empty - no dedup needed.")

    # -- Process each document -----------------------------------------
    print("\n[3/4] Processing documents...")
    
    ingestion_report = {}
    all_new_ids = []
    all_new_docs = []
    all_new_metas = []
    
    now_iso = datetime.now(timezone.utc).date().isoformat()

    for doc_meta in DOCUMENTS:
        doc_id = doc_meta["id"]
        print(f"\n-- {doc_meta['title'][:70]}")
        
        report = {
            "downloaded": False,
            "text_chars": 0,
            "total_chunks": 0,
            "new_chunks": 0,
            "skipped_chunks": 0,
            "failed": False,
            "error": None,
        }

        # Download
        content = download_any(doc_meta["source_url"], doc_id)
        if not content:
            report["failed"] = True
            report["error"] = "Download failed"
            ingestion_report[doc_id] = report
            print(f"  [!] Skipping {doc_id} - download failed")
            continue
        
        report["downloaded"] = True

        print(f"  [-] Extracting text...")
        text = extract_text(content)
        
        if not text or len(text) < 100:
            report["failed"] = True
            report["error"] = f"Text extraction failed or too short: {len(text)} chars"
            ingestion_report[doc_id] = report
            print(f"  [!] Skipping {doc_id} - text extraction failed (got {len(text)} chars)")
            continue
        
        report["text_chars"] = len(text)
        print(f"  [OK] Extracted {len(text):,} characters")

        print(f"  [-] Chunking (target: {CHUNK_SIZE_TOKENS} tokens, overlap: {CHUNK_OVERLAP_TOKENS})...")
        chunks = split_into_chunks(text)
        report["total_chunks"] = len(chunks)
        print(f"  [OK] Created {len(chunks)} chunks")

        new_count = 0
        skipped_count = 0
        
        for i, chunk_text in enumerate(chunks):
            dedup_key = make_dedup_key(chunk_text)
            if dedup_key in existing_dedup_keys:
                skipped_count += 1
                continue
            
            chunk_id = make_chunk_id(doc_id, i, chunk_text)
            metadata = {
                "chunk_id": chunk_id,
                "title": doc_meta["title"],
                "source": doc_id,
                "source_url": doc_meta["source_url"],
                "category": doc_meta["category"],
                "market": doc_meta["market"],
                "document_type": doc_meta["document_type"],
                "chunk_type": "mandatory_requirement",
                "authority": doc_meta["authority"],
                "authority_level": "official_standard",
                "confidence": doc_meta["confidence"],
                "source_type": "official_extract",
                "content_authoritativeness": "direct_extract",
                "effective_date": doc_meta["effective_date"],
                "publication_date": doc_meta["effective_date"],
                "last_verified": now_iso,
                "expiry_date": "",
                "superseded_by": "",
                "regulation_version": "1.0",
                "status": doc_meta["status"],
                "chunk_index": i,
                "total_chunks_in_doc": len(chunks),
                "language": "en",
                "embedding_priority": "high",
                "content_hash": hashlib.sha256(chunk_text.encode()).hexdigest(),
            }
            all_new_ids.append(chunk_id)
            all_new_docs.append(chunk_text)
            all_new_metas.append(metadata)
            existing_dedup_keys.add(dedup_key)
            new_count += 1
        
        report["new_chunks"] = new_count
        report["skipped_chunks"] = skipped_count
        ingestion_report[doc_id] = report
        print(f"  [OK] {new_count} new chunks | {skipped_count} skipped (duplicate)")

    # -- Batch upsert into ChromaDB ------------------------------------
    if all_new_ids:
        print(f"\n  Upserting {len(all_new_ids)} total new chunks into ChromaDB...")
        UPSERT_BATCH = 100
        upserted = 0
        for i in range(0, len(all_new_ids), UPSERT_BATCH):
            batch_ids = all_new_ids[i:i + UPSERT_BATCH]
            batch_docs = all_new_docs[i:i + UPSERT_BATCH]
            batch_metas = all_new_metas[i:i + UPSERT_BATCH]
            collection.upsert(ids=batch_ids, documents=batch_docs, metadatas=batch_metas)
            upserted += len(batch_ids)
            print(f"  ... {upserted}/{len(all_new_ids)} upserted")
        print(f"\n  [OK] Upsert complete.")
    else:
        print("\n  [OK] No new chunks to upsert.")

    # -- Verify with test query ----------------------------------------
    print("\n[4/4] Running verification query...")
    test_query = "edible oils EU organic labelling export"
    try:
        results = collection.query(
            query_texts=[test_query],
            n_results=10,
            include=["documents", "metadatas", "distances"],
        )
        chunks_returned = results["documents"][0] if results["documents"] else []
        distances = results["distances"][0] if results["distances"] else []
        metadatas = results["metadatas"][0] if results["metadatas"] else []
        print(f"\n  Query: \"{test_query}\"")
        print(f"  Results returned: {len(chunks_returned)}\n")
        high_score_count = 0
        for j, (doc, dist, meta) in enumerate(zip(chunks_returned, distances, metadatas)):
            score = round(1 / (1 + dist), 3)
            flag = "[OK]" if score >= 0.40 else "[!!]"
            if score >= 0.40: high_score_count += 1
            source = meta.get("source", "unknown")
            print(f"  {flag} [{j+1}] Score: {score:.3f} | Source: {source}")
            print(f"       Preview: {doc[:120].replace(chr(10), ' ')}...")
            print()
        if high_score_count < 3:
            print(f"\n  [!] WARNING: Only {high_score_count} chunks scored above 0.40.")
        else:
            print(f"  [OK] {high_score_count} chunks scored above 0.40 - RAG is working well.")
    except Exception as e:
        print(f"  [!] Verification query failed: {e}")

    # -- Final Report --------------------------------------------------
    total_after = collection.count()
    print("\n" + "="*60)
    print("INGESTION REPORT")
    print("="*60)
    print(f"{'Document':<40} {'Chunks':>8} {'New':>6} {'Skip':>6} {'Status':>10}")
    print("-"*60)
    for doc_id, rep in ingestion_report.items():
        status = "[FAILED]" if rep["failed"] else "[OK]"
        print(f"{doc_id:<40} {rep['total_chunks']:>8} {rep['new_chunks']:>6} {rep['skipped_chunks']:>6} {status:>10}")
    print("-"*60)
    print(f"Total chunks in collection before: {existing_count_before}")
    print(f"Total chunks in collection after:  {total_after}")
    print(f"Net new chunks added:              {total_after - existing_count_before}")
    print("="*60)

if __name__ == "__main__":
    main()
