import hashlib
from collections.abc import Awaitable, Callable
import ipaddress
from typing import Any, TypedDict
from urllib.parse import urlparse

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph

from app.schemas.profile import VALID_TRACKS
from app.schemas.scenario import ScenarioDetail
from app.schemas.session import VerificationResult
from app.services.checkpoint_saver import SupabasePostgresSaver
from app.services.learning import SKILL_GAP_THRESHOLD
from app.services.sandbox_runner import SandboxExecutor, verify_submission
from app.services.scoring import (
    _deterministic_feedback,
    compute_track_dimension_scores,
    compute_weighted_overall_score,
)
from app.services.workflow_contracts import (
    TRACK_DEFAULT_RUBRICS,
    EvaluationFeedbackContract,
    GeneratedScenarioContract,
    LearningCardContract,
    run_structured_contract,
)

MAX_WORKFLOW_RETRIES = 2


class SandboxInfraError(RuntimeError):
    """Raised when sandbox infrastructure fails during evaluation verification."""


class EvaluationState(TypedDict, total=False):
    session_id: str
    user_id: str
    track: str
    scenario_data: dict[str, Any]
    submitted_files: dict[str, str]
    events: list[dict[str, Any]]
    messages: list[dict[str, Any]]
    elapsed_seconds: int
    verification: dict[str, Any]
    dimension_scores: dict[str, float]
    overall_score: float
    remediation_resource_ids: list[str]
    qualitative_feedback: str
    feedback_source: str
    completed_steps: list[str]


class ScenarioGenState(TypedDict, total=False):
    request_id: str
    track: str
    topic: str
    difficulty: str
    outline: str
    raw_draft: dict[str, Any]
    validated_scenario: dict[str, Any]
    validation_error: str
    attempts: int
    max_attempts: int
    completed_steps: list[str]


class ScrapingState(TypedDict, total=False):
    track: str
    source_url: str
    dimension: str
    raw_title: str
    raw_text: str
    raw_card: dict[str, Any]
    validated_card: dict[str, Any]
    validation_error: str
    attempts: int
    max_attempts: int
    completed_steps: list[str]


def resolve_checkpointer(client: Any | None) -> BaseCheckpointSaver[Any]:
    """Return PostgreSQL-backed checkpointer for Supabase clients.

    Test doubles with a `.db` dictionary that do not seed `workflow_checkpoints`
    receive `InMemorySaver` so unrelated track unit tests stay isolated while all
    real Supabase clients always persist checkpoints to Postgres.
    """
    if client is None:
        return InMemorySaver()
    fake_db = getattr(client, "db", None)
    if isinstance(fake_db, dict) and "workflow_checkpoints" not in fake_db:
        return InMemorySaver()
    return SupabasePostgresSaver(client)


def _select_remediation_ids_from_client(
    client: Any,
    track: str,
    dimension_scores: dict[str, float],
) -> list[str]:
    low_dims = {dim for dim, score in dimension_scores.items() if score < SKILL_GAP_THRESHOLD}
    if not low_dims and dimension_scores:
        lowest = min(dimension_scores, key=lambda d: dimension_scores[d])
        low_dims = {lowest}

    res = (
        client.table("learning_resources")
        .select("id, dimension")
        .eq("track", track)
        .execute()
    )
    rows = getattr(res, "data", None) or []
    return [str(r["id"]) for r in rows if r.get("dimension") in low_dims]


def _append_step(existing: list[str] | None, step: str) -> list[str]:
    steps = list(existing or [])
    if step not in steps:
        steps.append(step)
    return steps


