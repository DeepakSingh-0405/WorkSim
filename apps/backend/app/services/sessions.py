import asyncio
import json
from collections.abc import AsyncIterator, Callable
from datetime import datetime, timezone
from typing import Any, Awaitable
from uuid import uuid4

from fastapi import HTTPException, status

from app.schemas.scenario import ScenarioDetail
from app.schemas.session import (
    ALLOWED_TRANSITIONS,
    ColleagueInfo,
    ColleagueRosterResponse,
    RecordEventRequest,
    SaveDraftRequest,
    ScorecardResponse,
    SessionDetailResponse,
    SessionStatus,
    SessionSummaryResponse,
    SubmitSessionRequest,
    WorkflowStatusResponse,
)
from app.services.adk_colleagues import (
    ColleagueReply,
    generate_colleague_reply,
    stream_colleague_reply,
)
from app.services.ai_assistant import AssistantReply
from app.services.auth import AuthenticatedUser
from app.services.colleagues import (
    MentionRouteResult,
    get_colleagues_for_track,
    route_mention,
)
from app.services.learning import SKILL_GAP_THRESHOLD
from app.services.profiles import get_or_create_profile
from app.services.sandbox_runner import SandboxExecutor, verify_submission
from app.services.scenarios import get_scenario_by_id
from app.services.scoring import (
    compute_track_dimension_scores,
    compute_weighted_overall_score,
    generate_evidence_feedback,
)
from app.services.terminal_sim import simulate_terminal_command
from app.services.workflows import (
    SandboxInfraError,
    get_evaluation_workflow_status,
    run_evaluation_workflow,
)

MAX_EVENTS = 200
MAX_TERMINAL_HISTORY = 50
MAX_MESSAGES = 100

AssistantGenerator = Callable[
    [ScenarioDetail, dict[str, Any], str],
    Awaitable[AssistantReply | ColleagueReply],
]
StreamGenerator = Callable[..., AsyncIterator[dict[str, Any]]]


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_utc(timestamp: str) -> datetime:
    normalized = timestamp.replace("Z", "+00:00")
    parsed = datetime.fromisoformat(normalized)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def validate_transition(current_status: str, target_status: SessionStatus) -> None:
    allowed = ALLOWED_TRANSITIONS.get(current_status, set())
    if target_status not in allowed:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Invalid session transition from {current_status} to {target_status}.",
        )


def _extract_initial_files(scenario: ScenarioDetail) -> dict[str, str]:
    raw_files = scenario.initial_codebase.get("files", {})
    if not isinstance(raw_files, dict):
        return {}
    extracted: dict[str, str] = {}
    for path, meta in raw_files.items():
        if isinstance(meta, dict) and isinstance(meta.get("content"), str):
            extracted[path] = meta["content"]
    return extracted


def _make_event(event_type: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "id": str(uuid4()),
        "type": event_type,
        "timestamp": utc_now_iso(),
        "payload": payload or {},
    }


def _compute_runtime_metrics(
    started_at_iso: str,
    scenario: ScenarioDetail,
    now: datetime | None = None,
) -> tuple[int, int, float, list[dict[str, Any]]]:
    current = now or datetime.now(timezone.utc)
    started_at = _parse_utc(started_at_iso)
    elapsed_seconds = max(0, int((current - started_at).total_seconds()))
    sla_remaining = max(0, scenario.sla_seconds - elapsed_seconds)
    burn_cost = round((elapsed_seconds / 60.0) * float(scenario.burn_rate_per_min), 2)

    timeline = scenario.initial_codebase.get("timeline_events", [])
    unlocked: list[dict[str, Any]] = []
    if isinstance(timeline, list):
        for event in timeline:
            if isinstance(event, dict) and int(event.get("at_seconds", 0)) <= elapsed_seconds:
                unlocked.append(event)

    return elapsed_seconds, sla_remaining, burn_cost, unlocked


