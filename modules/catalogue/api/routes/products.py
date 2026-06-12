"""
ExportConnect — Product CRUD endpoints.
"""

import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Header, File, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from modules.catalogue.api.dependencies import get_db_session, get_app_settings
from config import Settings
from modules.catalogue.models.product import Product
from modules.catalogue.schemas.product import (
    ProductPublicRead,
    ProductPrivateRead,
    ProductRead,
    ProductUpdate,
)
from modules.catalogue.schemas.generation import ValidateRequest

router = APIRouter(prefix="/products", tags=["Products"])


def _check_internal_access(
    x_internal_access: Optional[str],
    settings: Settings,
) -> bool:
    """Verify X-Internal-Access header matches configured key."""
    if not settings.INTERNAL_ACCESS_KEY:
        return True  # No key configured = dev mode, allow all
    return x_internal_access == settings.INTERNAL_ACCESS_KEY


@router.get("/{product_id}", response_model=ProductPublicRead)
async def get_product(
    product_id: str,
    db: AsyncSession = Depends(get_db_session),
):
    """Return public-safe product data (excludes sensitive fields)."""
    result = await db.execute(select(Product).where(Product.id == product_id))
    product = result.scalar_one_or_none()

    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    return product


@router.get("/{product_id}/full", response_model=ProductPrivateRead)
async def get_product_full(
    product_id: str,
    db: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_app_settings),
    x_internal_access: Optional[str] = Header(default=None),
):
    """Return full product data including sensitive fields. Requires X-Internal-Access header."""
    if not _check_internal_access(x_internal_access, settings):
        raise HTTPException(
            status_code=403,
            detail="Internal access required. Provide X-Internal-Access header.",
        )

    result = await db.execute(select(Product).where(Product.id == product_id))
    product = result.scalar_one_or_none()

    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    return product


@router.patch("/{product_id}", response_model=ProductPublicRead)
async def update_product(
    product_id: str,
    update_data: ProductUpdate,
    db: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_app_settings),
):
    """
    Update product fields.
    If any content field changed: set generation_status = "draft"
    and dispatch a new generation task.
    """
    result = await db.execute(select(Product).where(Product.id == product_id))
    product = result.scalar_one_or_none()

    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    if settings.STRICT_VALIDATION_MODE and product.generation_status in ("validated", "published"):
        if not getattr(update_data, "force", False):
            raise HTTPException(
                status_code=403,
                detail=f"Cannot edit product in '{product.generation_status}' state in strict mode. Use --force to override."
            )

    update_dict = update_data.model_dump(exclude_unset=True, exclude={"force"})
    content_changed = False

    # Check if we are actually changing anything
    for field, value in update_dict.items():
        if hasattr(product, field):
            old_value = getattr(product, field)
            if old_value != value:
                content_changed = True
                break

    if content_changed:
        import hashlib
        import json
        from modules.catalogue.models.product_version import ProductVersion
        
        # Serialize old state
        # Create a dict of the current state, handling bytes/properties
        old_state = {}
        for column in product.__table__.columns:
            val = getattr(product, column.name)
            if isinstance(val, bytes):
                # We do not serialize raw encrypted bytes to JSON directly, 
                # instead get the decrypted property or base64. 
                # Since we use properties for MOQ, price, etc., we can access them directly.
                pass
            else:
                old_state[column.name] = val
        
        # Also grab the decrypted properties
        for prop in ("moq", "price_indicative", "payment_conditions", "commercial_contact_name", "commercial_contact_email", "commercial_contact_phone"):
            old_state[prop] = getattr(product, prop)
            
        old_json = json.dumps(old_state, default=str)
        v_hash = hashlib.sha256(old_json.encode('utf-8')).hexdigest()
        
        old_version = ProductVersion(
            product_id=product_id,
            version_hash=v_hash,
            content_json=old_state,
        )
        db.add(old_version)
        
        for field, value in update_dict.items():
            if hasattr(product, field):
                old_value = getattr(product, field)
                if old_value != value:
                    setattr(product, field, value)

        product.generation_status = "draft"

        # Dispatch re-generation task
        try:
            import uuid
            from modules.catalogue.models.generation_job import GenerationJob
            from modules.catalogue.tasks.generation_task import generate_catalogue_task

            job = GenerationJob(
                id=str(uuid.uuid4()),
                product_id=product_id,
                status="queued",
                progress=0,
                current_step="Queued for re-generation",
            )
            db.add(job)
            await db.flush()

            generate_catalogue_task.delay(job.id, product_id)
        except Exception as e:
            # If Celery dispatch fails, product is still saved as draft
            pass

    await db.flush()
    return product


@router.post("/{product_id}/validate", response_model=ProductPublicRead)
async def validate_product(
    product_id: str,
    body: ValidateRequest,
    db: AsyncSession = Depends(get_db_session),
):
    """
    Human validation gate — sets product.generation_status = "validated".
    Required before publishing in strict mode.
    """
    result = await db.execute(select(Product).where(Product.id == product_id))
    product = result.scalar_one_or_none()

    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    if product.generation_status not in ("ready_for_review", "validated"):
        raise HTTPException(
            status_code=400,
            detail=f"Product cannot be validated in '{product.generation_status}' state. "
                   f"Must be 'ready_for_review'.",
        )

    product.generation_status = "validated"
    await db.flush()

    return product


@router.get("/{product_id}/generation-log")
async def get_generation_log(
    product_id: str,
    db: AsyncSession = Depends(get_db_session),
):
    """Return the AI action log for this product."""
    result = await db.execute(select(Product).where(Product.id == product_id))
    product = result.scalar_one_or_none()

    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    ai_log = getattr(product, "ai_action_log", None)
    return {
        "product_id": product_id,
        "generation_log": ai_log if ai_log else {},
        "generation_status": product.generation_status,
    }


@router.post("/bulk-import")
async def bulk_import_products(
    company_id: str,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_app_settings),
    x_internal_access: Optional[str] = Header(default=None),
):
    """
    Import products from an Excel file.
    Maps columns, normalizes data, and saves as draft.
    Requires internal access key.
    """
    if not _check_internal_access(x_internal_access, settings):
        raise HTTPException(
            status_code=403,
            detail="Internal access required for bulk import.",
        )

    if not file.filename.endswith(('.xlsx', '.xls')):
        raise HTTPException(status_code=400, detail="Only Excel files (.xlsx, .xls) are supported.")

    from modules.catalogue.services.import_engine import process_excel_import
    try:
        import_result = await process_excel_import(file, company_id)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

    valid_rows = import_result["valid_rows"]
    inserted_count = 0

    if valid_rows:
        for row_data in valid_rows:
            # Set all new imports to draft status
            row_data["generation_status"] = "draft"
            
            # Check if product with this SKU already exists for this company
            sku = row_data["product_sku"]
            stmt = select(Product).where(Product.company_id == company_id, Product.product_sku == sku)
            result = await db.execute(stmt)
            existing = result.scalar_one_or_none()

            if existing:
                # Update
                for k, v in row_data.items():
                    if hasattr(existing, k) and v is not None:
                        setattr(existing, k, v)
            else:
                # Create
                new_product = Product(**row_data)
                db.add(new_product)
            
            inserted_count += 1
            
        await db.commit()

    return {
        "message": "Import completed",
        "total_processed": import_result["total_processed"],
        "total_imported": inserted_count,
        "total_failed": import_result["total_failed"],
        "errors": import_result["errors"]
    }

