from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.scenario import ScenarioDetail

SessionStatus = Literal["ACTIVE", "SUBMITTED", "EVALUATED", "FAILED"]

ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "ACTIVE": {"SUBMITTED", "FAILED"},
    "SUBMITTED": {"EVALUATED", "FAILED"},
    "EVALUATED": set(),
    "FAILED": set(),
}


class CreateSessionRequest(BaseModel):
    scenario_id: str = Field(min_length=1)


class SaveDraftRequest(BaseModel):
    files: dict[str, str]
    active_file: str | None = None


class SubmitSessionRequest(BaseModel):
    files: dict[str, str]


class RecordEventRequest(BaseModel):
    type: Literal["terminal_command", "slack_message", "log_inspected"]
    payload: dict[str, Any] = Field(default_factory=dict)


class SessionSummaryResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    user_id: str
    scenario_id: str
    status: SessionStatus
    started_at: str
    submitted_at: str | None = None
    evaluated_at: str | None = None


class SessionDetailResponse(SessionSummaryResponse):
    current_state: dict[str, Any] = Field(default_factory=dict)
    elapsed_seconds: int = 0
    sla_remaining_seconds: int = 0
    burn_cost_accrued: float = 0.0
    unlocked_timeline_events: list[dict[str, Any]] = Field(default_factory=list)
    scenario: ScenarioDetail
