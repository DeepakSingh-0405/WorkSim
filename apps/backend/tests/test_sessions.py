from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from fastapi.testclient import TestClient

from app.db.supabase import get_supabase_client
from app.main import app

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
            "README.md": {"language": "markdown", "content": "# Brief\n"},
        },
        "timeline_events": [
            {"id": "evt-0", "at_seconds": 0, "severity": "warning", "title": "Alert", "detail": "Started"},
            {"id": "evt-120", "at_seconds": 120, "severity": "critical", "title": "Escalation", "detail": "2m"},
        ],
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
            if self._single:
                return FakeResponse(matched[0] if matched else None)
            return FakeResponse(matched)

        if self._op == "upsert":
            for r in rows:
                if r.get("id") == self._payload["id"]:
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
            updated: list[dict[str, Any]] = []
            for r in rows:
                if self._matches(r):
                    r.update(deepcopy(self._payload))
                    updated.append(deepcopy(r))
            return FakeResponse(updated)

        return FakeResponse(None)


class FakeSupabaseClient:
    def __init__(self) -> None:
        self.auth = FakeAuth()
        self.db: dict[str, list[dict[str, Any]]] = {
            "profiles": [],
            "scenarios": [deepcopy(SEED_SCENARIO)],
            "simulation_sessions": [],
        }

    def table(self, name: str) -> FakeTableQuery:
        return FakeTableQuery(self.db, name)


def test_session_lifecycle_ownership_events_and_sla() -> None:
    fake = FakeSupabaseClient()
    app.dependency_overrides[get_supabase_client] = lambda: fake
    try:
        client = TestClient(app)
        headers_a = {"Authorization": "Bearer user-a"}
        headers_b = {"Authorization": "Bearer user-b"}

        # Start session
        created = client.post("/api/sessions", headers=headers_a, json={"scenario_id": SCENARIO_ID})
        assert created.status_code == 200
        session = created.json()
        session_id = session["id"]
        assert session["status"] == "ACTIVE"
        assert session["sla_remaining_seconds"] <= 1800
        assert len(session["unlocked_timeline_events"]) == 1

        # Resuming same ACTIVE scenario returns the same session ID
        resumed = client.post("/api/sessions", headers=headers_a, json={"scenario_id": SCENARIO_ID})
        assert resumed.status_code == 200
        assert resumed.json()["id"] == session_id

        # Ownership enforcement: user B cannot access or mutate user A's session
        forbidden = client.get(f"/api/sessions/{session_id}", headers=headers_b)
        assert forbidden.status_code == 403

        # Backdate started_at by 150s to verify server-owned SLA, burn rate, and timeline unlock
        fake.db["simulation_sessions"][0]["started_at"] = (
            datetime.now(timezone.utc) - timedelta(seconds=150)
        ).isoformat()
        refreshed = client.get(f"/api/sessions/{session_id}", headers=headers_a)
        assert refreshed.status_code == 200
        ref_data = refreshed.json()
        assert ref_data["elapsed_seconds"] >= 150
        assert ref_data["sla_remaining_seconds"] <= 1650
        assert ref_data["burn_cost_accrued"] >= 300.0
        assert len(ref_data["unlocked_timeline_events"]) == 2

        # Draft save & simulated terminal & slack message events
        draft = client.put(
            f"/api/sessions/{session_id}/draft",
            headers=headers_a,
            json={
                "files": {"src/payment_worker.py": "def charge():\n    return 'fixed'\n"},
                "active_file": "src/payment_worker.py",
            },
        )
        assert draft.status_code == 200

        term = client.post(
            f"/api/sessions/{session_id}/events",
            headers=headers_a,
            json={"type": "terminal_command", "payload": {"command": "diff"}},
        )
        assert term.status_code == 200
        assert "+    return 'fixed'" in term.json()["current_state"]["terminal_history"][-1]["output"]

        slack = client.post(
            f"/api/sessions/{session_id}/events",
            headers=headers_a,
            json={"type": "slack_message", "payload": {"text": "Root cause isolated to missing key check."}},
        )
        assert slack.status_code == 200
        assert len(slack.json()["current_state"]["messages"]) == 2

        # Submit transitions ACTIVE -> SUBMITTED and locks further edits
        submitted = client.post(
            f"/api/sessions/{session_id}/submit",
            headers=headers_a,
            json={"files": {"src/payment_worker.py": "def charge():\n    return 'fixed'\n"}},
        )
        assert submitted.status_code == 200
        sub_data = submitted.json()
        assert sub_data["status"] == "SUBMITTED"
        assert sub_data["submitted_at"] is not None
        assert sub_data["current_state"]["submitted_files"]["src/payment_worker.py"] == "def charge():\n    return 'fixed'\n"

        # Repeated submit is rejected (invalid transition SUBMITTED -> SUBMITTED)
        resubmit = client.post(
            f"/api/sessions/{session_id}/submit",
            headers=headers_a,
            json={"files": {"src/payment_worker.py": "x"}},
        )
        assert resubmit.status_code == 409

        # Draft edits after submission are rejected
        late_draft = client.put(
            f"/api/sessions/{session_id}/draft",
            headers=headers_a,
            json={"files": {"src/payment_worker.py": "x"}},
        )
        assert late_draft.status_code == 409
    finally:
        app.dependency_overrides.clear()
