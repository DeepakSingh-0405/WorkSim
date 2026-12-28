from typing import Any, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.db.supabase import get_supabase_client
from app.schemas.profile import TrackId
from app.schemas.scenario import (
    ScenarioDetail,
    ScenarioStudioGenerateRequest,
    ScenarioStudioRecord,
    ScenarioSummary,
)
from app.services.auth import AuthenticatedUser, get_current_user
from app.services.scenario_studio import (
    generate_and_audit_studio_scenario,
    list_my_studio_scenarios,
    publish_studio_scenario,
)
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


@router.get("/studio", response_model=list[ScenarioStudioRecord])
async def get_my_studio_scenarios(
    user: AuthenticatedUser = Depends(get_current_user),
    client: Any = Depends(get_supabase_client),
) -> list[ScenarioStudioRecord]:
    return list_my_studio_scenarios(client, user)


@router.post("/studio/generate", response_model=ScenarioStudioRecord)
async def generate_studio_scenario(
    payload: ScenarioStudioGenerateRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    client: Any = Depends(get_supabase_client),
) -> ScenarioStudioRecord:
    return await generate_and_audit_studio_scenario(
        client,
        user,
        track=payload.track,
        difficulty=payload.difficulty,
        tech_stack=payload.tech_stack,
        topic=payload.topic,
    )


@router.post("/studio/{scenario_id}/publish", response_model=ScenarioStudioRecord)
async def publish_audited_scenario(
    scenario_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    client: Any = Depends(get_supabase_client),
) -> ScenarioStudioRecord:
    return publish_studio_scenario(client, user, scenario_id)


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
