"""
ExportConnect — Catalogue generation Celery task.
Uses the shared pipeline logic.
"""

import asyncio
import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import traceback
from datetime import datetime, timezone
from pathlib import Path

import structlog

from modules.catalogue.tasks.celery_app import celery_app
from config import get_settings
from modules.catalogue.tasks.pipeline import run_core_pipeline

logger = structlog.get_logger(__name__)
settings = get_settings()

def _update_job(job_id: str, **kwargs):
    from sqlalchemy import text, create_engine as _ce
    db_url = settings.DATABASE_URL
    sync_url = db_url.replace("sqlite+aiosqlite", "sqlite").replace("postgresql+asyncpg", "postgresql+psycopg2")
    sync_engine = _ce(sync_url)
    with sync_engine.connect() as conn:
        set_clause = ", ".join([f"{k} = :{k}" for k in kwargs.keys()])
        stmt = text(f"UPDATE generation_jobs SET {set_clause} WHERE id = :job_id")
        conn.execute(stmt, {"job_id": job_id, **kwargs})
        conn.commit()
    sync_engine.dispose()

def _update_product(product_id: str, **kwargs):
    from sqlalchemy import text, create_engine as _ce
    db_url = settings.DATABASE_URL
    sync_url = db_url.replace("sqlite+aiosqlite", "sqlite").replace("postgresql+asyncpg", "postgresql+psycopg2")
    sync_engine = _ce(sync_url)
    with sync_engine.connect() as conn:
        params = {"product_id": product_id}
        set_clause_parts = []
        for k, v in kwargs.items():
            if isinstance(v, (list, dict)):
                import json
                v = json.dumps(v)
            set_clause_parts.append(f"{k} = :{k}")
            params[k] = v
        stmt = text(f"UPDATE products SET {', '.join(set_clause_parts)} WHERE id = :product_id")
        conn.execute(stmt, params)
        conn.commit()
    sync_engine.dispose()

def _load_data(product_id: str):
    from sqlalchemy import create_engine as _ce
    from sqlalchemy.orm import Session
    from modules.catalogue.models.product import Product
    from modules.catalogue.models.company import Company
    db_url = settings.DATABASE_URL
    sync_url = db_url.replace("sqlite+aiosqlite", "sqlite").replace("postgresql+asyncpg", "postgresql+psycopg2")
    sync_engine = _ce(sync_url)
    with Session(sync_engine) as session:
        product = session.query(Product).filter(Product.id == product_id).first()
        if not product: raise ValueError(f"Product {product_id} not found")
        company = session.query(Company).filter(Company.id == product.company_id).first()
        if not company: raise ValueError(f"Company for product {product_id} not found")
        p_dict = {c.name: getattr(product, c.name) for c in product.__table__.columns}
        c_dict = {c.name: getattr(company, c.name) for c in company.__table__.columns}
    sync_engine.dispose()
    return p_dict, c_dict

def _load_job(job_id: str):
    from sqlalchemy import create_engine as _ce
    from sqlalchemy.orm import Session
    from modules.catalogue.models.generation_job import GenerationJob
    db_url = settings.DATABASE_URL
    sync_url = db_url.replace("sqlite+aiosqlite", "sqlite").replace("postgresql+asyncpg", "postgresql+psycopg2")
    sync_engine = _ce(sync_url)
    with Session(sync_engine) as session:
        job = session.query(GenerationJob).filter(GenerationJob.id == job_id).first()
        if not job: return {}
        j_dict = {c.name: getattr(job, c.name) for c in job.__table__.columns}
    sync_engine.dispose()
    return j_dict

@celery_app.task(bind=True, max_retries=3)
def generate_catalogue_task(self, job_id: str, product_id: str):
    try:
        asyncio.run(run_core_pipeline(
            job_id=job_id,
            product_id=product_id,
            update_job_fn=_update_job,
            update_product_fn=_update_product,
            load_data_fn=_load_data,
            load_job_fn=_load_job
        ))
    except Exception as exc:
        tb = traceback.format_exc()
        logger.error("celery_task_failed", job_id=job_id, error=str(exc))
        _update_job(job_id, status="failed", error_message=str(exc))
        _update_product(product_id, generation_status="failed")
        
        if isinstance(exc, (IOError, OSError, ConnectionError, TimeoutError)) and self.request.retries < self.max_retries:
            raise self.retry(exc=exc, countdown=10)