def _build_session_detail(row: dict[str, Any], scenario: ScenarioDetail) -> SessionDetailResponse:
    elapsed, sla_remaining, burn_cost, unlocked = _compute_runtime_metrics(
        row["started_at"],
        scenario,
    )
    return SessionDetailResponse(
        id=str(row["id"]),
        user_id=str(row["user_id"]),
        scenario_id=str(row["scenario_id"]),
        status=row["status"],
        current_state=row.get("current_state") or {},
        started_at=str(row["started_at"]),
        submitted_at=row.get("submitted_at"),
        evaluated_at=row.get("evaluated_at"),
        elapsed_seconds=elapsed,
        sla_remaining_seconds=sla_remaining,
        burn_cost_accrued=burn_cost,
        unlocked_timeline_events=unlocked,
        scenario=scenario,
    )


def _fetch_owned_session_row(client: Any, user: AuthenticatedUser, session_id: str) -> dict[str, Any]:
    response = (
        client.table("simulation_sessions")
        .select(
            "id, user_id, scenario_id, status, current_state, started_at, submitted_at, evaluated_at"
        )
        .eq("id", session_id)
        .maybe_single()
        .execute()
    )
    row = getattr(response, "data", None)
    if not isinstance(row, dict):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Simulation session not found.",
        )
    if str(row["user_id"]) != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this simulation session.",
        )
    return row


def _persist_session_update(
    client: Any,
    session_id: str,
    user_id: str,
    updates: dict[str, Any],
) -> dict[str, Any]:
    response = (
        client.table("simulation_sessions")
        .update(updates)
        .eq("id", session_id)
        .eq("user_id", user_id)
        .execute()
    )
    data = getattr(response, "data", None)
    if isinstance(data, list) and data:
        return data[0]
    if isinstance(data, dict):
        return data
    raise HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="Failed to persist simulation session update.",
    )


def list_user_sessions(client: Any, user: AuthenticatedUser) -> list[SessionSummaryResponse]:
    response = (
        client.table("simulation_sessions")
        .select("id, user_id, scenario_id, status, started_at, submitted_at, evaluated_at")
        .eq("user_id", user.id)
        .order("started_at", desc=True)
        .execute()
    )
    rows = getattr(response, "data", None) or []
    return [SessionSummaryResponse.model_validate(row) for row in rows]


def create_or_resume_session(
    client: Any,
    user: AuthenticatedUser,
    scenario_id: str,
) -> SessionDetailResponse:
    get_or_create_profile(client, user)
    scenario = get_scenario_by_id(client, scenario_id)
    if scenario.status != "PUBLISHED":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Scenario status is '{scenario.status}'. Only PUBLISHED scenarios passed through audit can be started.",
        )

    existing_res = (
        client.table("simulation_sessions")
        .select(
            "id, user_id, scenario_id, status, current_state, started_at, submitted_at, evaluated_at"
        )
        .eq("user_id", user.id)
        .eq("scenario_id", scenario_id)
        .eq("status", "ACTIVE")
        .maybe_single()
        .execute()
    )
    existing = getattr(existing_res, "data", None)
    if isinstance(existing, dict):
        return _build_session_detail(existing, scenario)

    initial_files = _extract_initial_files(scenario)
    first_file = next(iter(initial_files.keys()), None)
    initial_state = {
        "files": initial_files,
        "active_file": first_file,
        "submitted_files": None,
        "messages": [
            {
                "id": str(uuid4()),
                "sender": "Incident Channel",
                "role": "system",
                "text": f"Incident opened for '{scenario.title}'. Post updates or ask the AI Senior Engineer for guidance.",
                "timestamp": utc_now_iso(),
            }
        ],
        "terminal_history": [],
        "events": [
            _make_event("session_started", {"scenario_id": scenario.id, "track": scenario.track})
        ],
    }

    created_res = (
        client.table("simulation_sessions")
        .insert(
            {
                "user_id": user.id,
                "scenario_id": scenario.id,
                "status": "ACTIVE",
                "current_state": initial_state,
            }
        )
        .execute()
    )
    created_data = getattr(created_res, "data", None)
    row = created_data[0] if isinstance(created_data, list) and created_data else created_data
    if not isinstance(row, dict):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create simulation session.",
        )
    return _build_session_detail(row, scenario)


