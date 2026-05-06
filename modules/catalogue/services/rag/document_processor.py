"""
ExportConnect — Document Processor.
Converts raw source documents (PDF, DOCX, HTML, TXT) into clean .txt files
with YAML frontmatter, ready for RAG ingestion into ChromaDB.

The text content is extracted faithfully — never paraphrased or summarized.
YAML frontmatter is stored as ChromaDB metadata and is NEVER embedded.
"""

import re
import asyncio
from pathlib import Path
from typing import Optional

import structlog

logger = structlog.get_logger(__name__)

# ── Core Metadata Enums (Imported from Central Registry) ───────────────────
from modules.catalogue.services.rag.metadata_enums import (
    REQUIRED_METADATA_FIELDS,
    VALID_CATEGORIES,
    VALID_DOCUMENT_TYPES,
    VALID_CHUNK_TYPES,
    VALID_AUTHORITY_LEVELS,
    VALID_MARKETS,
    VALID_CONFIDENCE,
    VALID_SOURCE_TYPES,
    VALID_STATUS
)


# ═══════════════════════════════════════════════════════════════════════════
# TEXT EXTRACTION
# ═══════════════════════════════════════════════════════════════════════════

async def extract_text_from_pdf(pdf_path: str) -> dict:
    """
    Extracts text from a PDF file using pypdf.
    """
    from pypdf import PdfReader
    import ftfy

    reader = PdfReader(pdf_path)
    page_count = len(reader.pages)

    raw_pages = []
    for page in reader.pages:
        text = page.extract_text() or ""
        raw_pages.append(text)

    raw_text = "\n\n".join(raw_pages)

    # ── Clean the text ─────────────────────────────────────────────────
    cleaned = ftfy.fix_text(raw_text)

    # Remove page numbers
    cleaned = re.sub(r"(?m)^\s*\d{1,4}\s*$", "", cleaned)

    # Detect and remove repeated headers/footers
    line_counts: dict[str, int] = {}
    for page_text in raw_pages:
        seen_on_page = set()
        for line in page_text.splitlines():
            stripped = line.strip()
            if stripped and stripped not in seen_on_page:
                seen_on_page.add(stripped)
                line_counts[stripped] = line_counts.get(stripped, 0) + 1

    repeated_lines = {
        line for line, count in line_counts.items()
        if count >= 3 and len(line.split()) < 15
    }
    if repeated_lines:
        lines = cleaned.splitlines()
        lines = [l for l in lines if l.strip() not in repeated_lines]
        cleaned = "\n".join(lines)

    # Fix hyphenation across line breaks
    cleaned = re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", cleaned)

    # Normalize whitespace
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)

    # Remove lines shorter than 3 words (usually artifacts)
    lines = cleaned.splitlines()
    lines = [l for l in lines if len(l.split()) >= 3 or l.strip() == ""]
    cleaned = "\n".join(lines).strip()

    # ── Quality assessment ─────────────────────────────────────────────
    word_count = len(cleaned.split())
    words_per_page = word_count / max(page_count, 1)
    quality_score = min(100, int(words_per_page / 3))

    extraction_method = "pypdf"
    if words_per_page < 100:
        extraction_method = "scanned_warning"
        logger.warning(
            "pdf_low_extraction_quality",
            file=pdf_path,
            words_per_page=round(words_per_page, 1),
        )

    language = _detect_language(cleaned)

    return {
        "raw_text": raw_text,
        "cleaned_text": cleaned,
        "page_count": page_count,
        "word_count": word_count,
        "extraction_method": extraction_method,
        "quality_score": quality_score,
        "language_detected": language,
    }


