from typing import Any

from fastapi import APIRouter, Depends

from app.db.supabase import get_supabase_client
from app.schemas.session import (
    AssistantMessageRequest,
    CreateSessionRequest,
    RecordEventRequest,
    SaveDraftRequest,
    ScorecardResponse,
    SessionDetailResponse,
    SessionSummaryResponse,
    SubmitSessionRequest,
)
from app.services.auth import AuthenticatedUser, get_current_user
from app.services.sessions import (
    ask_session_assistant,
    create_or_resume_session,
    evaluate_session,
    get_session_detail,
    get_session_scorecard,
    list_user_sessions,
    record_session_event,
    save_session_draft,
    submit_session,
)

router = APIRouter(prefix="/api/sessions", tags=["sessions"])


@router.get("", response_model=list[SessionSummaryResponse])
async def get_my_sessions(
    user: AuthenticatedUser = Depends(get_current_user),
    client: Any = Depends(get_supabase_client),
) -> list[SessionSummaryResponse]:
    return list_user_sessions(client, user)


@router.post("", response_model=SessionDetailResponse)
async def start_or_resume_session(
    payload: CreateSessionRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    client: Any = Depends(get_supabase_client),
) -> SessionDetailResponse:
    return create_or_resume_session(client, user, payload.scenario_id)


@router.get("/{session_id}", response_model=SessionDetailResponse)
async def read_session(
    session_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    client: Any = Depends(get_supabase_client),
) -> SessionDetailResponse:
    return get_session_detail(client, user, session_id)


@router.put("/{session_id}/draft", response_model=SessionDetailResponse)
async def save_draft(
    session_id: str,
    payload: SaveDraftRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    client: Any = Depends(get_supabase_client),
) -> SessionDetailResponse:
    return save_session_draft(client, user, session_id, payload)


@router.post("/{session_id}/events", response_model=SessionDetailResponse)
async def add_session_event(
    session_id: str,
    payload: RecordEventRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    client: Any = Depends(get_supabase_client),
) -> SessionDetailResponse:
    return record_session_event(client, user, session_id, payload)


@router.post("/{session_id}/assistant", response_model=SessionDetailResponse)
async def ask_assistant(
    session_id: str,
    payload: AssistantMessageRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    client: Any = Depends(get_supabase_client),
) -> SessionDetailResponse:
    return await ask_session_assistant(client, user, session_id, payload.message)


@router.post("/{session_id}/submit", response_model=SessionDetailResponse)
async def submit_work(
    session_id: str,
    payload: SubmitSessionRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    client: Any = Depends(get_supabase_client),
) -> SessionDetailResponse:
    return submit_session(client, user, session_id, payload)


@router.post("/{session_id}/evaluate", response_model=ScorecardResponse)
async def evaluate_work(
    session_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    client: Any = Depends(get_supabase_client),
) -> ScorecardResponse:
    return await evaluate_session(client, user, session_id)


@router.get("/{session_id}/scorecard", response_model=ScorecardResponse)
async def read_scorecard(
    session_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    client: Any = Depends(get_supabase_client),
) -> ScorecardResponse:
    return get_session_scorecard(client, user, session_id)