def get_session_detail(
    client: Any,
    user: AuthenticatedUser,
    session_id: str,
) -> SessionDetailResponse:
    row = _fetch_owned_session_row(client, user, session_id)
    scenario = get_scenario_by_id(client, str(row["scenario_id"]))
    return _build_session_detail(row, scenario)


def _validate_candidate_files(submitted_files: dict[str, str], initial_files: dict[str, str]) -> dict[str, str]:
    allowed_paths = set(initial_files.keys())
    if not allowed_paths:
        return dict(submitted_files)
    unknown = set(submitted_files.keys()) - allowed_paths
    if unknown:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unknown workspace file paths: {', '.join(sorted(unknown))}",
        )
    merged = dict(initial_files)
    merged.update(submitted_files)
    return merged


def save_session_draft(
    client: Any,
    user: AuthenticatedUser,
    session_id: str,
    draft: SaveDraftRequest,
) -> SessionDetailResponse:
    row = _fetch_owned_session_row(client, user, session_id)
    if row["status"] != "ACTIVE":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot modify draft while session status is {row['status']}.",
        )

    scenario = get_scenario_by_id(client, str(row["scenario_id"]))
    initial_files = _extract_initial_files(scenario)
    state = dict(row.get("current_state") or {})
    existing_files = state.get("files") if isinstance(state.get("files"), dict) else initial_files
    merged_files = _validate_candidate_files(draft.files, existing_files)

    state["files"] = merged_files
    if draft.active_file and draft.active_file in merged_files:
        state["active_file"] = draft.active_file

    events = list(state.get("events") or [])
    events.append(_make_event("workspace_saved", {"file_count": len(draft.files)}))
    state["events"] = events[-MAX_EVENTS:]

    updated = _persist_session_update(client, session_id, user.id, {"current_state": state})
    return _build_session_detail(updated, scenario)


def record_session_event(
    client: Any,
    user: AuthenticatedUser,
    session_id: str,
    event_req: RecordEventRequest,
) -> SessionDetailResponse:
    row = _fetch_owned_session_row(client, user, session_id)
    if row["status"] != "ACTIVE":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot record events while session status is {row['status']}.",
        )

    scenario = get_scenario_by_id(client, str(row["scenario_id"]))
    state = dict(row.get("current_state") or {})
    events = list(state.get("events") or [])
    initial_files = _extract_initial_files(scenario)
    current_files = state.get("files") if isinstance(state.get("files"), dict) else initial_files

    if event_req.type == "terminal_command":
        raw_command = str(event_req.payload.get("command") or "")
        _, sla_remaining, burn_cost, _ = _compute_runtime_metrics(row["started_at"], scenario)
        raw_simulated = scenario.initial_codebase.get("simulated_cli")
        simulated_cli = raw_simulated if isinstance(raw_simulated, dict) else None
        result = simulate_terminal_command(
            raw_command,
            files=current_files,
            initial_files=initial_files,
            logs=scenario.initial_logs,
            sla_remaining_seconds=sla_remaining,
            burn_cost_accrued=burn_cost,
            simulated_cli=simulated_cli,
        )
        history = list(state.get("terminal_history") or [])
        if result["output"] == "__CLEAR__":
            history = []
        elif result["command"]:
            history.append(
                {
                    "id": str(uuid4()),
                    "command": result["command"],
                    "output": result["output"],
                    "exit_code": result["exit_code"],
                    "timestamp": utc_now_iso(),
                }
            )
        state["terminal_history"] = history[-MAX_TERMINAL_HISTORY:]
        events.append(
            _make_event(
                "terminal_command_run",
                {"command": result["command"], "exit_code": result["exit_code"]},
            )
        )

    elif event_req.type == "slack_message":
        text = str(event_req.payload.get("text") or "").strip()
        if not text:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Message text must not be empty.",
            )
        if len(text) > 2000:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Message text exceeds 2000 characters.",
            )
        messages = list(state.get("messages") or [])
        messages.append(
            {
                "id": str(uuid4()),
                "sender": user.email or "Candidate",
                "role": "candidate",
                "text": text,
                "timestamp": utc_now_iso(),
            }
        )
        state["messages"] = messages[-MAX_MESSAGES:]
        events.append(_make_event("communication_sent", {"length": len(text)}))

    elif event_req.type == "log_inspected":
        log_filter = str(event_req.payload.get("filter") or "")
        events.append(_make_event("log_inspected", {"filter": log_filter[:100]}))

    elif event_req.type == "artifact_inspected":
        surface = str(event_req.payload.get("surface") or "").strip()[:60]
        detail = str(event_req.payload.get("detail") or "").strip()[:120]
        events.append(_make_event("artifact_inspected", {"surface": surface, "detail": detail}))

    state["events"] = events[-MAX_EVENTS:]
    updated = _persist_session_update(client, session_id, user.id, {"current_state": state})
    return _build_session_detail(updated, scenario)


