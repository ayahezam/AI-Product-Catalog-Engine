import asyncio
from modules.catalogue.tasks.pipeline import run_generation_pipeline
from modules.catalogue.models.product import Product
from database import SessionLocal
import os

async def main():
    job_id = "test-job-123"
    db = SessionLocal()
    # Get the latest product
    product = db.query(Product).order_by(Product.created_at.desc()).first()
    if product:
        print(f"Running pipeline for product {product.id}...")
        try:
            await run_generation_pipeline(job_id, product.id)
            print("Pipeline finished successfully.")
        except Exception as e:
            import traceback
            traceback.print_exc()
    else:
        print("No product found.")

if __name__ == "__main__":
    asyncio.run(main())
