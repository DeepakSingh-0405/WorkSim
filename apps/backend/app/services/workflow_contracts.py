import asyncio
from collections.abc import Callable
from typing import Any, Literal, TypeVar

from google.genai import types as genai_types
from pydantic import BaseModel, Field, field_validator, model_validator
from pydantic_ai import Agent
from pydantic_ai.models.google import GoogleModel
from pydantic_ai.providers.google import GoogleProvider

from app.config import get_settings
from app.schemas.profile import TrackId, VALID_TRACKS

ContractT = TypeVar("ContractT", bound=BaseModel)

PYDANTIC_AI_GEMINI_MODELS = (
    "gemini-3.8-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
)

TRACK_DEFAULT_RUBRICS: dict[str, dict[str, float]] = {
    "swe": {
        "Root Cause Debugging": 25.0,
        "Code Quality & Testing": 25.0,
        "System Design Thinking": 20.0,
        "Stakeholder Communication": 20.0,
        "Incident Prioritization": 10.0,
    },
    "ml": {
        "Model Selection & Tuning": 25.0,
        "Data Analysis & Drift": 20.0,
        "Experiment Design": 20.0,
        "Results Communication": 20.0,
        "Production Readiness": 15.0,
    },
    "pm": {
        "User Story Quality": 25.0,
        "Problem Definition": 20.0,
        "Prioritization Framework": 20.0,
        "Stakeholder Alignment": 20.0,
        "Metrics & Success Criteria": 15.0,
    },
    "sales": {
        "Objection Handling": 25.0,
        "Prospecting & Discovery": 20.0,
        "Solution Presentation": 20.0,
        "Relationship Building": 20.0,
        "Closing Technique": 15.0,
    },
    "devops": {
        "Infrastructure Diagnosis": 25.0,
        "Incident Response": 25.0,
        "Automation & Tooling": 20.0,
        "Monitoring & Alerting": 15.0,
        "Post-Mortem Documentation": 15.0,
    },
    "fde": {
        "Client Engineering": 25.0,
        "Rapid Prototyping": 20.0,
        "Technical Communication": 20.0,
        "Solution Architecture": 20.0,
        "Stakeholder Management": 15.0,
    },
}


class EvaluationFeedbackContract(BaseModel):
    """Structured boundary contract for evidence-grounded qualitative evaluation feedback."""

    summary: str = Field(min_length=20, max_length=900)
    strengths: list[str] = Field(min_length=1, max_length=4)
    next_steps: list[str] = Field(min_length=1, max_length=4)

    def to_qualitative_text(self) -> str:
        strength_text = "; ".join(s.strip() for s in self.strengths if s.strip())
        next_text = "; ".join(n.strip() for n in self.next_steps if n.strip())
        parts = [self.summary.strip()]
        if strength_text:
            parts.append(f"Observed strengths: {strength_text}.")
        if next_text:
            parts.append(f"Recommended next steps: {next_text}.")
        return " ".join(parts)


class GeneratedScenarioContract(BaseModel):
    """Structured scenario generation contract enforcing rubric and track invariants."""

    track: TrackId
    title: str = Field(min_length=5, max_length=120)
    difficulty: Literal["beginner", "intermediate", "advanced"]
    summary: str = Field(min_length=20, max_length=500)
    sla_seconds: int = Field(ge=300, le=7200)
    burn_rate_per_min: float = Field(ge=10.0, le=1000.0)
    rubric_weights: dict[str, float]
    objective: str = Field(min_length=15, max_length=500)
    acceptance_criteria: list[str] = Field(min_length=2, max_length=6)
    starter_files: dict[str, str] = Field(min_length=1)
    initial_logs: list[dict[str, str]] = Field(min_length=1, max_length=8)

    @model_validator(mode="after")
    def _validate_rubric(self) -> "GeneratedScenarioContract":
        if self.track not in VALID_TRACKS:
            raise ValueError(f"Unsupported track '{self.track}'.")
        if len(self.rubric_weights) != 5:
            raise ValueError("rubric_weights must contain exactly 5 dimensions.")
        total = round(sum(float(v) for v in self.rubric_weights.values()), 2)
        if total != 100.0:
            raise ValueError(f"rubric_weights must sum to 100.0 (got {total}).")
        for dim, weight in self.rubric_weights.items():
            if float(weight) <= 0:
                raise ValueError(f"Rubric weight for '{dim}' must be positive.")
        if not any(v.strip() for v in self.starter_files.values()):
            raise ValueError("starter_files must include non-empty content.")
        return self


