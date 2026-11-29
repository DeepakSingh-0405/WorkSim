from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from fastapi import HTTPException, status

from app.schemas.scenario import ScenarioDetail
from app.schemas.session import (
    ALLOWED_TRANSITIONS,
    RecordEventRequest,
    SaveDraftRequest,
    SessionDetailResponse,
    SessionStatus,
    SessionSummaryResponse,
    SubmitSessionRequest,
)
from app.services.auth import AuthenticatedUser
from app.services.profiles import get_or_create_profile
from app.services.scenarios import get_scenario_by_id
from app.services.terminal_sim import simulate_terminal_command

MAX_EVENTS = 200
MAX_TERMINAL_HISTORY = 50
MAX_MESSAGES = 100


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
                "text": f"Incident opened for '{scenario.title}'. Post updates and findings here.",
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
        result = simulate_terminal_command(
            raw_command,
            files=current_files,
            initial_files=initial_files,
            logs=scenario.initial_logs,
            sla_remaining_seconds=sla_remaining,
            burn_cost_accrued=burn_cost,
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

    state["events"] = events[-MAX_EVENTS:]
    updated = _persist_session_update(client, session_id, user.id, {"current_state": state})
    return _build_session_detail(updated, scenario)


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
