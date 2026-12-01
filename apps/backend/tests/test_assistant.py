from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.db.supabase import get_supabase_client
from app.main import app
from app.schemas.scenario import ScenarioDetail
from app.services import ai_assistant

SCENARIO_ID = "11111111-1111-4111-8111-111111111101"

SEED_SCENARIO = {
    "id": SCENARIO_ID,
    "track": "swe",
    "title": "Checkout Double-Charge Incident",
    "difficulty": "intermediate",
    "summary": "Fix idempotency bug causing duplicate charges.",
    "initial_codebase": {
        "task": {"objective": "Fix idempotency", "acceptance_criteria": ["Charge once"]},
        "files": {
            "src/payment_worker.py": {"language": "python", "content": "def charge():\n    pass\n"},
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


@dataclass
class FakeResponse:
    data: Any


class FakeAuth:
    def get_claims(self, token: str) -> dict[str, Any]:
        if token != "user-a":
            raise ValueError("Invalid token")
        return {"claims": {"sub": "user-a-id", "email": "a@worksim.test"}}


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
            "scenarios": [deepcopy(SEED_SCENARIO)],
            "simulation_sessions": [],
        }

    def table(self, name: str) -> FakeTableQuery:
        return FakeTableQuery(self.db, name)


@pytest.mark.anyio
async def test_assistant_degrades_gracefully_without_key_and_on_provider_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "")
    get_settings.cache_clear()
    scenario = ScenarioDetail.model_validate(SEED_SCENARIO)

    offline_reply = await ai_assistant.generate_assistant_reply(scenario, {}, "Where is the bug?")
    assert offline_reply.degraded is True
    assert "unavailable" in offline_reply.text.lower()

    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    get_settings.cache_clear()

    async def failing_acompletion(**_kwargs: Any) -> Any:
        raise RuntimeError("Rate limit")

    monkeypatch.setattr(ai_assistant.litellm, "acompletion", failing_acompletion)
    error_reply = await ai_assistant.generate_assistant_reply(scenario, {}, "Where is the bug?")
    assert error_reply.degraded is True
    assert "unaffected" in error_reply.text.lower()

    get_settings.cache_clear()


def test_assistant_endpoint_appends_messages_without_mutating_session_status(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakeSupabaseClient()
    app.dependency_overrides[get_supabase_client] = lambda: fake
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    get_settings.cache_clear()

    class FakeMsg:
        content = "Check processed_keys before calling gateway.charge."

    class FakeChoice:
        message = FakeMsg()

    class FakeCompletion:
        choices = [FakeChoice()]

    async def fake_acompletion(**kwargs: Any) -> FakeCompletion:
        assert "Checkout Double-Charge Incident" in kwargs["messages"][1]["content"]
        return FakeCompletion()

    monkeypatch.setattr(ai_assistant.litellm, "acompletion", fake_acompletion)

    try:
        client = TestClient(app)
        headers = {"Authorization": "Bearer user-a"}
        session = client.post("/api/sessions", headers=headers, json={"scenario_id": SCENARIO_ID}).json()
        session_id = session["id"]

        res = client.post(
            f"/api/sessions/{session_id}/assistant",
            headers=headers,
            json={"message": "What should I inspect first?"},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "ACTIVE"
        assert body["current_state"]["messages"][-1]["role"] == "assistant"
        assert "processed_keys" in body["current_state"]["messages"][-1]["text"]
    finally:
        app.dependency_overrides.clear()
        get_settings.cache_clear()
