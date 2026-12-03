import json
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

import pytest

from app.schemas.scenario import ScenarioDetail
from app.schemas.session import RecordEventRequest, SubmitSessionRequest
from app.services import ai_assistant, learning, sandbox_runner, sessions as session_service
from app.services.auth import AuthenticatedUser

ML_SCENARIO_ID = "11111111-1111-4111-8111-111111111201"

ML_SCENARIO = {
    "id": ML_SCENARIO_ID,
    "track": "ml",
    "title": "Credit Risk Fraud Model Drift Incident",
    "difficulty": "intermediate",
    "summary": "Diagnose covariate shift and deploy calibrated XGBoost safely.",
    "initial_codebase": {
        "task": {
            "channel": "#ml-fraud-ops",
            "objective": "Mitigate covariate shift and calibrate fraud scorer.",
            "acceptance_criteria": ["Select calibrated model", "Use temporal split"],
        },
        "drift_metrics": {
            "evaluation_window": "Last 24h vs Q3",
            "features": [{"feature": "device_age_days", "psi": 0.48, "ks": 0.41, "status": "CRITICAL"}],
        },
        "candidate_models": [
            {"id": "xgb-calibrated-isotonic", "pr_auc": 0.89, "brier_score": 0.06, "p99_latency_ms": 14}
        ],
        "files": {
            "experiment_plan.json": {
                "language": "json",
                "content": json.dumps(
                    {
                        "selected_model": "fraud-scorer-v2-baseline",
                        "calibration_method": "none",
                        "decision_threshold": 0.85,
                        "validation_split": "random_shuffle",
                        "primary_metric": "accuracy",
                        "hypothesis": "",
                    }
                ),
            },
            "production_readiness.json": {
                "language": "json",
                "content": json.dumps(
                    {
                        "rollout_mode": "full_cutover",
                        "canary_percent": 100,
                        "rollback_psi_threshold": 0.8,
                        "max_p99_latency_ms": 100,
                        "shadow_logging": False,
                    }
                ),
            },
        },
        "timeline_events": [],
    },
    "initial_logs": [
        {
            "id": "ml-log-1",
            "timestamp": "2026-12-03T08:15:02Z",
            "level": "WARN",
            "service": "feature-drift-monitor",
            "message": "device_age_days psi=0.48",
        }
    ],
    "sla_seconds": 1800,
    "burn_rate_per_min": 140.0,
    "rubric_weights": {
        "Model Selection & Tuning": 25,
        "Data Analysis & Drift": 20,
        "Experiment Design": 20,
        "Results Communication": 20,
        "Production Readiness": 15,
    },
}

ML_RESOURCES = [
    {
        "id": f"22222222-2222-4222-8222-22222222230{i}",
        "track": "ml",
        "dimension": dim,
        "topic": "ML Ops",
        "title": f"{dim} Guide",
        "source_url": "https://scikit-learn.org/stable/modules/calibration.html",
        "difficulty": "intermediate",
        "estimated_reading_minutes": 12,
        "summary": "Summary",
        "snippet": "Snippet",
        "takeaways": ["Point 1"],
        "is_canonical": True,
    }
    for i, dim in enumerate(
        [
            "Model Selection & Tuning",
            "Data Analysis & Drift",
            "Experiment Design",
            "Results Communication",
            "Production Readiness",
        ],
        start=1,
    )
]


@dataclass
class FakeResponse:
    data: Any


class FakeTableQuery:
    def __init__(self, db: dict[str, list[dict[str, Any]]], table_name: str) -> None:
        self._db = db
        self._table = table_name
        self._filters: list[tuple[str, Any]] = []
        self._op = "select"
        self._payload: Any = None
        self._maybe_single = False

    def select(self, *_cols: str) -> "FakeTableQuery":
        return self

    def insert(self, payload: dict[str, Any]) -> "FakeTableQuery":
        self._op = "insert"
        self._payload = deepcopy(payload)
        return self

    def update(self, payload: dict[str, Any]) -> "FakeTableQuery":
        self._op = "update"
        self._payload = deepcopy(payload)
        return self

    def upsert(self, payload: dict[str, Any], **_kwargs: Any) -> "FakeTableQuery":
        self._op = "upsert"
        self._payload = deepcopy(payload)
        return self

    def eq(self, col: str, val: Any) -> "FakeTableQuery":
        self._filters.append((col, val))
        return self

    def order(self, *_args: Any, **_kwargs: Any) -> "FakeTableQuery":
        return self

    def maybe_single(self) -> "FakeTableQuery":
        self._maybe_single = True
        return self

    def execute(self) -> FakeResponse:
        rows = self._db.setdefault(self._table, [])
        if self._op == "insert":
            row = deepcopy(self._payload)
            row.setdefault("id", str(uuid4()))
            now_iso = datetime.now(timezone.utc).isoformat()
            row.setdefault("created_at", now_iso)
            if self._table == "simulation_sessions":
                row.setdefault("started_at", now_iso)
                row.setdefault("submitted_at", None)
                row.setdefault("evaluated_at", None)
            rows.append(row)
            return FakeResponse([deepcopy(row)])
        if self._op == "upsert":
            existing = next(
                (r for r in rows if r.get("user_id") == self._payload.get("user_id") and r.get("track") == self._payload.get("track")),
                None,
            )
            if existing:
                existing.update(self._payload)
                return FakeResponse([deepcopy(existing)])
            rows.append(deepcopy(self._payload))
            return FakeResponse([deepcopy(self._payload)])
        matched = [r for r in rows if all(r.get(c) == v for c, v in self._filters)]
        if self._op == "update":
            for r in matched:
                r.update(deepcopy(self._payload))
            return FakeResponse([deepcopy(r) for r in matched])
        if self._maybe_single:
            return FakeResponse(deepcopy(matched[0]) if matched else None)
        return FakeResponse([deepcopy(r) for r in matched])


