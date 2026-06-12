"""
Selective Analysis of EU Regulation 1169/2011.
Identifies high-value sections (Articles/Annexes) for export compliance.
"""

import asyncio
import sys
import re
from pathlib import Path

# Force UTF-8
import io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

MODULE_ROOT = Path(__file__).parent.parent.resolve()
ENGINE_ROOT = MODULE_ROOT.parent.parent.resolve()
sys.path.insert(0, str(ENGINE_ROOT))
sys.path.insert(0, str(MODULE_ROOT))

from modules.catalogue.services.rag.document_processor import extract_text_from_pdf

TEMP_PDF = MODULE_ROOT / "scratch" / "eu_1169_temp.pdf"

HIGH_VALUE_TOPICS = [
    "mandatory", "allergen", "nutrition", "ingredient", "origin", 
    "language", "date", "particulars", "font", "selling", "operator", "misleading"
]

async def analyze():
    if not TEMP_PDF.exists() or TEMP_PDF.stat().st_size == 0:
        print(f"Error: {TEMP_PDF} is missing or empty.")
        return

    print(f"Extracting text from {TEMP_PDF.name} ({TEMP_PDF.stat().st_size} bytes)...")
    extraction = await extract_text_from_pdf(str(TEMP_PDF))
    text = extraction["cleaned_text"]
    
    # Identify Articles and Annexes
    article_pattern = re.compile(r"(?m)^Article\s+(\d+)\s+(.*?)$")
    annex_pattern = re.compile(r"(?m)^ANNEX\s+([IVXLCDM]+)\s+(.*?)$")
    
    all_sections = []
    
    # Split text by Article headers to identify content per article
    splits = re.split(r"(?m)^Article\s+(\d+)", text)
    if len(splits) > 1:
        for i in range(1, len(splits), 2):
            num = splits[i]
            content = splits[i+1][:500] # Check first 500 chars for topic relevance
            all_sections.append({"type": "Article", "id": num, "preview": content})
            
    # Split text by Annex headers
    annex_splits = re.split(r"(?m)^ANNEX\s+([IVXLCDM]+)", text)
    if len(annex_splits) > 1:
        for i in range(1, len(annex_splits), 2):
            num = annex_splits[i]
            content = annex_splits[i+1][:500]
            all_sections.append({"type": "Annex", "id": num, "preview": content})

    print("\n" + "="*60)
    print("PROPOSED SELECTIVE INGESTION LIST - EU 1169/2011")
    print("="*60)
    
    high_value = []
    low_value = []
    
    for sec in all_sections:
        is_high = any(topic in sec["preview"].lower() for topic in HIGH_VALUE_TOPICS)
        # Specific known high-value articles in 1169/2011:
        # Art 9 (Mandatory particulars), Art 12 (Availability), Art 15 (Language), Art 21 (Allergenic), etc.
        if sec["type"] == "Article" and sec["id"] in ["7", "9", "12", "13", "15", "18", "21", "24", "26", "30"]:
            is_high = True
            
        if is_high:
            high_value.append(sec)
        else:
            low_value.append(sec)
            
    print(f"\nHIGH-VALUE SECTIONS PROPOSED FOR INGESTION ({len(high_value)}):")
    for sec in high_value:
        print(f"  [KEEP] {sec['type']} {sec['id']}: {sec['preview'][:80].strip()}...")
        
    print(f"\nLOW-VALUE SECTIONS PROPOSED FOR EXCLUSION ({len(low_value)}):")
    for sec in low_value[:15]: # Show sample
        print(f"  [SKIP] {sec['type']} {sec['id']}: {sec['preview'][:80].strip()}...")
    if len(low_value) > 15:
        print(f"  ... and {len(low_value)-15} more administrative sections.")

    print("\nESTIMATED CHUNKS: ~" + str(len(high_value) * 2))
    print("="*60)
    print("Wait for user approval before proceeding to chunk generation.")
    print("="*60 + "\n")

    # Save the text for the next step
    (MODULE_ROOT / "scratch" / "eu_1169_full_text.txt").write_text(text, encoding="utf-8")

if __name__ == "__main__":
    asyncio.run(analyze())
