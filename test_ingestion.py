import json
from pathlib import Path
from modules.catalogue.services.rag.vector_client import ingest_documents, retrieve_context

def main():
    docs_dir = Path("modules/catalogue/knowledge_base/documents/incoterms")
    
    # print("=== STARTING INGESTION ===")
    # report = ingest_documents(str(docs_dir))
    # print(json.dumps(report, indent=2))
    
    print("\n=== RUNNING SAMPLE RETRIEVAL TEST ===")
    query = "What are the seller's obligations under EXW and is it safe for SMEs?"
    print(f"Query: {query}")
    
    results = retrieve_context(
        query=query,
        n_results=1,
        filter_market="Global",
        filter_category="incoterms"
    )
    
    for i, res in enumerate(results.get("chunks", [])):
        print(f"\nResult {i+1}:")
        print(f"Chunk ID: {res['metadata'].get('chunk_id')}")
        print(f"Content snippet: {res['content'][:250]}...")

if __name__ == "__main__":
    main()