class LearningCardContract(BaseModel):
    """Structured Learning Hub card contract validated prior to curation."""

    track: TrackId
    dimension: str = Field(min_length=2, max_length=80)
    title: str = Field(min_length=5, max_length=140)
    source_url: str = Field(min_length=10, max_length=500)
    resource_type: Literal["article", "video", "docs", "paper"]
    summary: str = Field(min_length=20, max_length=600)
    key_takeaways: list[str] = Field(min_length=2, max_length=5)
    estimated_minutes: int = Field(ge=2, le=180)

    @field_validator("source_url")
    @classmethod
    def _validate_http_url(cls, value: str) -> str:
        cleaned = value.strip()
        if not (cleaned.startswith("https://") or cleaned.startswith("http://")):
            raise ValueError("source_url must start with http:// or https://")
        return cleaned


def _candidate_google_models() -> list[str]:
    settings = get_settings()
    configured = settings.litellm_gemini_model.strip()
    if configured.startswith("gemini/"):
        configured = configured.removeprefix("gemini/")
    candidates = [configured] if configured else []
    for m in PYDANTIC_AI_GEMINI_MODELS:
        if m not in candidates:
            candidates.append(m)
    return candidates


async def run_structured_contract(
    contract_cls: type[ContractT],
    *,
    instructions: str,
    user_prompt: str,
    fallback_factory: Callable[[], ContractT] | None = None,
    agent_runner: Callable[[type[ContractT], str, str, str], Any] | None = None,
    timeout_seconds: float | None = None,
    preferred_models: tuple[str, ...] | None = None,
) -> tuple[ContractT, str]:
    """Execute a PydanticAI structured-output call across Gemini fallback models.

    Returns `(validated_contract, source_label)`. Falls back deterministically
    only when `fallback_factory` is supplied and AI credentials or provider
    responses are unavailable/invalid.
    """
    settings = get_settings()
    if not settings.ai_configured and agent_runner is None:
        if fallback_factory is not None:
            return contract_cls.model_validate(fallback_factory()), "deterministic-fallback"
        raise ValueError("AI provider is not configured (GEMINI_API_KEY missing).")

    candidates = list(preferred_models) if preferred_models else _candidate_google_models()
    call_timeout = float(timeout_seconds) if timeout_seconds is not None else settings.ai_timeout_seconds
    last_error: Exception | None = None
    for model_name in candidates:
        try:
            if agent_runner is not None:
                raw_output = await agent_runner(contract_cls, model_name, instructions, user_prompt)
            else:
                provider = GoogleProvider(
                    api_key=settings.gemini_api_key.strip(),
                    retry_options=genai_types.HttpRetryOptions(attempts=1),
                )
                model = GoogleModel(model_name, provider=provider)
                agent = Agent(
                    model,
                    output_type=contract_cls,
                    instructions=instructions,
                    retries=1,
                )
                result = await asyncio.wait_for(
                    agent.run(user_prompt),
                    timeout=call_timeout,
                )
                raw_output = result.output

            validated = (
                raw_output
                if isinstance(raw_output, contract_cls)
                else contract_cls.model_validate(raw_output)
            )
            return validated, f"pydantic-ai:{model_name}"
        except Exception as exc:
            last_error = exc
            continue

    if fallback_factory is not None:
        return contract_cls.model_validate(fallback_factory()), "deterministic-fallback"
    if last_error is not None:
        raise last_error
    raise ValueError(f"Failed to validate contract {contract_cls.__name__}.")
