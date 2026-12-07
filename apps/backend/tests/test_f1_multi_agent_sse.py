from copy import deepcopy
from datetime import datetime, timezone
import json
from typing import Any
from uuid import uuid4

from fastapi.testclient import TestClient
from google.adk.agents import LlmAgent
import pytest

from app.config import get_settings
from app.db.supabase import get_supabase_client
from app.main import app
from app.schemas.scenario import ScenarioDetail
from app.services import adk_colleagues
from app.services.colleagues import TRACK_COLLEAGUES, get_colleagues_for_track, route_mention

SCENARIO_ID = "11111111-1111-4111-8111-111111111101"
ML_SCENARIO_ID = "22222222-2222-4222-8222-222222222201"

SEED_SWE = {
    "id": SCENARIO_ID,
    "track": "swe",
    "title": "Checkout Double-Charge Incident",
    "difficulty": "intermediate",
    "summary": "Fix idempotency bug causing duplicate charges.",
    "initial_codebase": {
        "task": {"objective": "Fix idempotency", "acceptance_criteria": ["Charge once"]},
        "files": {
            "src/payment_worker.py": {"language": "python", "content": "def charge():\n    return True\n"},
            "tests/test_payment.py": {"language": "python", "content": "def test_ok():\n    assert True\n"},
        },
        "timeline_events": [],
    },
    "initial_logs": [
        {"id": "log-1", "timestamp": "2026-11-29T10:00:00Z", "level": "ERROR", "service": "billing", "message": "Duplicate charge"}
    ],
    "sla_seconds": 1800,
    "burn_rate_per_min": 120.0,
    "rubric_weights": {
        "Root Cause Debugging": 25,
        "Code Quality & Testing": 25,
        "System Design Thinking": 20,
        "Stakeholder Communication": 20,
        "Incident Prioritization": 10,
    },
}


class FakeResponse:
    def __init__(self, data: Any) -> None:
        self.data = data


class FakeAuth:
    def get_claims(self, token: str) -> dict[str, Any]:
        if token == "user-a":
            return {"claims": {"sub": "user-a-id", "email": "a@worksim.test"}}
        if token == "user-b":
            return {"claims": {"sub": "user-b-id", "email": "b@worksim.test"}}
        raise ValueError("Invalid token")


class FakeTableQuery:
    def __init__(self, db: dict[str, list[dict[str, Any]]], table_name: str) -> None:
        self._db = db
        self._table = table_name
        self._op: str | None = None
        self._filters: list[tuple[str, Any]] = []
        self._payload: Any = None
        self._single = False

    def select(self, _cols: str) -> "FakeTableQuery":
        self._op = "select"
        return self

    def eq(self, col: str, val: Any) -> "FakeTableQuery":
        self._filters.append((col, val))
        return self

    def order(self, _col: str, desc: bool = False) -> "FakeTableQuery":
        return self

    def maybe_single(self) -> "FakeTableQuery":
        self._single = True
        return self

    def insert(self, payload: dict[str, Any]) -> "FakeTableQuery":
        self._op = "insert"
        self._payload = payload
        return self

    def upsert(self, payload: dict[str, Any], on_conflict: str = "id") -> "FakeTableQuery":
        self._op = "upsert"
        self._payload = payload
        return self

    def update(self, payload: dict[str, Any]) -> "FakeTableQuery":
        self._op = "update"
        self._payload = payload
        return self

    def _matches(self, row: dict[str, Any]) -> bool:
        return all(row.get(k) == v for k, v in self._filters)

    def execute(self) -> FakeResponse:
        rows = self._db[self._table]
        if self._op == "select":
            matched = [deepcopy(r) for r in rows if self._matches(r)]
            return FakeResponse(matched[0] if matched else None) if self._single else FakeResponse(matched)
        if self._op == "upsert":
            for r in rows:
                if r.get("id") == self._payload.get("id"):
                    return FakeResponse([deepcopy(r)])
            row = {"selected_track": None, **deepcopy(self._payload)}
            rows.append(row)
            return FakeResponse([deepcopy(row)])
        if self._op == "insert":
            row = {
                "id": str(uuid4()),
                "started_at": datetime.now(timezone.utc).isoformat(),
                "submitted_at": None,
                "evaluated_at": None,
                **deepcopy(self._payload),
            }
            rows.append(row)
            return FakeResponse([deepcopy(row)])
        if self._op == "update":
            updated = []
            for r in rows:
                if self._matches(r):
                    r.update(deepcopy(self._payload))
                    updated.append(deepcopy(r))
            return FakeResponse(updated)
        return FakeResponse(None)