def get_session_colleagues(
    client: Any,
    user: AuthenticatedUser,
    session_id: str,
) -> ColleagueRosterResponse:
    row = _fetch_owned_session_row(client, user, session_id)
    scenario = get_scenario_by_id(client, str(row["scenario_id"]))
    colleagues = [
        ColleagueInfo.model_validate(item)
        for item in get_colleagues_for_track(scenario.track)
    ]
    return ColleagueRosterResponse(track=scenario.track, colleagues=colleagues)


def _find_replayed_assistant_message(
    messages: list[dict[str, Any]],
    client_message_id: str | None,
) -> dict[str, Any] | None:
    if not client_message_id:
        return None
    for msg in reversed(messages):
        if (
            isinstance(msg, dict)
            and msg.get("role") == "assistant"
            and msg.get("reply_to_client_message_id") == client_message_id
        ):
            return msg
    return None


def _prepare_assistant_turn(
    client: Any,
    user: AuthenticatedUser,
    session_id: str,
    question: str,
    client_message_id: str | None = None,
) -> tuple[
    dict[str, Any],
    ScenarioDetail,
    dict[str, Any],
    str,
    MentionRouteResult,
    dict[str, Any] | None,
]:
    row = _fetch_owned_session_row(client, user, session_id)
    if row["status"] != "ACTIVE":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot ask AI assistant while session status is {row['status']}.",
        )

    cleaned_question = question.strip()
    if not cleaned_question:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Question must not be empty.",
        )

    scenario = get_scenario_by_id(client, str(row["scenario_id"]))
    state = dict(row.get("current_state") or {})
    messages = list(state.get("messages") or [])
    route = route_mention(scenario.track, cleaned_question)
    replayed = _find_replayed_assistant_message(messages, client_message_id)
    return row, scenario, state, cleaned_question, route, replayed


