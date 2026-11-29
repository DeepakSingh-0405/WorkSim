from functools import lru_cache

from fastapi import HTTPException, status
from supabase import Client, create_client

from app.config import get_settings


@lru_cache
def _cached_client(url: str, key: str) -> Client:
    return create_client(url, key)


def get_supabase_client() -> Client:
    settings = get_settings()
    if not settings.supabase_configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Supabase is not configured on the backend.",
        )
    return _cached_client(
        settings.supabase_url.strip(),
        settings.supabase_service_role_key.strip(),
    )
