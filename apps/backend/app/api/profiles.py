from typing import Any

from fastapi import APIRouter, Depends

from app.db.supabase import get_supabase_client
from app.schemas.profile import ProfileResponse, UpdateTrackRequest
from app.services.auth import AuthenticatedUser, get_current_user
from app.services.profiles import get_or_create_profile, update_selected_track

router = APIRouter(prefix="/api/me", tags=["profiles"])


@router.get("", response_model=ProfileResponse)
async def read_my_profile(
    user: AuthenticatedUser = Depends(get_current_user),
    client: Any = Depends(get_supabase_client),
) -> ProfileResponse:
    return get_or_create_profile(client, user)


@router.patch("/track", response_model=ProfileResponse)
async def select_my_track(
    payload: UpdateTrackRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    client: Any = Depends(get_supabase_client),
) -> ProfileResponse:
    return update_selected_track(client, user, payload.selected_track)
