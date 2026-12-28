from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.profile import TrackId

Difficulty = Literal["beginner", "intermediate", "advanced"]
ScenarioStatus = Literal["DRAFT", "AUDITING", "READY", "PUBLISHED", "REJECTED"]
ScenarioSource = Literal["curated", "ai_generated"]


class ScenarioFile(BaseModel):
    language: str = Field(min_length=1)
    content: str


class ScenarioLogEntry(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    timestamp: str
    level: str
    service: str
    message: str


class ScenarioConfigCreate(BaseModel):
    track: TrackId
    title: str = Field(min_length=3, max_length=200)
    difficulty: Difficulty
    summary: str = Field(min_length=10)
    initial_codebase: dict[str, Any] = Field(default_factory=dict)
    initial_logs: list[ScenarioLogEntry] = Field(default_factory=list)
    sla_seconds: int = Field(gt=0)
    burn_rate_per_min: float = Field(ge=0)
    rubric_weights: dict[str, int | float]

    @model_validator(mode="after")
    def validate_rubric_and_workspace(self) -> "ScenarioConfigCreate":
        if not self.rubric_weights:
            raise ValueError("rubric_weights must not be empty.")
        total = 0.0
        for name, weight in self.rubric_weights.items():
            if not name.strip():
                raise ValueError("Rubric dimension names must be non-empty.")
            if weight < 0:
                raise ValueError("Rubric weights must be non-negative.")
            total += float(weight)
        if abs(total - 100.0) > 1e-6:
            raise ValueError(f"Rubric weights must total 100%, got {total}.")

        files = self.initial_codebase.get("files")
        if files is not None:
            if not isinstance(files, dict):
                raise ValueError("initial_codebase.files must be an object mapping paths to file objects.")
            for path, meta in files.items():
                if not isinstance(path, str) or not path.strip():
                    raise ValueError("Scenario file paths must be non-empty strings.")
                ScenarioFile.model_validate(meta)

        return self


class ScenarioSummary(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    track: TrackId
    title: str
    difficulty: Difficulty
    summary: str
    sla_seconds: int
    burn_rate_per_min: float
    rubric_weights: dict[str, int | float]
    status: ScenarioStatus = "PUBLISHED"
    source: ScenarioSource = "curated"
    tech_stack: str = ""
    topic: str = ""


class ScenarioDetail(ScenarioSummary):
    initial_codebase: dict[str, Any] = Field(default_factory=dict)
    initial_logs: list[dict[str, Any]] = Field(default_factory=list)
    created_by: str | None = None
    audit_report: dict[str, Any] = Field(default_factory=dict)
    verification_config: dict[str, Any] = Field(default_factory=dict)


STUDIO_TRACK_STACK_OPTIONS: dict[str, tuple[str, ...]] = {
    "swe": (
        "Python 3.13 (Backend Services)",
        "Python 3.13 (Auth & HMAC Security)",
        "Python 3.13 (Rate Limiting & Workers)",
    ),
    "ml": (
        "Python, XGBoost, Feature Store",
        "Python, scikit-learn, Drift Monitor",
        "PyTorch, Feast, Canary Rollout",
    ),
    "pm": (
        "SQL, DuckDB Analytics, B2B SaaS",
        "Product Analytics, RICE Kanban, PRDs",
    ),
    "sales": (
        "B2B SaaS CPQ, MEDDIC CRM, InfoSec Review",
        "Enterprise Renewal, CPQ Margin Guardrails",
    ),
    "devops": (
        "Kubernetes, Terraform, Prometheus",
        "Kubernetes, Grafana PromQL, Runbooks",
        "Docker, CI Rollback, Incident Postmortem",
    ),
    "fde": (
        "Python 3.13, Webhooks, HMAC-SHA256",
        "Python 3.13, Legacy API Adapter",
    ),
}

STUDIO_TRACK_TOPIC_OPTIONS: dict[str, tuple[str, ...]] = {
    "swe": ("authentication", "rate limiting", "services", "idempotency"),
    "ml": ("feature calibration drift", "ranking latency", "threshold tuning"),
    "pm": ("onboarding activation drop", "checkout funnel", "enterprise permissions"),
    "sales": ("SOC2 security objection", "margin-safe discount", "multi-year renewal"),
    "devops": ("pod OOMKill recovery", "Terraform lock outage", "database pool saturation"),
    "fde": ("HMAC rotation adapter", "legacy payload normalization", "bank webhook cutover"),
}


class ScenarioStudioGenerateRequest(BaseModel):
    track: TrackId
    difficulty: Difficulty = "intermediate"
    tech_stack: str = Field(default="", max_length=120)
    topic: str = Field(default="", max_length=160)

    @model_validator(mode="after")
    def validate_supported_options(self) -> "ScenarioStudioGenerateRequest":
        self.tech_stack = self.tech_stack.strip()
        self.topic = self.topic.strip()
        allowed_stacks = STUDIO_TRACK_STACK_OPTIONS[self.track]
        if self.tech_stack and self.tech_stack not in allowed_stacks:
            raise ValueError(
                f"Tech stack '{self.tech_stack}' is not supported for track '{self.track}'. "
                f"Choose one of: {', '.join(allowed_stacks)}"
            )
        allowed_topics = STUDIO_TRACK_TOPIC_OPTIONS[self.track]
        if self.topic and self.topic not in allowed_topics:
            raise ValueError(
                f"Topic '{self.topic}' is not supported for track '{self.track}'. "
                f"Choose one of: {', '.join(allowed_topics)}"
            )
        return self


class ScenarioStudioRecord(ScenarioSummary):
    created_by: str | None = None
    created_at: str | None = None
    audit_report: dict[str, Any] = Field(default_factory=dict)
    initial_codebase: dict[str, Any] = Field(default_factory=dict)
    initial_logs: list[dict[str, Any]] = Field(default_factory=list)