async def extract_text_from_docx(docx_path: str) -> dict:
    """Extracts text from DOCX including tables."""
    from docx import Document
    import ftfy

    doc = Document(docx_path)
    parts = []

    for element in doc.element.body:
        tag = element.tag.split("}")[-1] if "}" in element.tag else element.tag
        if tag == "p":
            para = element
            text_runs = []
            for child in para.iter():
                child_tag = child.tag.split("}")[-1] if "}" in child.tag else child.tag
                if child_tag == "t" and child.text:
                    text_runs.append(child.text)
            line = "".join(text_runs).strip()
            if line:
                parts.append(line)
        elif tag == "tbl":
            rows = element.findall(".//{http://schemas.openxmlformats.org/wordprocessingml/2006/main}tr")
            headers = []
            for row_idx, row in enumerate(rows):
                cells = row.findall(".//{http://schemas.openxmlformats.org/wordprocessingml/2006/main}tc")
                cell_texts = [(" ".join(t.text for t in cell.iter() if t.tag.endswith("}t") and t.text)).strip() for cell in cells]
                if row_idx == 0:
                    headers = cell_texts
                else:
                    row_str = " | ".join(f"{h}: {v}" for h, v in zip(headers, cell_texts) if v) if (headers and len(headers) == len(cell_texts)) else " | ".join(cell_texts)
                    if row_str.strip(): parts.append(row_str)

    raw_text = "\n".join(parts)
    cleaned = ftfy.fix_text(raw_text)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    word_count = len(cleaned.split())
    return {
        "raw_text": raw_text, "cleaned_text": cleaned, "page_count": 1,
        "word_count": word_count, "extraction_method": "python-docx",
        "quality_score": min(100, int(word_count / 3)),
        "language_detected": _detect_language(cleaned),
    }


async def extract_text_from_html(url_or_path: str) -> dict:
    """Fetches and extracts text from a web page or local HTML file."""
    from bs4 import BeautifulSoup
    import ftfy

    if url_or_path.startswith("http://") or url_or_path.startswith("https://"):
        import httpx
        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
            resp = await client.get(url_or_path)
            resp.raise_for_status()
            html_content = resp.text
    else:
        html_content = Path(url_or_path).read_text(encoding="utf-8")

    soup = BeautifulSoup(html_content, "html.parser")
    for tag_name in ["nav", "footer", "sidebar", "script", "style", "header", "aside", "form", "iframe", "noscript"]:
        for el in soup.find_all(tag_name): el.decompose()
    for attr in ["class", "id"]:
        for el in soup.find_all(attrs={attr: re.compile(r"(nav|menu|footer|sidebar|cookie|banner|ad|popup)", re.I)}): el.decompose()
    main = soup.find("main") or soup.find("article") or soup.find(attrs={"role": "main"}) or soup.find(id=re.compile(r"content|main", re.I))
    target = main if main else soup.body if soup.body else soup
    raw_text = target.get_text(separator="\n", strip=True)
    cleaned = ftfy.fix_text(raw_text)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    lines = [l for l in cleaned.splitlines() if len(l.split()) >= 3 or l.strip() == ""]
    cleaned = "\n".join(lines).strip()
    word_count = len(cleaned.split())
    return {
        "raw_text": raw_text, "cleaned_text": cleaned, "page_count": 1,
        "word_count": word_count, "extraction_method": "beautifulsoup",
        "quality_score": min(100, int(word_count / 3)),
        "language_detected": _detect_language(cleaned),
    }


async def extract_text_from_txt(txt_path: str) -> dict:
    """Reads a plain text file directly."""
    import ftfy
    raw_text = Path(txt_path).read_text(encoding="utf-8")
    cleaned = ftfy.fix_text(raw_text).strip()
    word_count = len(cleaned.split())
    return {
        "raw_text": raw_text, "cleaned_text": cleaned, "page_count": 1,
        "word_count": word_count, "extraction_method": "plaintext",
        "quality_score": min(100, int(word_count / 3)),
        "language_detected": _detect_language(cleaned),
    }


# ═══════════════════════════════════════════════════════════════════════════
# DOCUMENT TYPE DETECTION
# ═══════════════════════════════════════════════════════════════════════════

def detect_document_type(text: str) -> str:
    """
    Detects if a document is regulatory/standard or prose.
    Conservative: defaults to 'prose' unless clear structural markers are found.
    """
    sample = text[:1000]
    
    # Structural markers (Articles, Sections, Official codes)
    markers = [
        r"(?m)^Article\s+\d+",
        r"(?m)^Section\s+\d+",
        r"(?m)^Annex\s+[A-Z\d]",
        r"REGULATION\s+\(EU\)",
        r"DIRECTIVE\s+\d+",
        r"CODEX\s+STAN",
        r"ISO\s+\d+",
        r"Standard\s+\d+",
    ]
    
    found_count = 0
    for pattern in markers:
        found_count += len(re.findall(pattern, sample, re.I))
    
    if found_count >= 3:
        return "regulatory"
    return "prose"