def _persist_assistant_exchange(
    client: Any,
    user: AuthenticatedUser,
    session_id: str,
    scenario: ScenarioDetail,
    state: dict[str, Any],
    cleaned_question: str,
    reply_text: str,
    model: str,
    degraded: bool,
    route: MentionRouteResult,
    client_message_id: str | None = None,
) -> tuple[SessionDetailResponse, dict[str, Any]]:
    # Re-fetch latest state before persisting so concurrent draft edits are preserved.
    latest_row = _fetch_owned_session_row(client, user, session_id)
    if latest_row["status"] != "ACTIVE":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Session became {latest_row['status']} before AI response finished.",
        )

    latest_state = dict(latest_row.get("current_state") or state or {})
    messages = list(latest_state.get("messages") or [])
    events = list(latest_state.get("events") or [])

    replayed = _find_replayed_assistant_message(messages, client_message_id)
    if replayed is not None:
        return _build_session_detail(latest_row, scenario), replayed

    candidate_msg: dict[str, Any] = {
        "id": str(uuid4()),
        "sender": user.email or "Candidate",
        "role": "candidate",
        "text": cleaned_question,
        "target_handle": route.colleague.handle,
        "timestamp": utc_now_iso(),
    }
    if client_message_id:
        candidate_msg["client_message_id"] = client_message_id
    messages.append(candidate_msg)
    events.append(
        _make_event(
            "assistant_asked",
            {
                "length": len(cleaned_question),
                "target_handle": route.colleague.handle,
                "routing_mode": route.routing_mode,
            },
        )
    )

    assistant_msg: dict[str, Any] = {
        "id": str(uuid4()),
        "sender": route.colleague.display_name,
        "role": "assistant",
        "agent_handle": route.colleague.handle,
        "agent_role": route.colleague.role,
        "routing_mode": route.routing_mode,
        "unresolved_mentions": list(route.unresolved_mentions),
        "text": reply_text,
        "model": model,
        "degraded": degraded,
        "timestamp": utc_now_iso(),
    }
    if client_message_id:
        assistant_msg["reply_to_client_message_id"] = client_message_id
    messages.append(assistant_msg)

    events.append(
        _make_event(
            "assistant_replied",
            {
                "agent_handle": route.colleague.handle,
                "routing_mode": route.routing_mode,
                "model": model,
                "degraded": degraded,
            },
        )
    )

    latest_state["messages"] = messages[-MAX_MESSAGES:]
    latest_state["events"] = events[-MAX_EVENTS:]
    updated = _persist_session_update(client, session_id, user.id, {"current_state": latest_state})
    return _build_session_detail(updated, scenario), assistant_msg


def format_sse_event(event_id: int, event_name: str, data: dict[str, Any]) -> str:
    return f"id: {event_id}\nevent: {event_name}\ndata: {json.dumps(data)}\n\n"


async def ask_session_assistant(
    client: Any,
    user: AuthenticatedUser,
    session_id: str,
    question: str,
    client_message_id: str | None = None,
    assistant_fn: AssistantGenerator | None = None,
) -> SessionDetailResponse:
    row, scenario, state, cleaned_question, route, replayed = _prepare_assistant_turn(
        client,
        user,
        session_id,
        question,
        client_message_id=client_message_id,
    )
    if replayed is not None:
        return _build_session_detail(row, scenario)

    if assistant_fn is not None:
        reply = await assistant_fn(scenario, state, cleaned_question)
        reply_route = getattr(reply, "route", route)
    else:
        reply = await generate_colleague_reply(
            scenario,
            state,
            cleaned_question,
            session_id=session_id,
            user_id=user.id,
        )
        reply_route = reply.route

    detail, _ = _persist_assistant_exchange(
        client,
        user,
        session_id,
        scenario,
        state,
        cleaned_question,
        reply.text,
        reply.model,
        reply.degraded,
        reply_route,
        client_message_id=client_message_id,
    )
    return detail


