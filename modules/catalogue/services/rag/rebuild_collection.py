"""
ExportConnect — RAG Collection Rebuild Script.
Used to migrate the vector database to a new embedding model.

Usage:
python -m modules.catalogue.services.rag.rebuild_collection --confirm --new-model "BAAI/bge-m3"
"""

import argparse
import sys
import time
import structlog

from modules.catalogue.services.rag.vector_client import (
    get_chroma_client,
    get_embedding_function,
    COLLECTION_NAME
)

logger = structlog.get_logger(__name__)

def rebuild_collection(new_model: str, confirm: bool):
    if not confirm:
        print("ERROR: You must use --confirm to run this script. This operation is DESTRUCTIVE.")
        sys.exit(1)

    client = get_chroma_client()
    
    # ── Phase 1: Export Data ──────────────────────────────────────────
    print(f"[*] Exporting existing data from collection '{COLLECTION_NAME}'...")
    try:
        # We need the old collection to export. 
        # Since we might have a model mismatch in config, we don't use get_guarded_collection here.
        # We just get the raw collection.
        old_collection = client.get_collection(name=COLLECTION_NAME)
        count = old_collection.count()
        if count == 0:
            print("[!] Collection is empty. Nothing to rebuild.")
            sys.exit(0)
            
        data = old_collection.get(include=["documents", "metadatas"])
        print(f"[+] Successfully exported {count} chunks.")
    except ValueError:
        print(f"[!] Collection '{COLLECTION_NAME}' does not exist. Nothing to rebuild.")
        sys.exit(0)
    except Exception as e:
        print(f"[X] Failed to export data: {e}")
        sys.exit(1)

    # ── Phase 2: Wipe Collection ──────────────────────────────────────
    print(f"[*] Deleting collection '{COLLECTION_NAME}'...")
    client.delete_collection(name=COLLECTION_NAME)
    print("[+] Collection deleted.")

    # ── Phase 3: Re-create and Re-index ──────────────────────────────
    print(f"[*] Re-creating collection with model: {new_model}...")
    t0 = time.time()
    
    # Use the new embedding function
    new_emb_fn = get_embedding_function(model_name=new_model)
    
    # Create with new metadata
    new_collection = client.create_collection(
        name=COLLECTION_NAME,
        embedding_function=new_emb_fn,
        metadata={"embedding_model": new_model}
    )
    
    print(f"[*] Re-embedding and indexing {count} chunks. This may take a while...")
    
    # Process in batches of 100
    batch_size = 100
    for i in range(0, count, batch_size):
        end = min(i + batch_size, count)
        new_collection.add(
            ids=data["ids"][i:end],
            documents=data["documents"][i:end],
            metadatas=data["metadatas"][i:end]
        )
        print(f"    Progress: {end}/{count} chunks indexed...")

    duration = time.time() - t0
    print(f"\n[SUCCESS] Rebuild complete!")
    print(f"---------------------------------------------")
    print(f"Total chunks rebuilt: {count}")
    print(f"New model:           {new_model}")
    print(f"Duration:            {round(duration, 2)}s")
    print(f"---------------------------------------------")
    print("[!] IMPORTANT: Ensure you update config.py EMBEDDING_MODEL to match the new model.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Rebuild ExportConnect RAG collection with a new embedding model.")
    parser.add_argument("--confirm", action="store_true", help="Confirm destructive operation")
    parser.add_argument("--new-model", type=str, required=True, help="Exact name of the new embedding model")
    
    args = parser.parse_args()
    rebuild_collection(args.new_model, args.confirm)
