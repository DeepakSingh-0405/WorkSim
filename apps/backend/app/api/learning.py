from typing import Any

from fastapi import APIRouter, Depends

from app.db.supabase import get_supabase_client
from app.schemas.learning import LearningHubResponse, MarkStudiedRequest
from app.schemas.profile import TrackId
from app.services.auth import AuthenticatedUser, get_current_user
from app.services.learning import get_learning_hub, mark_resource_studied

router = APIRouter(prefix="/api/learn", tags=["learning"])


@router.get("/{track_id}", response_model=LearningHubResponse)
async def read_learning_hub(
    track_id: TrackId,
    user: AuthenticatedUser = Depends(get_current_user),
    client: Any = Depends(get_supabase_client),
) -> LearningHubResponse:
    return get_learning_hub(client, user, track_id)


@router.post("/{track_id}/studied", response_model=LearningHubResponse)
async def update_studied_resource(
    track_id: TrackId,
    payload: MarkStudiedRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    client: Any = Depends(get_supabase_client),
) -> LearningHubResponse:
    return mark_resource_studied(
        client,
        user,
        track_id,
        payload.resource_id,
        studied=payload.studied,
    )
