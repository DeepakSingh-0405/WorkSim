from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.db.supabase import get_supabase_client
from app.schemas.learning import LearningHubResponse, MarkStudiedRequest
from app.schemas.profile import TrackId
from app.services.auth import AuthenticatedUser, get_current_user
from app.services.learning import get_learning_hub, mark_resource_studied
from app.services.workflow_contracts import LearningCardContract
from app.services.workflows import run_scraping_workflow

router = APIRouter(prefix="/api/learn", tags=["learning"])


class LearningCardSynthesizeRequest(BaseModel):
    source_url: str = Field(min_length=10, max_length=500)
    dimension: str = Field(min_length=2, max_length=80)
    raw_title: str = Field(default="", max_length=140)
    raw_text: str = Field(default="", max_length=6000)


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


@router.post("/{track_id}/synthesize", response_model=LearningCardContract)
async def synthesize_learning_card(
    track_id: TrackId,
    payload: LearningCardSynthesizeRequest,
    _user: AuthenticatedUser = Depends(get_current_user),
    client: Any = Depends(get_supabase_client),
) -> LearningCardContract:
    try:
        result = await run_scraping_workflow(
            client,
            track=track_id,
            source_url=payload.source_url,
            dimension=payload.dimension,
            raw_title=payload.raw_title,
            raw_text=payload.raw_text,
        )
        return LearningCardContract.model_validate(result["validated_card"])
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