class FakeSupabaseClient:
    def __init__(self) -> None:
        self.db = {
            "profiles": [{"id": "ml-u-1", "email": "ml@worksim.test", "full_name": "ML Eng", "selected_track": "ml"}],
            "scenarios": [deepcopy(ML_SCENARIO)],
            "simulation_sessions": [],
            "scorecards": [],
            "learning_resources": deepcopy(ML_RESOURCES),
            "user_skill_graph": [],
        }

    def table(self, name: str) -> FakeTableQuery:
        return FakeTableQuery(self.db, name)


def test_ml_assistant_context_includes_drift_and_candidates() -> None:
    scenario = ScenarioDetail.model_validate(ML_SCENARIO)
    msgs = ai_assistant.build_bounded_context(
        scenario,
        {"files": {"experiment_plan.json": "{}"}},
        "Why did calibration degrade?",
    )
    assert "Staff ML Engineer" in msgs[0]["content"]
    assert "device_age_days: PSI=0.48" in msgs[1]["content"]
    assert "xgb-calibrated-isotonic" in msgs[1]["content"]


@pytest.mark.anyio
async def test_ml_verification_rejects_malformed_and_bad_artifacts() -> None:
    scenario = ScenarioDetail.model_validate(ML_SCENARIO)
    malformed = await sandbox_runner.verify_submission(
        scenario,
        {"experiment_plan.json": "{bad-json", "production_readiness.json": "{}"},
    )
    assert malformed.passed is False
    assert malformed.status == "FAILED"
    assert malformed.runner == "ml-deterministic"

    starter_only = {
        k: v["content"] for k, v in ML_SCENARIO["initial_codebase"]["files"].items()
    }
    starter_res = await sandbox_runner.verify_submission(scenario, starter_only)
    assert starter_res.passed is False
    assert starter_res.passed_count == 1  # valid JSON only


@pytest.mark.anyio
async def test_ml_full_session_evaluation_scorecard_and_learning_hub(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "")
    fake = FakeSupabaseClient()
    user = AuthenticatedUser(id="ml-u-1", email="ml@worksim.test")

    session = session_service.create_or_resume_session(fake, user, ML_SCENARIO_ID)
    assert session.status == "ACTIVE"

    session_service.record_session_event(
        fake,
        user,
        session.id,
        RecordEventRequest(type="artifact_inspected", payload={"surface": "dataset_preview", "detail": "production_live"}),
    )
    session_service.record_session_event(
        fake,
        user,
        session.id,
        RecordEventRequest(type="artifact_inspected", payload={"surface": "drift_dashboard", "detail": "psi"}),
    )
    session_service.record_session_event(
        fake,
        user,
        session.id,
        RecordEventRequest(type="artifact_inspected", payload={"surface": "model_inspector", "detail": "xgb-calibrated-isotonic"}),
    )
    session_service.record_session_event(
        fake,
        user,
        session.id,
        RecordEventRequest(
            type="slack_message",
            payload={
                "text": "Root cause: covariate drift on device_age_days (PSI 0.48) degraded calibration. Switching to xgb-calibrated-isotonic behind a 15% canary."
            },
        ),
    )
    session_service.record_session_event(
        fake,
        user,
        session.id,
        RecordEventRequest(type="slack_message", payload={"text": "Shadow logging and rollback PSI threshold 0.25 configured."}),
    )

    files = dict(session.current_state["files"])
    files["experiment_plan.json"] = json.dumps(
        {
            "selected_model": "xgb-calibrated-isotonic",
            "calibration_method": "isotonic",
            "decision_threshold": 0.45,
            "validation_split": "time_based_out_of_time",
            "primary_metric": "pr_auc",
            "hypothesis": "Covariate shift and sentinel device_age_days caused calibration drift; isotonic XGBoost restores PR-AUC.",
        }
    )
    files["production_readiness.json"] = json.dumps(
        {
            "rollout_mode": "canary",
            "canary_percent": 15,
            "rollback_psi_threshold": 0.25,
            "max_p99_latency_ms": 25,
            "shadow_logging": True,
        }
    )

    session_service.submit_session(fake, user, session.id, SubmitSessionRequest(files=files))
    scorecard = await session_service.evaluate_session(fake, user, session.id)

    assert scorecard.overall_score == 100.0
    assert scorecard.verification["runner"] == "ml-deterministic"
    assert scorecard.verification["passed"] is True
    assert scorecard.verification["passed_count"] == 5
    assert set(scorecard.dimension_scores.keys()) == set(ML_SCENARIO["rubric_weights"].keys())

    hub = learning.get_learning_hub(fake, user, "ml")
    assert len(hub.resources) == 5
    assert hub.skill_scores["Model Selection & Tuning"] == 100.0

    updated_hub = learning.mark_resource_studied(fake, user, "ml", ML_RESOURCES[0]["id"], True)
    assert ML_RESOURCES[0]["id"] in updated_hub.studied_resource_ids
