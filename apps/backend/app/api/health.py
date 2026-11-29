from fastapi import APIRouter

from app.config import get_settings

router = APIRouter(tags=["health"])


@router.get("/health")
async def health_check() -> dict[str, object]:
    settings = get_settings()
    return {
        "status": "ok",
        "service": "worksim-backend",
        "environment": settings.app_env,
        "supabase_configured": settings.supabase_configured,
    }
