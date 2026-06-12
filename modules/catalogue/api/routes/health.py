"""
ExportConnect — Health check endpoint.
"""

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from modules.catalogue.api.dependencies import get_db_session, get_app_settings
from config import Settings
from modules.catalogue.schemas.generation import HealthResponse

router = APIRouter(tags=["Health"])


@router.get("/health", response_model=HealthResponse)
async def health_check(
    db: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_app_settings),
):
    """
    Health check endpoint.
    Returns: status, version, redis_connected, db_connected.
    """
    # Check database connection
    db_connected = False
    try:
        await db.execute(text("SELECT 1"))
        db_connected = True
    except Exception:
        pass

    # Check Redis connection
    redis_connected = False
    try:
        import redis as redis_lib
        r = redis_lib.from_url(settings.REDIS_URL, socket_timeout=2)
        r.ping()
        redis_connected = True
    except Exception:
        pass

    return HealthResponse(
        status="ok" if db_connected else "degraded",
        version=settings.APP_VERSION,
        redis_connected=redis_connected,
        db_connected=db_connected,
    )
