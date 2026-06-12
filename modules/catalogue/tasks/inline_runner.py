"""
ExportConnect — Inline generation runner.
Uses the shared pipeline logic with async DB operations.
"""

import traceback
from datetime import datetime, timezone
import structlog

from database import async_session_factory
from modules.catalogue.tasks.pipeline import run_core_pipeline

logger = structlog.get_logger(__name__)

async def _update_job_async(job_id: str, **kwargs):
    from sqlalchemy import text
    async with async_session_factory() as session:
        set_clause = ", ".join([f"{k} = :{k}" for k in kwargs.keys()])
        stmt = text(f"UPDATE generation_jobs SET {set_clause} WHERE id = :job_id")
        await session.execute(stmt, {"job_id": job_id, **kwargs})
        await session.commit()

async def _update_product_async(product_id: str, **kwargs):
    from sqlalchemy import text
    import json
    async with async_session_factory() as session:
        params = {"product_id": product_id}
        set_clause_parts = []
        for k, v in kwargs.items():
            if isinstance(v, (list, dict)):
                v = json.dumps(v)
            set_clause_parts.append(f"{k} = :{k}")
            params[k] = v
        stmt = text(f"UPDATE products SET {', '.join(set_clause_parts)} WHERE id = :product_id")
        await session.execute(stmt, params)
        await session.commit()

async def _load_data_async(product_id: str):
    from sqlalchemy import select
    from modules.catalogue.models.product import Product
    from modules.catalogue.models.company import Company
    async with async_session_factory() as session:
        p_res = await session.execute(select(Product).where(Product.id == product_id))
        product = p_res.scalar_one_or_none()
        if not product: raise ValueError(f"Product {product_id} not found")
        
        c_res = await session.execute(select(Company).where(Company.id == product.company_id))
        company = c_res.scalar_one_or_none()
        if not company: raise ValueError(f"Company for product {product_id} not found")
        
        p_dict = {c.name: getattr(product, c.name) for c in product.__table__.columns}
        c_dict = {c.name: getattr(company, c.name) for c in company.__table__.columns}
    return p_dict, c_dict

async def _load_job_async(job_id: str):
    from sqlalchemy import select
    from modules.catalogue.models.generation_job import GenerationJob
    async with async_session_factory() as session:
        j_res = await session.execute(select(GenerationJob).where(GenerationJob.id == job_id))
        job = j_res.scalar_one_or_none()
        if not job: return {}
        return {c.name: getattr(job, c.name) for c in job.__table__.columns}

async def run_generation_inline(job_id: str, product_id: str):
    try:
        await run_core_pipeline(
            job_id=job_id,
            product_id=product_id,
            update_job_fn=_update_job_async,
            update_product_fn=_update_product_async,
            load_data_fn=_load_data_async,
            load_job_fn=_load_job_async
        )
    except Exception as exc:
        logger.error("inline_task_failed", job_id=job_id, error=str(exc))
        await _update_job_async(job_id, status="failed", error_message=str(exc))
        await _update_product_async(product_id, generation_status="failed")
