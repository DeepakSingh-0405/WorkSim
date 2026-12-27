from typing import Any, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.db.supabase import get_supabase_client
from app.schemas.profile import TrackId
from app.schemas.scenario import ScenarioDetail, ScenarioSummary
from app.services.auth import AuthenticatedUser, get_current_user
from app.services.scenarios import get_scenario_by_id, list_scenarios
from app.services.workflow_contracts import GeneratedScenarioContract
from app.services.workflows import run_scenario_generation_workflow

router = APIRouter(prefix="/api/scenarios", tags=["scenarios"])


class ScenarioDraftRequest(BaseModel):
    track: TrackId
    topic: str = Field(min_length=5, max_length=200)
    difficulty: Literal["beginner", "intermediate", "advanced"] = "intermediate"


@router.get("", response_model=list[ScenarioSummary])
async def get_scenarios(
    track: TrackId | None = Query(default=None),
    _user: AuthenticatedUser = Depends(get_current_user),
    client: Any = Depends(get_supabase_client),
) -> list[ScenarioSummary]:
    return list_scenarios(client, track=track)


@router.post("/draft", response_model=GeneratedScenarioContract)
async def draft_scenario(
    payload: ScenarioDraftRequest,
    _user: AuthenticatedUser = Depends(get_current_user),
    client: Any = Depends(get_supabase_client),
) -> GeneratedScenarioContract:
    try:
        result = await run_scenario_generation_workflow(
            client,
            request_id=str(uuid4()),
            track=payload.track,
            topic=payload.topic,
            difficulty=payload.difficulty,
        )
        return GeneratedScenarioContract.model_validate(result["validated_scenario"])
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


@router.get("/{scenario_id}", response_model=ScenarioDetail)
async def get_scenario_detail(
    scenario_id: str,
    _user: AuthenticatedUser = Depends(get_current_user),
    client: Any = Depends(get_supabase_client),
) -> ScenarioDetail:
    return get_scenario_by_id(client, scenario_id)