# ═══════════════════════════════════════════════════════════════════════════
# TEXT CHUNKING
# ═══════════════════════════════════════════════════════════════════════════

def chunk_text_by_section(
    text: str,
    max_chunk_words: int = 400,
    overlap_words: int = 50,
) -> list[str]:
    """
    Standard chunking for prose/guides.
    """
    if len(text.split()) <= max_chunk_words:
        return [text.strip()]

    # Split on paragraph boundaries
    paragraphs = re.split(r"\n\s*\n", text)
    chunks = []
    current_chunk = ""

    for para in paragraphs:
        para_words = len(para.split())
        if para_words > max_chunk_words:
            if current_chunk.strip():
                chunks.append(current_chunk.strip())
                current_chunk = ""
            
            # Sentence-level split with overlap
            sentences = re.split(r"(?<=[.!?])\s+", para)
            sent_chunk = ""
            for sent in sentences:
                if len((sent_chunk + " " + sent).split()) > max_chunk_words:
                    if sent_chunk: chunks.append(sent_chunk.strip())
                    overlap_text = " ".join(sent_chunk.split()[-overlap_words:]) if sent_chunk else ""
                    sent_chunk = (overlap_text + " " + sent).strip()
                else:
                    sent_chunk = (sent_chunk + " " + sent).strip()
            if sent_chunk: current_chunk = sent_chunk
        elif len((current_chunk + "\n\n" + para).split()) > max_chunk_words:
            if current_chunk: chunks.append(current_chunk.strip())
            current_chunk = para
        else:
            current_chunk = (current_chunk + "\n\n" + para).strip()

    if current_chunk:
        chunks.append(current_chunk.strip())

    return chunks


def chunk_regulatory_text(
    text: str,
    title: str,
    authority: str,
    max_words: int = 400
) -> list[str]:
    """
    Specialized chunking for regulatory documents.
    Respects Article/Section/Numbered boundaries. 
    Inherits headers in every chunk.
    """
    # Pattern to identify Article, Section, Annex, or Numbered Section headers (e.g. 1. SCOPE)
    boundary_pattern = re.compile(
        r"(?m)^(Article|Section|Annex|Part|Appendix|\d+)\.?\s+([A-Z\s]{3,}.*)$",
        re.I
    )

    splits = list(boundary_pattern.finditer(text))
    if not splits:
        # Fallback to prose if no clear structural markers found
        return chunk_text_by_section(text, max_words)

    chunks = []
    
    # Handle intro text before first Section
    intro_end = splits[0].start()
    if intro_end > 50:
        intro_text = text[:intro_end].strip()
        if intro_text:
            header = f"[{title} - PREAMBLE]"
            chunks.append(f"{header}\n{intro_text}")

    for i, match in enumerate(splits):
        start = match.start()
        end = splits[i+1].start() if i+1 < len(splits) else len(text)
        
        article_header_raw = match.group(0).strip()
        article_content = text[start:end].strip()
        
        # Header Inheritance
        header = f"[{title} ({authority}) - {article_header_raw}]"
        
        word_count = len(article_content.split())
        
        # Article Integrity Logic
        # Preserve Article structure up to 1000 words. 
        # Only split if truly oversized.
        if word_count <= 1000:
            chunks.append(f"{header}\n{article_content}")
        else:
            # Oversized Article: Split strictly at paragraph boundaries
            paragraphs = re.split(r"\n\s*\n", article_content)
            current_sub_chunk = ""
            sub_id = 1
            
            for para in paragraphs:
                # Target splitting at the paragraph boundary closest to 500-600 words
                if len((current_sub_chunk + "\n\n" + para).split()) > 700: 
                    if current_sub_chunk:
                        chunks.append(f"{header} (Part {sub_id})\n{current_sub_chunk.strip()}")
                        sub_id += 1
                    current_sub_chunk = para
                else:
                    current_sub_chunk = (current_sub_chunk + "\n\n" + para).strip()
            
            if current_sub_chunk:
                chunks.append(f"{header} (Part {sub_id})\n{current_sub_chunk.strip()}")

    return chunks