def create_session_assistant_stream(
    client: Any,
    user: AuthenticatedUser,
    session_id: str,
    question: str,
    *,
    client_message_id: str | None = None,
    is_disconnected: Callable[[], Awaitable[bool]] | None = None,
    stream_fn: StreamGenerator = stream_colleague_reply,
) -> AsyncIterator[str]:
    row, scenario, state, cleaned_question, route, replayed = _prepare_assistant_turn(
        client,
        user,
        session_id,
        question,
        client_message_id=client_message_id,
    )

    async def event_generator() -> AsyncIterator[str]:
        seq = 1

        def next_frame(event_name: str, payload: dict[str, Any]) -> str:
            nonlocal seq
            frame = format_sse_event(seq, event_name, payload)
            seq += 1
            return frame

        try:
            if replayed is not None:
                detail = _build_session_detail(row, scenario)
                yield next_frame(
                    "meta",
                    {
                        "agent_handle": replayed.get("agent_handle", route.colleague.handle),
                        "sender": replayed.get("sender", route.colleague.display_name),
                        "role": replayed.get("agent_role", route.colleague.role),
                        "routing_mode": replayed.get("routing_mode", route.routing_mode),
                        "unresolved_mentions": replayed.get(
                            "unresolved_mentions", list(route.unresolved_mentions)
                        ),
                        "model": replayed.get("model", ""),
                        "replayed": True,
                    },
                )
                yield next_frame("delta", {"text": str(replayed.get("text", ""))})
                yield next_frame(
                    "done",
                    {
                        "session": detail.model_dump(mode="json"),
                        "message": replayed,
                        "degraded": bool(replayed.get("degraded", False)),
                        "replayed": True,
                    },
                )
                return

            async for item in stream_fn(
                scenario,
                state,
                cleaned_question,
                session_id=session_id,
                user_id=user.id,
            ):
                if is_disconnected is not None and await is_disconnected():
                    return

                item_type = item.get("type")
                if item_type == "meta":
                    item_route: MentionRouteResult = item["route"]
                    yield next_frame(
                        "meta",
                        {
                            "agent_handle": item_route.colleague.handle,
                            "sender": item_route.colleague.display_name,
                            "role": item_route.colleague.role,
                            "routing_mode": item_route.routing_mode,
                            "unresolved_mentions": list(item_route.unresolved_mentions),
                            "model": str(item.get("model", "")),
                            "replayed": False,
                        },
                    )
                elif item_type == "delta":
                    text_chunk = str(item.get("text", ""))
                    if text_chunk:
                        yield next_frame("delta", {"text": text_chunk})
                elif item_type == "complete":
                    final_route: MentionRouteResult = item["route"]
                    detail, assistant_msg = _persist_assistant_exchange(
                        client,
                        user,
                        session_id,
                        scenario,
                        state,
                        cleaned_question,
                        str(item["text"]),
                        str(item["model"]),
                        bool(item["degraded"]),
                        final_route,
                        client_message_id=client_message_id,
                    )
                    yield next_frame(
                        "done",
                        {
                            "session": detail.model_dump(mode="json"),
                            "message": assistant_msg,
                            "degraded": bool(item["degraded"]),
                            "replayed": False,
                        },
                    )
        except asyncio.CancelledError:
            raise
        except HTTPException as exc:
            yield next_frame("error", {"detail": str(exc.detail), "recoverable": False})
        except Exception:
            yield next_frame(
                "error",
                {
                    "detail": "AI colleague stream interrupted unexpectedly. Please retry.",
                    "recoverable": True,
                },
            )

    return event_generator()


def submit_session(
    client: Any,
    user: AuthenticatedUser,
    session_id: str,
    payload: SubmitSessionRequest,
) -> SessionDetailResponse:
    row = _fetch_owned_session_row(client, user, session_id)
    validate_transition(str(row["status"]), "SUBMITTED")

    scenario = get_scenario_by_id(client, str(row["scenario_id"]))
    initial_files = _extract_initial_files(scenario)
    state = dict(row.get("current_state") or {})
    existing_files = state.get("files") if isinstance(state.get("files"), dict) else initial_files
    submitted_files = _validate_candidate_files(payload.files, existing_files)

    submitted_at = utc_now_iso()
    state["files"] = submitted_files
    state["submitted_files"] = dict(submitted_files)
    events = list(state.get("events") or [])
    events.append(_make_event("work_submitted", {"file_count": len(submitted_files)}))
    state["events"] = events[-MAX_EVENTS:]

    updated = _persist_session_update(
        client,
        session_id,
        user.id,
        {
            "status": "SUBMITTED",
            "submitted_at": submitted_at,
            "current_state": state,
        },
    )
    return _build_session_detail(updated, scenario)


