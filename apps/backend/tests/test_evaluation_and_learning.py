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
from app.schemas.session import VerificationCheck, VerificationResult
from app.services import sandbox_runner, sessions as session_service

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
            "src/payment_worker.py": {"language": "python", "content": "# buggy\n"},
            "tests/test_payment_worker.py": {"language": "python", "content": "def test_ok(): pass\n"},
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

LEARNING_RESOURCES = [
    {
        "id": "22222222-2222-4222-8222-222222222201",
        "track": "swe",
        "dimension": "Root Cause Debugging",
        "topic": "Tracing",
        "title": "OpenTelemetry Primer",
        "source_url": "https://opentelemetry.io/docs/concepts/observability-primer/",
        "difficulty": "beginner",
        "estimated_reading_minutes": 12,
        "summary": "Distributed tracing overview",
        "snippet": "Correlate request IDs",
        "takeaways": ["Trace retries"],
        "is_canonical": True,
    },
    {
        "id": "22222222-2222-4222-8222-222222222204",
        "track": "swe",
        "dimension": "Stakeholder Communication",
        "topic": "Incident Comms",
        "title": "Incident Communication Handbook",
        "source_url": "https://www.atlassian.com/incident-management/incident-communication",
        "difficulty": "beginner",
        "estimated_reading_minutes": 10,
        "summary": "How to update stakeholders",
        "snippet": "Share blast radius and ETA",
        "takeaways": ["Communicate impact"],
        "is_canonical": True,
    },
]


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
        self._on_conflict: str = "id"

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
        self._on_conflict = on_conflict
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
            keys = [k.strip() for k in self._on_conflict.split(",")]
            for r in rows:
                if all(r.get(k) == self._payload.get(k) for k in keys):
                    r.update(deepcopy(self._payload))
                    return FakeResponse([deepcopy(r)])
            row = {"id": str(uuid4()), **deepcopy(self._payload)}
            rows.append(row)
            return FakeResponse([deepcopy(row)])

        if self._op == "insert":
            now_iso = datetime.now(timezone.utc).isoformat()
            row = {
                "id": str(uuid4()),
                "created_at": now_iso,
                "started_at": now_iso,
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
        self.db: dict[str, list[dict[str, Any]]] = {
            "profiles": [],
            "scenarios": [deepcopy(SEED_SCENARIO)],
            "simulation_sessions": [],
            "scorecards": [],
            "learning_resources": deepcopy(LEARNING_RESOURCES),
            "user_skill_graph": [],
        }

    def table(self, name: str) -> FakeTableQuery:
        return FakeTableQuery(self.db, name)


def test_parse_verification_output_treats_malformed_as_failure() -> None:
    malformed = sandbox_runner.parse_verification_output("__WORKSIM_JSON__not-json", "", 0)
    assert malformed.status == "FAILED"
    assert malformed.passed is False

    missing = sandbox_runner.parse_verification_output("hello", "boom", 1)
    assert missing.status == "FAILED"
    assert missing.passed is False


def test_evaluate_passing_and_failing_submissions_and_learning_hub(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "")
    get_settings.cache_clear()

    fake = FakeSupabaseClient()
    app.dependency_overrides[get_supabase_client] = lambda: fake

    async def passing_sandbox(_files: dict[str, str]) -> VerificationResult:
        return VerificationResult(
            status="PASSED",
            passed=True,
            passed_count=4,
            total_count=4,
            checks=[
                VerificationCheck(name="test_single_charge_succeeds", passed=True),
                VerificationCheck(name="test_retry_same_idempotency_key_charges_once", passed=True),
                VerificationCheck(name="test_different_idempotency_keys_charge_separately", passed=True),
                VerificationCheck(name="test_returns_original_result_on_duplicate", passed=True),
            ],
        )

    monkeypatch.setattr(session_service, "verify_submission", lambda sc, files, executor=None: passing_sandbox(files))

    try:
        client = TestClient(app)
        headers = {"Authorization": "Bearer user-a"}

        session = client.post("/api/sessions", headers=headers, json={"scenario_id": SCENARIO_ID}).json()
        sid = session["id"]

        # Record log inspection + slack update so evidence exists
        client.post(f"/api/sessions/{sid}/events", headers=headers, json={"type": "log_inspected", "payload": {"filter": "ERROR"}})
        client.post(
            f"/api/sessions/{sid}/events",
            headers=headers,
            json={"type": "slack_message", "payload": {"text": "Root cause is missing idempotency key check; mitigation deployed."}},
        )

        # Evaluate before submit must fail (409)
        early_eval = client.post(f"/api/sessions/{sid}/evaluate", headers=headers)
        assert early_eval.status_code == 409

        # Submit fixed file
        sub = client.post(
            f"/api/sessions/{sid}/submit",
            headers=headers,
            json={"files": {"src/payment_worker.py": "# fixed\n", "tests/test_payment_worker.py": "def test_ok(): pass\n"}},
        )
        assert sub.status_code == 200

        # Evaluate
        eval_res = client.post(f"/api/sessions/{sid}/evaluate", headers=headers)
        assert eval_res.status_code == 200
        sc = eval_res.json()
        assert sc["overall_score"] >= 85.0
        assert sc["dimension_scores"]["Root Cause Debugging"] == 100.0
        assert sc["verification"]["passed"] is True

        # Idempotent re-evaluate returns same single scorecard
        eval_again = client.post(f"/api/sessions/{sid}/evaluate", headers=headers)
        assert eval_again.status_code == 200
        assert eval_again.json()["id"] == sc["id"]
        assert len(fake.db["scorecards"]) == 1

        # Read persisted scorecard
        read_sc = client.get(f"/api/sessions/{sid}/scorecard", headers=headers)
        assert read_sc.status_code == 200
        assert read_sc.json()["id"] == sc["id"]

        # Learning Hub shows SWE resources and persists studied flag
        hub = client.get("/api/learn/swe", headers=headers)
        assert hub.status_code == 200
        assert len(hub.json()["resources"]) == 2

        marked = client.post(
            "/api/learn/swe/studied",
            headers=headers,
            json={"resource_id": "22222222-2222-4222-8222-222222222201", "studied": True},
        )
        assert marked.status_code == 200
        assert "22222222-2222-4222-8222-222222222201" in marked.json()["studied_resource_ids"]
    finally:
        app.dependency_overrides.clear()
        get_settings.cache_clear()


def test_failing_submission_and_infra_error_rules(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "")
    get_settings.cache_clear()

    fake = FakeSupabaseClient()
    app.dependency_overrides[get_supabase_client] = lambda: fake

    async def infra_error_sandbox(_sc: Any, _files: dict[str, str], executor: Any = None) -> VerificationResult:
        return VerificationResult(status="INFRA_ERROR", passed=False, stderr="Sandbox unavailable")

    async def failing_sandbox(_sc: Any, _files: dict[str, str], executor: Any = None) -> VerificationResult:
        return VerificationResult(
            status="FAILED",
            passed=False,
            passed_count=1,
            total_count=4,
            checks=[VerificationCheck(name="test_single_charge_succeeds", passed=True)],
        )

    try:
        client = TestClient(app)
        headers = {"Authorization": "Bearer user-a"}
        session = client.post("/api/sessions", headers=headers, json={"scenario_id": SCENARIO_ID}).json()
        sid = session["id"]
        client.post(f"/api/sessions/{sid}/submit", headers=headers, json={"files": {"src/payment_worker.py": "# buggy\n"}})

        # Sandbox infra failure returns 503 and preserves SUBMITTED status
        monkeypatch.setattr(session_service, "verify_submission", infra_error_sandbox)
        infra_res = client.post(f"/api/sessions/{sid}/evaluate", headers=headers)
        assert infra_res.status_code == 503
        assert fake.db["simulation_sessions"][0]["status"] == "SUBMITTED"

        # Failing submission with missing comms/events yields low score, NOT full credit
        monkeypatch.setattr(session_service, "verify_submission", failing_sandbox)
        fail_res = client.post(f"/api/sessions/{sid}/evaluate", headers=headers)
        assert fail_res.status_code == 200
        sc = fail_res.json()
        assert sc["overall_score"] < 30.0
        assert sc["dimension_scores"]["Stakeholder Communication"] == 0.0
    finally:
        app.dependency_overrides.clear()
        get_settings.cache_clear()