# ═══════════════════════════════════════════════════════════════════════════
# DOCUMENT BUILDING
# ═══════════════════════════════════════════════════════════════════════════

def build_txt_document(content: str, metadata: dict) -> str:
    """Combines YAML frontmatter + content into final .txt format."""
    if "effective_date" not in metadata or not metadata["effective_date"]:
        metadata["effective_date"] = "unknown"
    metadata.setdefault("expiry_date", "none")
    metadata.setdefault("superseded_by", "none")
    metadata.setdefault("status", "active")

    missing = [f for f in REQUIRED_METADATA_FIELDS if f not in metadata]
    if missing: raise ValueError(f"Missing fields: {', '.join(missing)}")

    # Enum Validation
    if metadata.get("category") not in VALID_CATEGORIES: raise ValueError(f"Invalid category: {metadata.get('category')}")
    if metadata.get("status") not in VALID_STATUS: raise ValueError(f"Invalid status: {metadata.get('status')}")
    if metadata.get("confidence") not in VALID_CONFIDENCE: raise ValueError(f"Invalid confidence: {metadata.get('confidence')}")

    import yaml
    class IndentDumper(yaml.SafeDumper):
        def increase_indent(self, flow=False, indentless=False): return super(IndentDumper, self).increase_indent(flow, False)
    
    yaml_str = yaml.dump(metadata, Dumper=IndentDumper, sort_keys=False, default_flow_style=False, allow_unicode=True, indent=4)
    return f"---\n{yaml_str.strip()}\n---\n\n{content.strip()}\n"


# ═══════════════════════════════════════════════════════════════════════════
# MAIN PIPELINE
# ═══════════════════════════════════════════════════════════════════════════

async def process_document(
    source_path_or_url: str,
    metadata: dict,
    output_dir: str,
    chunk_if_long: bool = True,
    max_chunk_words: int = 400,
) -> list[str]:
    """Main pipeline function."""
    source = source_path_or_url.strip()

    if source.startswith("http://") or source.startswith("https://"):
        if source.lower().endswith(".pdf"):
            import httpx
            async with httpx.AsyncClient(timeout=60.0, follow_redirects=True) as client:
                resp = await client.get(source)
                resp.raise_for_status()
                tmp = Path(output_dir) / "_temp_download.pdf"
                Path(output_dir).mkdir(parents=True, exist_ok=True)
                tmp.write_bytes(resp.content)
                extraction = await extract_text_from_pdf(str(tmp))
                tmp.unlink(missing_ok=True)
        else:
            extraction = await extract_text_from_html(source)
    else:
        path = Path(source)
        ext = path.suffix.lower()
        if ext == ".pdf": extraction = await extract_text_from_pdf(source)
        elif ext in (".docx", ".doc"): extraction = await extract_text_from_docx(source)
        elif ext == ".txt": extraction = await extract_text_from_txt(source)
        else: raise ValueError(f"Unsupported file type: {ext}")

    cleaned_text = extraction["cleaned_text"]
    doc_type = detect_document_type(cleaned_text)
    logger.info("document_type_detected", type=doc_type, title=metadata.get("title"))

    # ── Chunking Selection ─────────────────────────────────────────────
    if not chunk_if_long:
        chunks = [cleaned_text]
    elif doc_type == "regulatory":
        chunks = chunk_regulatory_text(
            cleaned_text, 
            metadata.get("title", "Document"), 
            metadata.get("authority", "Internal"),
            max_chunk_words
        )
    else:
        chunks = chunk_text_by_section(cleaned_text, max_chunk_words)

    # ── Save files ─────────────────────────────────────────────────────
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    base_chunk_id = metadata.get("chunk_id", "doc")
    output_files = []

    for i, chunk_text in enumerate(chunks):
        chunk_meta = dict(metadata)
        chunk_meta["chunk_id"] = f"{base_chunk_id}_{i + 1:02d}"
        file_content = build_txt_document(chunk_text, chunk_meta)
        file_path = out_dir / f"{chunk_meta['chunk_id']}.txt"
        file_path.write_text(file_content, encoding="utf-8")
        output_files.append(str(file_path))

    return output_files


def _detect_language(text: str) -> str:
    """Detect document language."""
    try:
        from langdetect import detect
        return detect(text[:3000])
    except Exception: return "unknown"