def _fetch_existing_scorecard(client: Any, session_id: str) -> dict[str, Any] | None:
    response = (
        client.table("scorecards")
        .select(
            "id, session_id, user_id, overall_score, dimension_scores, "
            "qualitative_feedback, remediation_resource_ids, created_at"
        )
        .eq("session_id", session_id)
        .maybe_single()
        .execute()
    )
    data = getattr(response, "data", None)
    return data if isinstance(data, dict) else None


def get_session_scorecard(
    client: Any,
    user: AuthenticatedUser,
    session_id: str,
) -> ScorecardResponse:
    row = _fetch_owned_session_row(client, user, session_id)
    scorecard = _fetch_existing_scorecard(client, session_id)
    if not scorecard:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Scorecard not found for this simulation session.",
        )
    state = row.get("current_state") or {}
    return ScorecardResponse(
        id=str(scorecard["id"]),
        session_id=str(scorecard["session_id"]),
        user_id=str(scorecard["user_id"]),
        overall_score=float(scorecard["overall_score"]),
        dimension_scores={k: float(v) for k, v in (scorecard.get("dimension_scores") or {}).items()},
        qualitative_feedback=str(scorecard.get("qualitative_feedback", "")),
        remediation_resource_ids=[str(r) for r in (scorecard.get("remediation_resource_ids") or [])],
        verification=state.get("verification"),
        created_at=str(scorecard["created_at"]),
    )


async def get_session_workflow_status(
    client: Any,
    user: AuthenticatedUser,
    session_id: str,
) -> WorkflowStatusResponse:
    _fetch_owned_session_row(client, user, session_id)
    summary = await get_evaluation_workflow_status(client, session_id)
    return WorkflowStatusResponse.model_validate(summary)


def _select_remediation_resources(
    client: Any,
    track: str,
    dimension_scores: dict[str, float],
) -> list[str]:
    low_dims = {dim for dim, score in dimension_scores.items() if score < SKILL_GAP_THRESHOLD}
    if not low_dims:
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


def _update_user_skill_graph(
    client: Any,
    user_id: str,
    track: str,
    dimension_scores: dict[str, float],
) -> None:
    existing = (
        client.table("user_skill_graph")
        .select("skill_scores, studied_resource_ids")
        .eq("user_id", user_id)
        .eq("track", track)
        .maybe_single()
        .execute()
    )
    row = getattr(existing, "data", None)
    studied_ids = (
        list(row.get("studied_resource_ids") or [])
        if isinstance(row, dict)
        else []
    )
    merged_scores = (
        dict(row.get("skill_scores") or {})
        if isinstance(row, dict)
        else {}
    )
    merged_scores.update(dimension_scores)

    client.table("user_skill_graph").upsert(
        {
            "user_id": user_id,
            "track": track,
            "skill_scores": merged_scores,
            "studied_resource_ids": studied_ids,
        },
        on_conflict="user_id,track",
    ).execute()