def _fallback_feedback_contract(
    scenario: ScenarioDetail,
    dimension_scores: dict[str, float],
    verification: VerificationResult,
    messages: list[dict[str, Any]],
    events: list[dict[str, Any]],
    elapsed_seconds: int,
) -> EvaluationFeedbackContract:
    summary = _deterministic_feedback(
        dimension_scores,
        verification,
        messages,
        events,
        elapsed_seconds,
        scenario.sla_seconds,
    )
    if len(summary) < 20:
        summary = f"Completed {scenario.title} evaluation with verified check summary."
    highest_dim = max(dimension_scores, key=lambda k: dimension_scores[k])
    lowest_dim = min(dimension_scores, key=lambda k: dimension_scores[k])
    passed_names = [c.name for c in verification.checks if c.passed][:2]
    failed_names = [c.name for c in verification.checks if not c.passed][:2]

    strengths = [f"{highest_dim} ({dimension_scores[highest_dim]}/100)"]
    if passed_names:
        strengths.append(f"Passed checks: {', '.join(passed_names)}")
    next_steps = [f"Review {lowest_dim} ({dimension_scores[lowest_dim]}/100) in Learning Hub"]
    if failed_names:
        next_steps.append(f"Address failed checks: {', '.join(failed_names)}")

    return EvaluationFeedbackContract(
        summary=summary[:900],
        strengths=strengths[:4],
        next_steps=next_steps[:4],
    )