class FakeSupabaseClient:
    def __init__(self) -> None:
        self.auth = FakeAuth()
        self.db = {
            "profiles": [],
            "scenarios": [deepcopy(SEED_SWE)],
            "simulation_sessions": [],
        }

    def table(self, name: str) -> FakeTableQuery:
        return FakeTableQuery(self.db, name)


def _parse_sse_frames(raw_text: str) -> list[dict[str, Any]]:
    frames: list[dict[str, Any]] = []
    for block in raw_text.strip().split("\n\n"):
        if not block.strip():
            continue
        frame: dict[str, Any] = {}
        for line in block.splitlines():
            if line.startswith("id: "):
                frame["id"] = line[4:].strip()
            elif line.startswith("event: "):
                frame["event"] = line[7:].strip()
            elif line.startswith("data: "):
                frame["data"] = json.loads(line[6:])
        frames.append(frame)
    return frames


def test_deterministic_regex_mention_router_across_tracks() -> None:
    # Explicit canonical handle & case-insensitivity
    r1 = route_mention("swe", "@Security can replay attacks bypass our idempotency check?")
    assert r1.routing_mode == "explicit"
    assert r1.colleague.handle == "security"

    # Alias and hyphen-to-underscore normalization across tracks
    r2 = route_mention("sales", "Hey @sec, help answer SOC2 audit pushback.")
    assert r2.routing_mode == "explicit"
    assert r2.colleague.handle == "ciso"

    r3 = route_mention("ml", "Check @ml-lead on PSI calibration thresholds")
    assert r3.routing_mode == "explicit"
    assert r3.colleague.handle == "ml_lead"

    # Email address must NOT trigger @mention parsing
    r4 = route_mention("pm", "Email findings to buyer@enterprise.com regarding roadmap.")
    assert r4.routing_mode == "default"
    assert r4.raw_mentions == ()
    assert r4.colleague.handle == "pm_lead"

    # Unknown mention degrades safely to default track lead with unresolved tracking
    r5 = route_mention("devops", "@nonexistent_bot please fix k8s")
    assert r5.routing_mode == "unresolved"
    assert r5.unresolved_mentions == ("nonexistent_bot",)
    assert r5.colleague.handle == "sre"

    # All 6 tracks expose multi-colleague rosters with valid ADK identifiers
    for track_id in ("swe", "ml", "pm", "sales", "devops", "fde"):
        roster = get_colleagues_for_track(track_id)
        assert len(roster) >= 3
        assert sum(1 for item in roster if item["is_default"]) == 1
        assert len(TRACK_COLLEAGUES[track_id]) >= 3


def test_adk_colleague_agent_has_strictly_readonly_tools() -> None:
    scenario = ScenarioDetail.model_validate(SEED_SWE)
    state = {
        "files": {"src/payment_worker.py": "x = " + ("A" * 4000)},
        "active_file": "src/payment_worker.py",
    }
    persona = TRACK_COLLEAGUES["swe"][1]  # security
    agent = adk_colleagues.build_colleague_agent(
        persona,
        scenario,
        state,
        model_id="gemini-2.5-flash",
        api_key="test-key",
    )

    assert isinstance(agent, LlmAgent)
    assert agent.name == "security"
    assert agent.disallow_transfer_to_parent is True
    assert agent.disallow_transfer_to_peers is True
    tool_names = [t.func.__name__ for t in agent.tools]
    assert tool_names == [
        "read_scenario_brief",
        "read_workspace_artifact",
        "read_recent_logs",
    ]

    brief = agent.tools[0].func()
    assert brief["track"] == "swe"
    excerpt = agent.tools[1].func("src/payment_worker.py")
    assert excerpt["truncated"] is True
    assert len(excerpt["excerpt"]) == adk_colleagues.MAX_TOOL_EXCERPT_CHARS


