from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.profile import TrackId

Difficulty = Literal["beginner", "intermediate", "advanced"]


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


class ScenarioDetail(ScenarioSummary):
    initial_codebase: dict[str, Any] = Field(default_factory=dict)
    initial_logs: list[dict[str, Any]] = Field(default_factory=list)
