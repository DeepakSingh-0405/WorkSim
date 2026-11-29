from dataclasses import dataclass
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.db.supabase import get_supabase_client
from app.main import app
from app.services.scenarios import validate_scenario_payload

SEED_SCENARIO = {
    "id": "11111111-1111-4111-8111-111111111101",
    "track": "swe",
    "title": "Checkout Double-Charge Incident",
    "difficulty": "intermediate",
    "summary": "Customers report duplicate charges during payment gateway retries.",
    "initial_codebase": {
        "files": {
            "src/payment_worker.py": {
                "language": "python",
                "content": "print('worker')",
            }
        }
    },
    "initial_logs": [
        {
            "id": "log-1",
            "timestamp": "2026-11-29T10:01:12Z",
            "level": "ERROR",
            "service": "billing-audit",
            "message": "Duplicate charge",
        }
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
        if token != "valid-token":
            raise ValueError("Invalid token")
        return {"claims": {"sub": "user-123", "email": "dev@worksim.test"}}


class FakeScenariosQuery:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._rows = rows
        self._track: str | None = None
        self._id: str | None = None
        self._single = False

    def select(self, _columns: str) -> "FakeScenariosQuery":
        return self

    def eq(self, col: str, value: str) -> "FakeScenariosQuery":
        if col == "track":
            self._track = value
        elif col == "id":
            self._id = value
        return self

    def order(self, _col: str) -> "FakeScenariosQuery":
        return self

    def maybe_single(self) -> "FakeScenariosQuery":
        self._single = True
        return self

    def execute(self) -> FakeResponse:
        filtered = self._rows
        if self._track is not None:
            filtered = [r for r in filtered if r["track"] == self._track]
        if self._id is not None:
            filtered = [r for r in filtered if r["id"] == self._id]
        if self._single:
            return FakeResponse(filtered[0] if filtered else None)
        return FakeResponse(filtered)


class FakeSupabaseClient:
    def __init__(self) -> None:
        self.auth = FakeAuth()
        self.scenarios = [SEED_SCENARIO]

    def table(self, name: str) -> FakeScenariosQuery:
        assert name == "scenarios"
        return FakeScenariosQuery(self.scenarios)


def test_scenario_config_validation_rejects_bad_weights_and_track() -> None:
    validated = validate_scenario_payload(SEED_SCENARIO)
    assert validated.track == "swe"

    bad_weights = {**SEED_SCENARIO, "rubric_weights": {"A": 50, "B": 40}}
    with pytest.raises(ValidationError):
        validate_scenario_payload(bad_weights)

    bad_track = {**SEED_SCENARIO, "track": "unknown"}
    with pytest.raises(ValidationError):
        validate_scenario_payload(bad_track)

    bad_diff = {**SEED_SCENARIO, "difficulty": "impossible"}
    with pytest.raises(ValidationError):
        validate_scenario_payload(bad_diff)


def test_scenarios_endpoints_list_and_detail() -> None:
    fake = FakeSupabaseClient()
    app.dependency_overrides[get_supabase_client] = lambda: fake
    try:
        client = TestClient(app)
        headers = {"Authorization": "Bearer valid-token"}

        res_list = client.get("/api/scenarios?track=swe", headers=headers)
        assert res_list.status_code == 200
        items = res_list.json()
        assert len(items) == 1
        assert items[0]["title"] == "Checkout Double-Charge Incident"

        res_bad_track = client.get("/api/scenarios?track=invalid", headers=headers)
        assert res_bad_track.status_code == 422

        res_detail = client.get(f"/api/scenarios/{SEED_SCENARIO['id']}", headers=headers)
        assert res_detail.status_code == 200
        assert "src/payment_worker.py" in res_detail.json()["initial_codebase"]["files"]

        res_missing = client.get("/api/scenarios/nonexistent", headers=headers)
        assert res_missing.status_code == 404
    finally:
        app.dependency_overrides.clear()