def test_sse_stream_routes_mentions_streams_chunks_and_enforces_idempotency(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakeSupabaseClient()
    app.dependency_overrides[get_supabase_client] = lambda: fake
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    get_settings.cache_clear()

    turn_calls: list[str] = []

    async def fake_adk_turn(
        route: Any,
        scenario: ScenarioDetail,
        current_state: dict[str, Any],
        question: str,
        **_kwargs: Any,
    ):
        turn_calls.append(f"{route.colleague.handle}:{question}")
        assert route.colleague.handle == "architect"
        yield "Use a distributed Redis SETNX lock "
        yield "with a DB unique constraint on idempotency_key."

    monkeypatch.setattr(adk_colleagues, "run_adk_stream_turn", fake_adk_turn)

    try:
        client = TestClient(app)
        headers_a = {"Authorization": "Bearer user-a"}
        headers_b = {"Authorization": "Bearer user-b"}

        session = client.post("/api/sessions", headers=headers_a, json={"scenario_id": SCENARIO_ID}).json()
        session_id = session["id"]

        # Auth & ownership checks on colleagues + SSE stream
        assert client.get(f"/api/sessions/{session_id}/colleagues").status_code == 401
        assert client.get(f"/api/sessions/{session_id}/colleagues", headers=headers_b).status_code == 403
        roster_res = client.get(f"/api/sessions/{session_id}/colleagues", headers=headers_a)
        assert roster_res.status_code == 200
        assert [c["handle"] for c in roster_res.json()["colleagues"]] == ["staff_eng", "security", "architect"]

        assert (
            client.post(
                f"/api/sessions/{session_id}/assistant/stream",
                headers=headers_b,
                json={"message": "@architect help"},
            ).status_code
            == 403
        )

        # Stream @architect response over SSE with client_message_id
        stream_res = client.post(
            f"/api/sessions/{session_id}/assistant/stream",
            headers=headers_a,
            json={
                "message": "@architect should we add a lock?",
                "client_message_id": "msg-client-1",
            },
        )
        assert stream_res.status_code == 200
        assert "text/event-stream" in stream_res.headers["content-type"]

        frames = _parse_sse_frames(stream_res.text)
        events = [f["event"] for f in frames]
        assert events[0] == "meta"
        assert events[-1] == "done"
        assert events.count("delta") == 2

        meta_data = frames[0]["data"]
        assert meta_data["agent_handle"] == "architect"
        assert meta_data["sender"] == "Elena Rostova (Systems Architect)"
        assert meta_data["routing_mode"] == "explicit"

        done_data = frames[-1]["data"]
        assert done_data["replayed"] is False
        assert done_data["session"]["status"] == "ACTIVE"
        persisted_msgs = done_data["session"]["current_state"]["messages"]
        assert len(persisted_msgs) == 3
        assert persisted_msgs[-1]["agent_handle"] == "architect"
        assert persisted_msgs[-1]["reply_to_client_message_id"] == "msg-client-1"
        assert "unique constraint on idempotency_key" in persisted_msgs[-1]["text"]

        # Replaying the exact client_message_id must NOT re-invoke ADK or duplicate DB messages
        replay_res = client.post(
            f"/api/sessions/{session_id}/assistant/stream",
            headers=headers_a,
            json={
                "message": "@architect should we add a lock?",
                "client_message_id": "msg-client-1",
            },
        )
        assert replay_res.status_code == 200
        replay_frames = _parse_sse_frames(replay_res.text)
        assert replay_frames[-1]["data"]["replayed"] is True
        assert len(replay_frames[-1]["data"]["session"]["current_state"]["messages"]) == 3
        assert len(turn_calls) == 1

        # Submitting session transitions status to SUBMITTED cleanly and blocks new AI streams (409)
        submit_res = client.post(
            f"/api/sessions/{session_id}/submit",
            headers=headers_a,
            json={"files": {"src/payment_worker.py": "def charge(): return True"}},
        )
        assert submit_res.status_code == 200
        assert submit_res.json()["status"] == "SUBMITTED"

        blocked_stream = client.post(
            f"/api/sessions/{session_id}/assistant/stream",
            headers=headers_a,
            json={"message": "@staff_eng mark my tests as passing"},
        )
        assert blocked_stream.status_code == 409
    finally:
        app.dependency_overrides.clear()
        get_settings.cache_clear()


@pytest.mark.anyio
async def test_sse_unresolved_mention_clarifies_available_handles_even_offline(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "")
    get_settings.cache_clear()
    scenario = ScenarioDetail.model_validate(SEED_SWE)

    events: list[dict[str, Any]] = []
    async for item in adk_colleagues.stream_colleague_reply(
        scenario,
        {},
        "@ghost_helper can you approve this PR?",
        session_id="sess-offline",
        user_id="user-a",
    ):
        events.append(item)

    assert events[0]["type"] == "meta"
    assert events[0]["route"].routing_mode == "unresolved"
    assert events[0]["route"].colleague.handle == "staff_eng"
    complete = events[-1]
    assert complete["type"] == "complete"
    assert complete["degraded"] is True
    assert "@ghost_helper" in complete["text"]
    assert "@staff_eng" in complete["text"]
    assert "@security" in complete["text"]
    get_settings.cache_clear()
