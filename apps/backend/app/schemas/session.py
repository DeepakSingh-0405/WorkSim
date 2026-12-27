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
    type: Literal["terminal_command", "slack_message", "log_inspected", "artifact_inspected"]
    payload: dict[str, Any] = Field(default_factory=dict)


class AssistantMessageRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    client_message_id: str | None = Field(default=None, max_length=80)


class ColleagueInfo(BaseModel):
    handle: str
    display_name: str
    role: str
    specialty: str
    is_default: bool = False


class ColleagueRosterResponse(BaseModel):
    track: str
    colleagues: list[ColleagueInfo]


class WorkflowStatusResponse(BaseModel):
    thread_id: str
    checkpoint_count: int = 0
    latest_checkpoint_id: str | None = None
    completed_steps: list[str] = Field(default_factory=list)
    feedback_source: str = ""


class VerificationCheck(BaseModel):
    name: str
    passed: bool
    detail: str = ""


class VerificationResult(BaseModel):
    status: Literal["PASSED", "FAILED", "INFRA_ERROR"]
    passed: bool
    passed_count: int = 0
    total_count: int = 0
    checks: list[VerificationCheck] = Field(default_factory=list)
    stdout: str = ""
    stderr: str = ""
    runner: str = "vercel-sandbox"


class ScorecardResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    session_id: str
    user_id: str
    overall_score: float
    dimension_scores: dict[str, float]
    qualitative_feedback: str
    remediation_resource_ids: list[str] = Field(default_factory=list)
    verification: dict[str, Any] | None = None
    created_at: str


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
