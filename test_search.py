import chromadb
import json

client = chromadb.PersistentClient(path="./chroma_db")
collection = client.get_collection("export_knowledge")

results = collection.get()
print(f"Total count in DB: {len(results['ids'])}")
print("IDs in DB:", results['ids'])
if results['metadatas']:
    print("Metadata for first item:")
    print(json.dumps(results['metadatas'][0], indent=2))
