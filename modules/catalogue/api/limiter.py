"""
ExportConnect — Rate Limiter.
"""
from slowapi import Limiter
from slowapi.util import get_remote_address

# Global default limit: 50 requests per minute per IP
limiter = Limiter(key_func=get_remote_address, default_limits=["50/minute"])