async def run_evaluation_workflow(
    client: Any,
    *,
    session_id: str,
    user_id: str,
    scenario: ScenarioDetail,
    submitted_files: dict[str, str],
    events: list[dict[str, Any]],
    messages: list[dict[str, Any]],
    elapsed_seconds: int,
    executor: SandboxExecutor | None = None,
    verifier_fn: Callable[..., Awaitable[VerificationResult]] = verify_submission,
    checkpointer: BaseCheckpointSaver[Any] | None = None,
    agent_runner: Callable[..., Any] | None = None,
) -> EvaluationState:
    """Execute the durable checkpointed LangGraph evaluation workflow."""
    saver = checkpointer or resolve_checkpointer(client)
    thread_config = {"configurable": {"thread_id": f"eval:{session_id}"}}

    async def verify_work(state: EvaluationState) -> dict[str, Any]:
        # On resume after a later node failure, reuse the checkpointed verification result.
        existing = state.get("verification")
        if isinstance(existing, dict) and existing.get("status") in {"PASSED", "FAILED"}:
            return {
                "completed_steps": _append_step(state.get("completed_steps"), "verify_work"),
            }

        sc = ScenarioDetail.model_validate(state["scenario_data"])
        verification = await verifier_fn(
            sc,
            state["submitted_files"],
            executor=executor,
        )
        if verification.status == "INFRA_ERROR":
            raise SandboxInfraError(
                verification.stderr or "Authoritative execution sandbox is unavailable."
            )
        return {
            "verification": verification.model_dump(),
            "completed_steps": _append_step(state.get("completed_steps"), "verify_work"),
        }

    def compute_score(state: EvaluationState) -> dict[str, Any]:
        existing_scores = state.get("dimension_scores")
        existing_overall = state.get("overall_score")
        existing_remediation = state.get("remediation_resource_ids")
        if (
            isinstance(existing_scores, dict)
            and existing_scores
            and existing_overall is not None
            and isinstance(existing_remediation, list)
        ):
            return {
                "completed_steps": _append_step(state.get("completed_steps"), "compute_score"),
            }

        sc = ScenarioDetail.model_validate(state["scenario_data"])
        verification = VerificationResult.model_validate(state["verification"])
        dim_scores = compute_track_dimension_scores(
            scenario=sc,
            submitted_files=state["submitted_files"],
            verification=verification,
            events=state.get("events") or [],
            messages=state.get("messages") or [],
            elapsed_seconds=int(state.get("elapsed_seconds") or 0),
        )
        overall = compute_weighted_overall_score(dim_scores, sc.rubric_weights)
        remediation_ids = _select_remediation_ids_from_client(client, sc.track, dim_scores)
        return {
            "dimension_scores": dim_scores,
            "overall_score": overall,
            "remediation_resource_ids": remediation_ids,
            "completed_steps": _append_step(state.get("completed_steps"), "compute_score"),
        }

    async def generate_feedback(state: EvaluationState) -> dict[str, Any]:
        sc = ScenarioDetail.model_validate(state["scenario_data"])
        verification = VerificationResult.model_validate(state["verification"])
        dim_scores = {k: float(v) for k, v in (state.get("dimension_scores") or {}).items()}
        overall = float(state.get("overall_score") or 0.0)
        elapsed = int(state.get("elapsed_seconds") or 0)
        ev_list = state.get("events") or []
        msg_list = state.get("messages") or []

        candidate_msgs = [
            str(m.get("text", ""))[:200]
            for m in msg_list
            if m.get("role") == "candidate"
        ][-5:]
        checks_summary = [f"{c.name}: {'PASS' if c.passed else 'FAIL'}" for c in verification.checks]
        prompt = (
            f"Scenario: {sc.title} ({sc.track})\n"
            f"Overall score: {overall}/100\n"
            f"Dimension scores: {dim_scores}\n"
            f"Authoritative checks: {checks_summary}\n"
            f"Elapsed SLA: {elapsed}s / {sc.sla_seconds}s\n"
            f"Recorded events: {len(ev_list)}\n"
            f"Candidate channel updates: {candidate_msgs or ['(none)']}\n\n"
            "Synthesize concise factual feedback citing ONLY the observed checks, metrics, and messages above. "
            "Never invent scores or test results."
        )

        contract, source = await run_structured_contract(
            EvaluationFeedbackContract,
            instructions=(
                "You summarize WorkSim evaluation evidence strictly and accurately into "
                "EvaluationFeedbackContract without inventing checks or metrics."
            ),
            user_prompt=prompt,
            fallback_factory=lambda: _fallback_feedback_contract(
                sc, dim_scores, verification, msg_list, ev_list, elapsed
            ),
            agent_runner=agent_runner,
        )
        return {
            "qualitative_feedback": contract.to_qualitative_text(),
            "feedback_source": source,
            "completed_steps": _append_step(state.get("completed_steps"), "generate_feedback"),
        }

    builder = StateGraph(EvaluationState)
    builder.add_node("verify_work", verify_work)
    builder.add_node("compute_score", compute_score)
    builder.add_node("generate_feedback", generate_feedback)
    builder.add_edge(START, "verify_work")
    builder.add_edge("verify_work", "compute_score")
    builder.add_edge("compute_score", "generate_feedback")
    builder.add_edge("generate_feedback", END)
    graph = builder.compile(checkpointer=saver)

    # Check if verification was already checkpointed on this thread so partial failures resume cleanly.
    saved = await saver.aget_tuple(thread_config)
    initial_input: dict[str, Any] = {
        "session_id": session_id,
        "user_id": user_id,
        "track": scenario.track,
        "scenario_data": scenario.model_dump(),
        "submitted_files": submitted_files,
        "events": events,
        "messages": messages,
        "elapsed_seconds": elapsed_seconds,
    }
    if saved and isinstance(saved.checkpoint.get("channel_values"), dict):
        prev_vals = saved.checkpoint["channel_values"]
        same_submission = prev_vals.get("submitted_files") == submitted_files
        if (
            same_submission
            and isinstance(prev_vals.get("verification"), dict)
            and prev_vals["verification"].get("status") in {"PASSED", "FAILED"}
        ):
            initial_input["verification"] = prev_vals["verification"]
        if same_submission and isinstance(prev_vals.get("dimension_scores"), dict):
            initial_input["dimension_scores"] = prev_vals["dimension_scores"]
        if same_submission and prev_vals.get("overall_score") is not None:
            initial_input["overall_score"] = prev_vals["overall_score"]
        if same_submission and isinstance(prev_vals.get("remediation_resource_ids"), list):
            initial_input["remediation_resource_ids"] = prev_vals["remediation_resource_ids"]

    final_state = await graph.ainvoke(initial_input, thread_config)
    return final_state


async def get_evaluation_workflow_status(
    client: Any,
    session_id: str,
    *,
    checkpointer: BaseCheckpointSaver[Any] | None = None,
) -> dict[str, Any]:
    """Read durable LangGraph checkpoint status for an evaluation session thread."""
    saver = checkpointer or resolve_checkpointer(client)
    thread_id = f"eval:{session_id}"
    thread_config = {"configurable": {"thread_id": thread_id}}
    checkpoints: list[Any] = []
    async for item in saver.alist(thread_config):
        checkpoints.append(item)

    latest = checkpoints[0] if checkpoints else None
    channel_values = (
        latest.checkpoint.get("channel_values", {})
        if latest and isinstance(latest.checkpoint, dict)
        else {}
    )
    latest_id = (
        latest.config.get("configurable", {}).get("checkpoint_id")
        if latest and isinstance(latest.config, dict)
        else None
    )
    return {
        "thread_id": thread_id,
        "checkpoint_count": len(checkpoints),
        "latest_checkpoint_id": str(latest_id) if latest_id else None,
        "completed_steps": list(channel_values.get("completed_steps") or []),
        "feedback_source": str(channel_values.get("feedback_source") or ""),
    }


