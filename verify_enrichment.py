import sqlite3
import json
import sys

# Force UTF-8 output on Windows
import io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

db_path = 'catalogue.db'

conn = sqlite3.connect(db_path)
conn.row_factory = sqlite3.Row
cursor = conn.cursor()

# Get the latest generated product
cursor.execute("SELECT * FROM products WHERE id='demo-product-oil-1'")
row = cursor.fetchone()

if row:
    print("=== RAW INPUT DATA (Short/Basic) ===")
    print(f"Product Name: {row['product_name_en']}")
    print(f"Composition: {row['composition']}")
    print(f"Packaging: {row['packaging_type']} - {row['packaging_description']}")
    print(f"Storage: {row['storage_conditions']}")
    
    print("\n=== AI ENRICHED GENERATED TEXT (Marketing & Sales) ===")
    print(f"Description (EN):\n{row['description_en']}\n")
    print(f"Buyer Benefits (EN):\n{row['buyer_benefits_en']}\n")
    print(f"Export Arguments (EN):\n{row['export_arguments_en']}\n")
    print(f"ESG Statement (EN):\n{row['esg_statement_en']}\n")
    
    print("=== RAG COMPLIANCE ALERTS ===")
    print(f"Compliance Score: {row['compliance_score']}")
    print(f"Compliance Flags: {row['compliance_flags']}")
    print(f"Blocking Issues: {row['compliance_blocking_issues']}")
else:
    print("Product not found.")

conn.close()
