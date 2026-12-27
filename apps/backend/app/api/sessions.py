from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from app.db.supabase import get_supabase_client
from app.schemas.session import (
    AssistantMessageRequest,
    ColleagueRosterResponse,
    CreateSessionRequest,
    RecordEventRequest,
    SaveDraftRequest,
    ScorecardResponse,
    SessionDetailResponse,
    SessionSummaryResponse,
    SubmitSessionRequest,
    WorkflowStatusResponse,
)
from app.services.auth import AuthenticatedUser, get_current_user
from app.services.sessions import (
    ask_session_assistant,
    create_or_resume_session,
    create_session_assistant_stream,
    evaluate_session,
    get_session_colleagues,
    get_session_detail,
    get_session_scorecard,
    get_session_workflow_status,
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


@router.get("/{session_id}/colleagues", response_model=ColleagueRosterResponse)
def list_session_colleagues(
    session_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    client: Any = Depends(get_supabase_client),
) -> ColleagueRosterResponse:
    return get_session_colleagues(client, user, session_id)


@router.post("/{session_id}/assistant", response_model=SessionDetailResponse)
async def ask_assistant(
    session_id: str,
    payload: AssistantMessageRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    client: Any = Depends(get_supabase_client),
) -> SessionDetailResponse:
    return await ask_session_assistant(
        client,
        user,
        session_id,
        payload.message,
        client_message_id=payload.client_message_id,
    )


@router.post("/{session_id}/assistant/stream")
async def stream_assistant(
    session_id: str,
    payload: AssistantMessageRequest,
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    client: Any = Depends(get_supabase_client),
) -> StreamingResponse:
    stream = create_session_assistant_stream(
        client,
        user,
        session_id,
        payload.message,
        client_message_id=payload.client_message_id,
        is_disconnected=request.is_disconnected,
    )
    return StreamingResponse(
        stream,
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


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


@router.get("/{session_id}/workflow", response_model=WorkflowStatusResponse)
async def read_session_workflow_status(
    session_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    client: Any = Depends(get_supabase_client),
) -> WorkflowStatusResponse:
    return await get_session_workflow_status(client, user, session_id)