async def run_scenario_generation_workflow(
    client: Any | None,
    *,
    request_id: str,
    track: str,
    topic: str,
    difficulty: str = "intermediate",
    allow_fallback: bool = True,
    checkpointer: BaseCheckpointSaver[Any] | None = None,
    agent_runner: Callable[..., Any] | None = None,
) -> ScenarioGenState:
    """Execute the durable checkpointed LangGraph workflow for advisory scenario drafting."""
    if track not in VALID_TRACKS:
        raise ValueError(f"Unsupported track '{track}'.")

    saver = checkpointer or resolve_checkpointer(client)
    thread_config = {"configurable": {"thread_id": f"scen-gen:{request_id}"}}
    default_rubric = TRACK_DEFAULT_RUBRICS[track]

    def plan_outline(state: ScenarioGenState) -> dict[str, Any]:
        outline = (
            f"Track={state['track']} Difficulty={state['difficulty']} Topic={state['topic']}. "
            f"Required 5 rubric dimensions summing to 100: {default_rubric}."
        )
        return {
            "outline": outline,
            "attempts": 0,
            "max_attempts": int(state.get("max_attempts") or MAX_WORKFLOW_RETRIES),
            "completed_steps": _append_step(state.get("completed_steps"), "plan_outline"),
        }

    async def synthesize_draft(state: ScenarioGenState) -> dict[str, Any]:
        attempt_num = int(state.get("attempts") or 0) + 1
        prior_error = state.get("validation_error") or ""
        prompt = (
            f"Draft a realistic {state['difficulty']} simulation scenario for track '{state['track']}' "
            f"focused on '{state['topic']}'. Use these exact 5 rubric keys summing to 100.0: {default_rubric}.\n"
            + (f"Previous validation error to fix: {prior_error}" if prior_error else "")
        )

        def fallback() -> GeneratedScenarioContract:
            file_key = "src/service.py" if state["track"] in {"swe", "ml", "fde"} else "artifact_plan.json"
            starter = (
                "def process_event(payload):\n    raise NotImplementedError('Implement fix')\n"
                if file_key.endswith(".py")
                else '{"summary": "Draft initial remediation notes", "actions": []}'
            )
            return GeneratedScenarioContract(
                track=state["track"],  # type: ignore[arg-type]
                title=f"{state['topic'].strip()[:80]} Simulation",
                difficulty=state["difficulty"],  # type: ignore[arg-type]
                summary=f"Investigate and resolve {state['topic'].strip()} under realistic production SLA constraints.",
                sla_seconds=1800,
                burn_rate_per_min=120.0,
                rubric_weights=dict(default_rubric),
                objective=f"Diagnose, fix, and communicate mitigation for {state['topic'].strip()}.",
                acceptance_criteria=[
                    f"Resolve root cause for {state['topic'].strip()}",
                    "Post concise incident communication in channel",
                ],
                starter_files={file_key: starter},
                initial_logs=[
                    {
                        "id": "log-1",
                        "level": "ERROR",
                        "service": f"{state['track']}-svc",
                        "message": f"Anomaly detected related to {state['topic'].strip()}",
                    }
                ],
            )

        try:
            contract, _ = await run_structured_contract(
                GeneratedScenarioContract,
                instructions=(
                    "You author WorkSim training scenarios strictly adhering to GeneratedScenarioContract "
                    "with 5 positive rubric weights summing to exactly 100.0."
                ),
                user_prompt=prompt,
                fallback_factory=fallback if allow_fallback else None,
                agent_runner=agent_runner,
            )
            return {
                "raw_draft": contract.model_dump(),
                "attempts": attempt_num,
                "validation_error": "",
                "completed_steps": _append_step(state.get("completed_steps"), "synthesize_draft"),
            }
        except Exception as exc:
            return {
                "raw_draft": {},
                "attempts": attempt_num,
                "validation_error": str(exc),
                "completed_steps": _append_step(state.get("completed_steps"), "synthesize_draft"),
            }

    def validate_draft(state: ScenarioGenState) -> dict[str, Any]:
        if state.get("validation_error") and not state.get("raw_draft"):
            return {
                "completed_steps": _append_step(state.get("completed_steps"), "validate_draft"),
            }
        try:
            validated = GeneratedScenarioContract.model_validate(state.get("raw_draft") or {})
            return {
                "validated_scenario": validated.model_dump(),
                "validation_error": "",
                "completed_steps": _append_step(state.get("completed_steps"), "validate_draft"),
            }
        except Exception as exc:
            return {
                "validation_error": str(exc),
                "completed_steps": _append_step(state.get("completed_steps"), "validate_draft"),
            }

    def route_after_validate(state: ScenarioGenState) -> str:
        if state.get("validated_scenario"):
            return "done"
        if int(state.get("attempts") or 0) < int(state.get("max_attempts") or MAX_WORKFLOW_RETRIES):
            return "retry"
        return "done"

    builder = StateGraph(ScenarioGenState)
    builder.add_node("plan_outline", plan_outline)
    builder.add_node("synthesize_draft", synthesize_draft)
    builder.add_node("validate_draft", validate_draft)
    builder.add_edge(START, "plan_outline")
    builder.add_edge("plan_outline", "synthesize_draft")
    builder.add_edge("synthesize_draft", "validate_draft")
    builder.add_conditional_edges(
        "validate_draft",
        route_after_validate,
        {"retry": "synthesize_draft", "done": END},
    )
    graph = builder.compile(checkpointer=saver)

    result = await graph.ainvoke(
        {
            "request_id": request_id,
            "track": track,
            "topic": topic.strip(),
            "difficulty": difficulty,
        },
        thread_config,
    )
    if result.get("validation_error") and not result.get("validated_scenario"):
        raise ValueError(result["validation_error"])
    return result