async def evaluate_session(
    client: Any,
    user: AuthenticatedUser,
    session_id: str,
    executor: SandboxExecutor | None = None,
) -> ScorecardResponse:
    row = _fetch_owned_session_row(client, user, session_id)
    if row["status"] == "EVALUATED":
        existing = _fetch_existing_scorecard(client, session_id)
        if existing:
            state = row.get("current_state") or {}
            return ScorecardResponse(
                id=str(existing["id"]),
                session_id=str(existing["session_id"]),
                user_id=str(existing["user_id"]),
                overall_score=float(existing["overall_score"]),
                dimension_scores={
                    k: float(v) for k, v in (existing.get("dimension_scores") or {}).items()
                },
                qualitative_feedback=str(existing.get("qualitative_feedback", "")),
                remediation_resource_ids=[
                    str(r) for r in (existing.get("remediation_resource_ids") or [])
                ],
                verification=state.get("verification"),
                created_at=str(existing["created_at"]),
            )

    validate_transition(str(row["status"]), "EVALUATED")

    scenario = get_scenario_by_id(client, str(row["scenario_id"]))
    state = dict(row.get("current_state") or {})
    submitted_files = state.get("submitted_files")
    if not isinstance(submitted_files, dict):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No submitted files found for evaluation.",
        )

    submitted_at = row.get("submitted_at") or utc_now_iso()
    elapsed_seconds, _, _, _ = _compute_runtime_metrics(
        row["started_at"],
        scenario,
        now=_parse_utc(submitted_at),
    )
    events = list(state.get("events") or [])
    messages = list(state.get("messages") or [])

    try:
        workflow_result = await run_evaluation_workflow(
            client,
            session_id=session_id,
            user_id=user.id,
            scenario=scenario,
            submitted_files=submitted_files,
            events=events,
            messages=messages,
            elapsed_seconds=elapsed_seconds,
            executor=executor,
            verifier_fn=verify_submission,
        )
    except SandboxInfraError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc) or "Authoritative execution sandbox is unavailable.",
        ) from exc

    verification_dict = dict(workflow_result["verification"])
    dimension_scores = {
        k: float(v) for k, v in (workflow_result.get("dimension_scores") or {}).items()
    }
    overall_score = float(workflow_result["overall_score"])
    feedback = str(workflow_result["qualitative_feedback"])
    remediation_ids = [str(r) for r in (workflow_result.get("remediation_resource_ids") or [])]

    state["verification"] = verification_dict
    events.append(
        _make_event(
            "verification_completed",
            {
                "status": verification_dict.get("status"),
                "passed_count": verification_dict.get("passed_count"),
                "total_count": verification_dict.get("total_count"),
            },
        )
    )
    events.append(
        _make_event(
            "session_evaluated",
            {
                "overall_score": overall_score,
                "workflow_thread_id": f"eval:{session_id}",
                "feedback_source": workflow_result.get("feedback_source", ""),
            },
        )
    )
    state["events"] = events[-MAX_EVENTS:]

    inserted = (
        client.table("scorecards")
        .insert(
            {
                "session_id": session_id,
                "user_id": user.id,
                "overall_score": overall_score,
                "dimension_scores": dimension_scores,
                "qualitative_feedback": feedback,
                "remediation_resource_ids": remediation_ids,
            }
        )
        .execute()
    )
    inserted_data = getattr(inserted, "data", None)
    scorecard_row = (
        inserted_data[0]
        if isinstance(inserted_data, list) and inserted_data
        else inserted_data
    )
    if not isinstance(scorecard_row, dict):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to persist evaluation scorecard.",
        )

    _update_user_skill_graph(client, user.id, scenario.track, dimension_scores)
    _persist_session_update(
        client,
        session_id,
        user.id,
        {
            "status": "EVALUATED",
            "evaluated_at": utc_now_iso(),
            "current_state": state,
        },
    )

    return ScorecardResponse(
        id=str(scorecard_row["id"]),
        session_id=str(scorecard_row["session_id"]),
        user_id=str(scorecard_row["user_id"]),
        overall_score=float(scorecard_row["overall_score"]),
        dimension_scores={
            k: float(v) for k, v in (scorecard_row.get("dimension_scores") or {}).items()
        },
        qualitative_feedback=str(scorecard_row.get("qualitative_feedback", "")),
        remediation_resource_ids=[
            str(r) for r in (scorecard_row.get("remediation_resource_ids") or [])
        ],
        verification=verification_dict,
        created_at=str(scorecard_row.get("created_at", utc_now_iso())),
    )
