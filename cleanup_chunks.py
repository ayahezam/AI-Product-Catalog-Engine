import yaml
import os
from pathlib import Path
from modules.catalogue.services.rag.vector_client import ingest_documents, retrieve_context
import chromadb

def cleanup_and_fix():
    # Root documents directory
    base_path = Path("modules/catalogue/knowledge_base/documents")
    
    # Audit and fix all chunks in documents (excluding drafts)
    all_files = list(base_path.glob("**/*.txt"))
    corrected_chunks = []

    print(f"Auditing {len(all_files)} chunks...")

    for f in all_files:
        content = f.read_text(encoding="utf-8")
        parts = content.split("---")
        if len(parts) < 3:
            continue
            
        # Parse metadata
        meta = yaml.safe_load(parts[1])
        body = parts[2]
        
        modified = False
        
        # Issue 1: market casing
        if "market" in meta:
            new_markets = [m.lower() for m in meta["market"]]
            if new_markets != meta["market"]:
                meta["market"] = new_markets
                modified = True
                
        # Issue 3: confidence level audit
        if meta.get("confidence") == "high":
            # All current chunks are summaries or structured interpretations
            meta["confidence"] = "medium"
            modified = True
            corrected_chunks.append(f.name)
            
        if modified:
            # Rebuild file with proper YAML indentation (Issue 2)
            # yaml.dump with default_flow_style=False ensures list items are indented
            new_meta_yaml = yaml.dump(meta, sort_keys=False, default_flow_style=False)
            new_content = f"---\n{new_meta_yaml}---\n{body}"
            f.write_text(new_content, encoding="utf-8")
            # print(f"Fixed {f.name}")

    print(f"Corrected confidence for: {corrected_chunks}")
    
    # Re-ingest
    # First, let's clear the collection to ensure no 'Global' contamination remains
    client = chromadb.PersistentClient(path="./chroma_db")
    try:
        client.delete_collection("knowledge_base")
        print("Cleared old collection.")
    except:
        pass
        
    print("Re-ingesting documents...")
    report = ingest_documents(str(base_path))
    print(f"Ingestion Report: {report}")

    # Verify Issue 1 with the requested test
    print("\n=== VERIFICATION TEST (ISSUE 1) ===")
    collection = client.get_or_create_collection("knowledge_base")
    results = collection.query(
        query_texts=["export customs classification"],
        where={"market": "global"},
        n_results=3
    )
    print(results)

if __name__ == "__main__":
    cleanup_and_fix()
