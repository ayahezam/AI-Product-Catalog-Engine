"""
ExportConnect — FastAPI dependencies (DB session, settings, file validation).
"""

from typing import AsyncGenerator

from fastapi import Depends, HTTPException, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from config import Settings, get_settings
from database import async_session_factory


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """Yield an async database session, commit on success, rollback on error."""
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


def get_app_settings() -> Settings:
    """Return the validated Settings instance."""
    return get_settings()


def validate_image_file(file: UploadFile, settings: Settings) -> None:
    """Validate an uploaded image file's extension and size."""
    if file.filename:
        ext = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
        if ext not in settings.allowed_image_ext_list:
            raise HTTPException(
                status_code=422,
                detail=f"Invalid image format '{ext}'. Allowed: {settings.ALLOWED_IMAGE_EXTENSIONS}",
            )


def validate_cert_file(file: UploadFile, settings: Settings) -> None:
    """Validate an uploaded certificate file's extension."""
    if file.filename:
        ext = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
        if ext not in settings.allowed_cert_ext_list:
            raise HTTPException(
                status_code=422,
                detail=f"Invalid certificate format '{ext}'. Allowed: {settings.ALLOWED_CERT_EXTENSIONS}",
            )
