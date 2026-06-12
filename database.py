"""
ExportConnect Catalogue Module — Async SQLAlchemy engine & session factory.
Supports PostgreSQL (asyncpg) and SQLite (aiosqlite) toggled via DATABASE_URL.
"""

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from config import get_settings

settings = get_settings()

# ── Engine ─────────────────────────────────────────────────────────────────
engine = create_async_engine(
    settings.DATABASE_URL,
    echo=settings.DEBUG,
    future=True,
)

# ── Session factory ────────────────────────────────────────────────────────
async_session_factory = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


# ── Declarative base (single source of truth for all ORM models) ───────────
# core/models/* import Base from here directly.
# modules/catalogue/models/base_model.py re-exports this Base.
class Base(DeclarativeBase):
    """Base class for all ORM models in the application."""
    pass


async def get_db() -> AsyncSession:  # type: ignore[misc]
    """FastAPI dependency — yields an async session and ensures cleanup."""
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def init_db() -> None:
    """Create all tables (dev convenience — use Alembic in production)."""
    # Import all models from the unified catalogue module
    # These are the current canonical models for the pipeline.
    # Note: main.py adds modules/catalogue to sys.path before calling this.
    try:
        # Use short-path imports as established in the catalogue module's own routing.
        # This prevents SQLAlchemy from seeing duplicate model definitions.
        from models.company import Company          # noqa: F401
        from models.product import Product          # noqa: F401
        from models.generation_job import GenerationJob  # noqa: F401
        from models.product_version import ProductVersion # noqa: F401
        from core.auth.models import User # noqa: F401
    except ImportError:
        # Fallback for core models or if sys.path is not adjusted
        from modules.catalogue.models.company import Company          # noqa: F401
        from modules.catalogue.models.product import Product          # noqa: F401
        from modules.catalogue.models.generation_job import GenerationJob  # noqa: F401
        from modules.catalogue.models.product_version import ProductVersion # noqa: F401
        from core.auth.models import User # noqa: F401

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def close_db() -> None:
    """Dispose of the engine connection pool."""
    await engine.dispose()
