"""
ExportConnect — Fernet encryption service for sensitive fields.
Encrypts MOQ, price, contact emails before DB storage.
Decrypts on retrieval via ORM properties.
"""

import structlog
from cryptography.fernet import Fernet

logger = structlog.get_logger(__name__)


def get_fernet(key: str) -> Fernet:
    """Create a Fernet cipher from the given key string."""
    return Fernet(key.encode() if isinstance(key, str) else key)


def encrypt(value: str | None, key: str) -> bytes | None:
    """Encrypt a string value. Returns None if value is None."""
    if value is None:
        return None
    return get_fernet(key).encrypt(value.encode())


def decrypt(value: bytes | None, key: str) -> str | None:
    """Decrypt bytes back to string. Returns None on failure."""
    if value is None:
        return None
    try:
        return get_fernet(key).decrypt(value).decode()
    except Exception as e:
        logger.error("decryption_failed", error=str(e))
        return None
