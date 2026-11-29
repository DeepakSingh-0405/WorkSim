from typing import Any

from fastapi import APIRouter, Depends, Query

from app.db.supabase import get_supabase_client
from app.schemas.profile import TrackId
from app.schemas.scenario import ScenarioDetail, ScenarioSummary
from app.services.auth import AuthenticatedUser, get_current_user
from app.services.scenarios import get_scenario_by_id, list_scenarios

router = APIRouter(prefix="/api/scenarios", tags=["scenarios"])


@router.get("", response_model=list[ScenarioSummary])
async def get_scenarios(
    track: TrackId | None = Query(default=None),
    _user: AuthenticatedUser = Depends(get_current_user),
    client: Any = Depends(get_supabase_client),
) -> list[ScenarioSummary]:
    return list_scenarios(client, track=track)


@router.get("/{scenario_id}", response_model=ScenarioDetail)
async def get_scenario_detail(
    scenario_id: str,
    _user: AuthenticatedUser = Depends(get_current_user),
    client: Any = Depends(get_supabase_client),
) -> ScenarioDetail:
    return get_scenario_by_id(client, scenario_id)
