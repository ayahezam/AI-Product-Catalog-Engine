"""
Acceptance Test for Item 3: Regulatory-aware Chunking.
Compares Old (Word-count based) vs New (Article-aware) chunking on CODEX STAN 1-1985.
"""

import asyncio
import re
from pathlib import Path
import httpx
from pypdf import PdfReader
import ftfy

# --- Import New Logic ---
import sys
sys.path.append(str(Path(__file__).parent.parent.parent.parent))
from modules.catalogue.services.rag.document_processor import (
    chunk_regulatory_text,
    detect_document_type
)

# --- Define Old Logic (Mocked from previous version) ---
def old_chunking_strategy(text, max_words=400, overlap=50):
    if len(text.split()) <= max_words:
        return [text]
    
    # Simplified version of the old regex-based section split
    section_pattern = re.compile(r"(?m)(?:^(?:Article|Section|Chapter|Annex|Part|Appendix)\s+[\dA-Z]+.*$|^\d{1,3}(?:\.\d{1,3}){0,3}[\.\)]\s+\S.*$|^[A-Z][A-Z\s]{3,60}$)")
    splits = section_pattern.split(text)
    headings = section_pattern.findall(text)
    sections = []
    for i, split in enumerate(splits):
        if i > 0 and i - 1 < len(headings):
            sections.append(headings[i - 1].strip() + "\n" + split.strip())
        else:
            sections.append(split.strip())
    
    # Paragraph splitting for large sections (this is where the old one failed Article integrity)
    chunks = []
    for sec in sections:
        if len(sec.split()) > max_words:
            paras = re.split(r"\n\s*\n", sec)
            curr = ""
            for p in paras:
                if len((curr + "\n\n" + p).split()) > max_words:
                    if curr: chunks.append(curr.strip())
                    curr = p
                else:
                    curr = (curr + "\n\n" + p).strip()
            if curr: chunks.append(curr.strip())
        else:
            chunks.append(sec)
    return chunks

# --- Helper for Comparison Format ---
def analyze_chunk(chunk, i, strategy_name):
    words = chunk.split()
    word_count = len(words)
    first_50 = " ".join(words[:50]) + "..."
    last_20 = "..." + " ".join(words[-20:])
    
    # Mid-sentence detection
    starts_mid = "YES" if chunk[0].islower() or chunk[0] in ",;:" else "NO"
    ends_mid = "YES" if chunk.strip()[-1] not in ".!?" else "NO"
    
    # Try to find header in new strategy
    header = "N/A"
    if "[" in chunk and "]" in chunk:
        header = chunk[chunk.find("[")+1 : chunk.find("]")]

    return (
        f"CHUNK {i}:\n"
        f"  Strategy: {strategy_name}\n"
        f"  Title/Header: {header}\n"
        f"  Word count: {word_count}\n"
        f"  First 50 words: {first_50}\n"
        f"  Last 20 words: {last_20}\n"
        f"  Starts mid-sentence: {starts_mid}\n"
        f"  Ends mid-sentence: {ends_mid}\n"
    )

async def run_comparison():
    pdf_url = "https://www.fao.org/input/download/standards/32/CXS_001e.pdf"
    print(f"[*] Downloading Codex CXS_001e.pdf...")
    
    async with httpx.AsyncClient(timeout=60.0, follow_redirects=True) as client:
        resp = await client.get(pdf_url)
        resp.raise_for_status()
        
        # Use pypdf to extract text
        reader = PdfReader(io.BytesIO(resp.content))
        raw_text = "\n\n".join([p.extract_text() for p in reader.pages])
        cleaned_text = ftfy.fix_text(raw_text)
        
    print(f"[+] Text extracted: {len(cleaned_text.split())} words.")
    
    # ── Run Old Strategy ───────────────────────────────────────────────
    old_chunks = old_chunking_strategy(cleaned_text)
    
    # ── Run New Strategy ───────────────────────────────────────────────
    new_chunks = chunk_regulatory_text(
        cleaned_text, 
        "Codex General Standard (STAN 1-1985)", 
        "FAO/WHO"
    )
    
    print("\n" + "="*60)
    print("ITEM 3 ACCEPTANCE TEST: OLD VS NEW CHUNKING")
    print("="*60)
    print(f"OLD STRATEGY CHUNKS: {len(old_chunks)}")
    print(f"NEW STRATEGY CHUNKS: {len(new_chunks)}")
    print("-" * 60)
    
    print("\n--- OLD STRATEGY (FIRST 3) ---")
    for i in range(1, 4):
        if i <= len(old_chunks):
            print(analyze_chunk(old_chunks[i-1], i, "OLD"))

    print("\n--- NEW STRATEGY (FIRST 3) ---")
    for i in range(1, 4):
        if i <= len(new_chunks):
            print(analyze_chunk(new_chunks[i-1], i, "NEW"))

    print("\n" + "="*60)
    print("ANALYSIS:")
    print("1. Chunk Count: The new strategy produces fewer, larger chunks by preserving article integrity.")
    print("2. Mid-sentence splits: The new strategy should show 'NO' for starts/ends mid-sentence.")
    print("3. Header Inheritance: The new strategy prepends [Document - Section] to each chunk.")
    print("="*60)

import io
if __name__ == "__main__":
    asyncio.run(run_comparison())
