from typing import Any

from fastapi import HTTPException, status

from app.schemas.profile import TrackId
from app.schemas.scenario import ScenarioConfigCreate, ScenarioDetail, ScenarioSummary


def validate_scenario_payload(payload: dict[str, Any]) -> ScenarioConfigCreate:
    return ScenarioConfigCreate.model_validate(payload)


def list_scenarios(client: Any, track: TrackId | None = None) -> list[ScenarioSummary]:
    query = client.table("scenarios").select(
        "id, track, title, difficulty, summary, sla_seconds, burn_rate_per_min, rubric_weights, "
        "status, source, tech_stack, topic"
    )
    if track is not None:
        query = query.eq("track", track)
    response = query.order("created_at").execute()
    rows = getattr(response, "data", None) or []
    published = [row for row in rows if row.get("status", "PUBLISHED") == "PUBLISHED"]
    return [ScenarioSummary.model_validate(row) for row in published]


def get_scenario_by_id(client: Any, scenario_id: str) -> ScenarioDetail:
    response = (
        client.table("scenarios")
        .select(
            "id, track, title, difficulty, summary, initial_codebase, initial_logs, "
            "sla_seconds, burn_rate_per_min, rubric_weights, "
            "status, source, created_by, tech_stack, topic, audit_report, verification_config"
        )
        .eq("id", scenario_id)
        .maybe_single()
        .execute()
    )
    row = getattr(response, "data", None)
    if not isinstance(row, dict):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Scenario not found.",
        )
    return ScenarioDetail.model_validate(row)