def validate_safe_external_url(url: str) -> str:
    """Reject non-HTTP schemes and loopback/private targets before scraping."""
    parsed = urlparse((url or "").strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("Source URL must be a valid http:// or https:// URL.")
    hostname = (parsed.hostname or "").lower()
    if not hostname or hostname in {"localhost", "127.0.0.1", "0.0.0.0", "::1"}:
        raise ValueError("Localhost and loopback URLs are not allowed.")
    try:
        ip = ipaddress.ip_address(hostname)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
            raise ValueError("Private or reserved IP URLs are not allowed.")
    except ValueError as exc:
        if "not allowed" in str(exc):
            raise
    return parsed.geturl()


async def run_scraping_workflow(
    client: Any | None,
    *,
    track: str,
    source_url: str,
    dimension: str,
    raw_title: str = "",
    raw_text: str = "",
    extractor_fn: Callable[[str], Awaitable[tuple[str, str]]] | None = None,
    allow_fallback: bool = True,
    checkpointer: BaseCheckpointSaver[Any] | None = None,
    agent_runner: Callable[..., Any] | None = None,
) -> ScrapingState:
    """Execute the durable checkpointed LangGraph workflow for Learning Hub card synthesis."""
    if track not in VALID_TRACKS:
        raise ValueError(f"Unsupported track '{track}'.")
    safe_url = validate_safe_external_url(source_url)
    url_hash = hashlib.sha256(safe_url.encode("utf-8")).hexdigest()[:12]

    saver = checkpointer or resolve_checkpointer(client)
    thread_config = {"configurable": {"thread_id": f"scrape:{track}:{url_hash}"}}

    async def fetch_source(state: ScrapingState) -> dict[str, Any]:
        title = state.get("raw_title") or ""
        text = state.get("raw_text") or ""
        if not text and extractor_fn is not None:
            fetched_title, fetched_text = await extractor_fn(state["source_url"])
            title = title or fetched_title
            text = fetched_text
        if not text.strip():
            text = f"Engineering guide for {state['dimension']} at {state['source_url']}."
        return {
            "raw_title": (title or f"{state['dimension']} Reference")[:140],
            "raw_text": text[:6000],
            "attempts": 0,
            "max_attempts": int(state.get("max_attempts") or MAX_WORKFLOW_RETRIES),
            "completed_steps": _append_step(state.get("completed_steps"), "fetch_source"),
        }

    async def synthesize_card(state: ScrapingState) -> dict[str, Any]:
        attempt_num = int(state.get("attempts") or 0) + 1
        prior_error = state.get("validation_error") or ""
        prompt = (
            f"Track: {state['track']}\nDimension: {state['dimension']}\n"
            f"Source URL: {state['source_url']}\nTitle: {state['raw_title']}\n"
            f"Extracted excerpt:\n{state['raw_text'][:3000]}\n\n"
            "Produce a factual LearningCardContract JSON summary and 2-4 practical takeaways."
            + (f"\nPrevious validation error to fix: {prior_error}" if prior_error else "")
        )

        def fallback() -> LearningCardContract:
            snippet = " ".join((state.get("raw_text") or "").split())[:220]
            return LearningCardContract(
                track=state["track"],  # type: ignore[arg-type]
                dimension=state["dimension"],
                title=state["raw_title"],
                source_url=state["source_url"],
                resource_type="article",
                summary=f"Curated summary for {state['dimension']}: {snippet}"[:600],
                key_takeaways=[
                    f"Review core failure modes in {state['dimension']}",
                    "Verify changes against observable metrics and boundary checks",
                ],
                estimated_minutes=8,
            )

        try:
            contract, _ = await run_structured_contract(
                LearningCardContract,
                instructions=(
                    "Summarize extracted technical documentation strictly into LearningCardContract "
                    "without fabricating quotes or unverified metrics."
                ),
                user_prompt=prompt,
                fallback_factory=fallback if allow_fallback else None,
                agent_runner=agent_runner,
            )
            return {
                "raw_card": contract.model_dump(),
                "attempts": attempt_num,
                "validation_error": "",
                "completed_steps": _append_step(state.get("completed_steps"), "synthesize_card"),
            }
        except Exception as exc:
            return {
                "raw_card": {},
                "attempts": attempt_num,
                "validation_error": str(exc),
                "completed_steps": _append_step(state.get("completed_steps"), "synthesize_card"),
            }

    def validate_card(state: ScrapingState) -> dict[str, Any]:
        if state.get("validation_error") and not state.get("raw_card"):
            return {
                "completed_steps": _append_step(state.get("completed_steps"), "validate_card"),
            }
        try:
            validated = LearningCardContract.model_validate(state.get("raw_card") or {})
            return {
                "validated_card": validated.model_dump(),
                "validation_error": "",
                "completed_steps": _append_step(state.get("completed_steps"), "validate_card"),
            }
        except Exception as exc:
            return {
                "validation_error": str(exc),
                "completed_steps": _append_step(state.get("completed_steps"), "validate_card"),
            }

    def route_after_validate(state: ScrapingState) -> str:
        if state.get("validated_card"):
            return "done"
        if int(state.get("attempts") or 0) < int(state.get("max_attempts") or MAX_WORKFLOW_RETRIES):
            return "retry"
        return "done"

    builder = StateGraph(ScrapingState)
    builder.add_node("fetch_source", fetch_source)
    builder.add_node("synthesize_card", synthesize_card)
    builder.add_node("validate_card", validate_card)
    builder.add_edge(START, "fetch_source")
    builder.add_edge("fetch_source", "synthesize_card")
    builder.add_edge("synthesize_card", "validate_card")
    builder.add_conditional_edges(
        "validate_card",
        route_after_validate,
        {"retry": "synthesize_card", "done": END},
    )
    graph = builder.compile(checkpointer=saver)

    result = await graph.ainvoke(
        {
            "track": track,
            "source_url": safe_url,
            "dimension": dimension.strip(),
            "raw_title": raw_title.strip(),
            "raw_text": raw_text,
        },
        thread_config,
    )
    if result.get("validation_error") and not result.get("validated_card"):
        raise ValueError(result["validation_error"])
    return result
