from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from app.config import get_settings
from app.db.supabase import get_supabase_client
from app.main import app
from app.schemas.scenario import ScenarioDetail
from app.schemas.session import VerificationCheck, VerificationResult
from app.services.checkpoint_saver import SupabasePostgresSaver
from app.services.workflow_contracts import (
    EvaluationFeedbackContract,
    GeneratedScenarioContract,
    LearningCardContract,
    TRACK_DEFAULT_RUBRICS,
)
from app.services.workflows import (
    run_evaluation_workflow,
    run_scenario_generation_workflow,
    run_scraping_workflow,
)

SCENARIO_ID = "11111111-1111-4111-8111-111111111101"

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
        },
        "timeline_events": [],
    },
    "initial_logs": [
        {"id": "log-1", "timestamp": "2026-11-29T10:00:00Z", "level": "ERROR", "service": "billing", "message": "Duplicate charge"}
    ],
    "sla_seconds": 1800,
    "burn_rate_per_min": 120.0,
    "rubric_weights": dict(TRACK_DEFAULT_RUBRICS["swe"]),
}

CONFLICT_KEYS: dict[str, tuple[str, ...]] = {
    "workflow_checkpoints": ("thread_id", "checkpoint_ns", "checkpoint_id"),
    "workflow_checkpoint_blobs": ("thread_id", "checkpoint_ns", "channel", "version"),
    "workflow_checkpoint_writes": ("thread_id", "checkpoint_ns", "checkpoint_id", "task_id", "write_idx"),
    "user_skill_graph": ("user_id", "track"),
}


class FakeResponse:
    def __init__(self, data: Any) -> None:
        self.data = data


class FakeAuth:
    def get_claims(self, token: str) -> dict[str, Any]:
        if token == "user-a":
            return {"claims": {"sub": "user-a-id", "email": "a@worksim.test"}}
        raise ValueError("Invalid token")


class FakePostgresTableQuery:
    def __init__(self, db: dict[str, list[dict[str, Any]]], table_name: str) -> None:
        self._db = db
        self._table = table_name
        self._op: str | None = None
        self._filters: list[tuple[str, Any]] = []
        self._payload: Any = None
        self._on_conflict: str = "id"
        self._single = False
        self._order_col: str | None = None
        self._order_desc = False

    def select(self, _cols: str) -> "FakePostgresTableQuery":
        self._op = "select"
        return self

    def eq(self, col: str, val: Any) -> "FakePostgresTableQuery":
        self._filters.append((col, val))
        return self

    def order(self, col: str, desc: bool = False) -> "FakePostgresTableQuery":
        self._order_col = col
        self._order_desc = desc
        return self

    def maybe_single(self) -> "FakePostgresTableQuery":
        self._single = True
        return self

    def insert(self, payload: dict[str, Any]) -> "FakePostgresTableQuery":
        self._op = "insert"
        self._payload = payload
        return self

    def upsert(self, payload: dict[str, Any], on_conflict: str = "id") -> "FakePostgresTableQuery":
        self._op = "upsert"
        self._payload = payload
        self._on_conflict = on_conflict
        return self

    def update(self, payload: dict[str, Any]) -> "FakePostgresTableQuery":
        self._op = "update"
        self._payload = payload
        return self

    def delete(self) -> "FakePostgresTableQuery":
        self._op = "delete"
        return self

    def _matches(self, row: dict[str, Any]) -> bool:
        return all(row.get(k) == v for k, v in self._filters)

    def execute(self) -> FakeResponse:
        rows = self._db[self._table]
        if self._op == "select":
            matched = [deepcopy(r) for r in rows if self._matches(r)]
            if self._order_col:
                matched.sort(key=lambda r: str(r.get(self._order_col, "")), reverse=self._order_desc)
            return FakeResponse(matched[0] if matched else None) if self._single else FakeResponse(matched)
        if self._op == "upsert":
            conflict_cols = CONFLICT_KEYS.get(self._table, tuple(self._on_conflict.split(",")))
            items = self._payload if isinstance(self._payload, list) else [self._payload]
            results: list[dict[str, Any]] = []
            for raw_item in items:
                payload = deepcopy(raw_item)
                replaced = False
                for idx, existing in enumerate(rows):
                    if all(existing.get(col) == payload.get(col) for col in conflict_cols):
                        rows[idx] = {**existing, **payload}
                        results.append(deepcopy(rows[idx]))
                        replaced = True
                        break
                if not replaced:
                    rows.append(payload)
                    results.append(deepcopy(payload))
            return FakeResponse(results)
        if self._op == "insert":
            row = {
                "id": str(uuid4()),
                "created_at": datetime.now(timezone.utc).isoformat(),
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
        if self._op == "delete":
            remaining = [r for r in rows if not self._matches(r)]
            self._db[self._table] = remaining
            return FakeResponse([])
        return FakeResponse(None)


class FakePostgresSupabaseClient:
    def __init__(self) -> None:
        self.auth = FakeAuth()
        self.db: dict[str, list[dict[str, Any]]] = {
            "profiles": [],
            "scenarios": [deepcopy(SEED_SWE)],
            "simulation_sessions": [],
            "scorecards": [],
            "learning_resources": [
                {
                    "id": "22222222-2222-4222-8222-222222222201",
                    "track": "swe",
                    "dimension": "Root Cause Debugging",
                    "title": "Idempotency Keys",
                }
            ],
            "user_skill_graph": [],
            "workflow_checkpoints": [],
            "workflow_checkpoint_blobs": [],
            "workflow_checkpoint_writes": [],
        }

    def table(self, name: str) -> FakePostgresTableQuery:
        return FakePostgresTableQuery(self.db, name)


def test_workflow_checkpoints_migration_defines_rls_and_service_tables() -> None:
    migration = (
        Path(__file__).resolve().parents[3]
        / "supabase"
        / "migrations"
        / "0012_workflow_checkpoints.sql"
    ).read_text(encoding="utf-8")

    for table in (
        "public.workflow_checkpoints",
        "public.workflow_checkpoint_blobs",
        "public.workflow_checkpoint_writes",
    ):
        assert table in migration
    assert "enable row level security" in migration
    assert "revoke all on" in migration
    assert "to service_role" in migration


def test_structured_contracts_enforce_invariants() -> None:
    # Bad rubric total (!= 100) must be rejected by GeneratedScenarioContract
    with pytest.raises(ValueError, match="sum to 100.0"):
        GeneratedScenarioContract(
            track="swe",
            title="Bad Rubric Scenario",
            difficulty="beginner",
            summary="Scenario with invalid weights summing to 90.",
            sla_seconds=900,
            burn_rate_per_min=50.0,
            rubric_weights={
                "Root Cause Debugging": 20,
                "Code Quality & Testing": 20,
                "System Design Thinking": 20,
                "Stakeholder Communication": 20,
                "Incident Prioritization": 10,
            },
            objective="Fix a sample service bug cleanly.",
            acceptance_criteria=["Fix bug", "Write test"],
            starter_files={"src/app.py": "pass"},
            initial_logs=[{"id": "1", "level": "ERROR", "service": "api", "message": "err"}],
        )

    # Disallowed URL scheme must be rejected by LearningCardContract
    with pytest.raises(ValueError, match="http:// or https://"):
        LearningCardContract(
            track="swe",
            dimension="Root Cause Debugging",
            title="XSS Resource",
            source_url="javascript:alert(1)",
            resource_type="article",
            summary="This summary has sufficient characters to reach threshold.",
            key_takeaways=["Check input", "Reject script schemes"],
            estimated_minutes=5,
        )


@pytest.mark.anyio
async def test_evaluation_workflow_checkpoints_to_postgres_and_resumes_without_rerunning_sandbox(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    get_settings.cache_clear()

    fake = FakePostgresSupabaseClient()
    scenario = ScenarioDetail.model_validate(SEED_SWE)
    verify_calls = 0

    async def fake_verifier(_sc: ScenarioDetail, _files: dict[str, str], executor: Any = None) -> VerificationResult:
        nonlocal verify_calls
        verify_calls += 1
        return VerificationResult(
            status="PASSED",
            passed=True,
            passed_count=4,
            total_count=4,
            checks=[
                VerificationCheck(name="test_retry_same_idempotency_key_charges_once", passed=True),
                VerificationCheck(name="test_returns_original_result_on_duplicate", passed=True),
                VerificationCheck(name="test_different_idempotency_keys_charge_separately", passed=True),
                VerificationCheck(name="test_valid", passed=True),
            ],
            runner="vercel-sandbox",
        )

    class TransientFeedbackFailure(RuntimeError):
        pass

    async def flaky_agent_runner(contract_cls: Any, model_name: str, instructions: str, prompt: str) -> Any:
        assert contract_cls is EvaluationFeedbackContract
        # Force an unexpected failure cleanly OR test resume when run_structured_contract wasn't using fallback
        raise TransientFeedbackFailure("Transient PydanticAI failure")

    # Monkeypatch fallback inside workflow so first run crashes at generate_feedback AFTER checkpointing verify+score
    import app.services.workflows as workflows_mod

    original_run_structured = workflows_mod.run_structured_contract

    async def fail_feedback_step(*args: Any, **kwargs: Any) -> Any:
        raise TransientFeedbackFailure("Crash in feedback node")

    monkeypatch.setattr(workflows_mod, "run_structured_contract", fail_feedback_step)

    with pytest.raises(TransientFeedbackFailure):
        await run_evaluation_workflow(
            fake,
            session_id="sess-resume-1",
            user_id="user-a-id",
            scenario=scenario,
            submitted_files={"src/payment_worker.py": "def charge(idempotency_key): cache = {}; return cache"},
            events=[{"type": "log_inspected", "payload": {}}],
            messages=[{"role": "candidate", "text": "Root cause was missing idempotency_key deduplication cache fix."}],
            elapsed_seconds=300,
            verifier_fn=fake_verifier,
        )

    # Verify Postgres tables actually persisted checkpoints for eval:sess-resume-1
    assert verify_calls == 1
    assert len(fake.db["workflow_checkpoints"]) >= 2
    assert len(fake.db["workflow_checkpoint_blobs"]) >= 2
    assert all(row["thread_id"] == "eval:sess-resume-1" for row in fake.db["workflow_checkpoints"])

    # Verify checkpointer can reload checkpoint directly
    saver = SupabasePostgresSaver(fake)
    saved_tuple = await saver.aget_tuple({"configurable": {"thread_id": "eval:sess-resume-1"}})
    assert saved_tuple is not None
    assert saved_tuple.checkpoint["channel_values"]["verification"]["status"] == "PASSED"
    checkpointed_score = saved_tuple.checkpoint["channel_values"]["overall_score"]
    assert checkpointed_score == 94.25

    # Now restore run_structured_contract with working PydanticAI contract runner and resume!
    monkeypatch.setattr(workflows_mod, "run_structured_contract", original_run_structured)

    async def valid_agent_runner(contract_cls: Any, _model: str, _inst: str, _prompt: str) -> EvaluationFeedbackContract:
        return EvaluationFeedbackContract(
            summary="Passed 4/4 checks for Checkout Double-Charge Incident with clear idempotency fix.",
            strengths=["Root Cause Debugging (100/100)", "Idempotency tests passed"],
            next_steps=["Document post-incident monitor threshold"],
        )

    resumed = await run_evaluation_workflow(
        fake,
        session_id="sess-resume-1",
        user_id="user-a-id",
        scenario=scenario,
        submitted_files={"src/payment_worker.py": "def charge(idempotency_key): cache = {}; return cache"},
        events=[{"type": "log_inspected", "payload": {}}],
        messages=[{"role": "candidate", "text": "Root cause was missing idempotency_key deduplication cache fix."}],
        elapsed_seconds=300,
        verifier_fn=fake_verifier,
        agent_runner=valid_agent_runner,
    )

    # Crucial durability assertion: verifier was NOT re-invoked on resume!
    assert verify_calls == 1
    assert resumed["overall_score"] == checkpointed_score
    assert "Passed 4/4 checks" in resumed["qualitative_feedback"]
    assert resumed["feedback_source"].startswith("pydantic-ai:")

    # Test GET /api/sessions/{id}/workflow status endpoint & ownership
    fake.db["simulation_sessions"].append(
        {
            "id": "sess-resume-1",
            "user_id": "user-a-id",
            "scenario_id": SCENARIO_ID,
            "status": "EVALUATED",
            "started_at": datetime.now(timezone.utc).isoformat(),
            "current_state": {},
        }
    )
    app.dependency_overrides[get_supabase_client] = lambda: fake
    try:
        client = TestClient(app)
        assert client.get("/api/sessions/sess-resume-1/workflow").status_code == 401
        wf_res = client.get("/api/sessions/sess-resume-1/workflow", headers={"Authorization": "Bearer user-a"})
        assert wf_res.status_code == 200
        wf_body = wf_res.json()
        assert wf_body["thread_id"] == "eval:sess-resume-1"
        assert wf_body["checkpoint_count"] >= 3
        assert wf_body["completed_steps"] == ["verify_work", "compute_score", "generate_feedback"]
        assert wf_body["feedback_source"].startswith("pydantic-ai:")
    finally:
        app.dependency_overrides.clear()
    get_settings.cache_clear()


@pytest.mark.anyio
async def test_scenario_generation_workflow_retries_malformed_contract_and_checkpoints(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    get_settings.cache_clear()

    fake = FakePostgresSupabaseClient()
    call_count = 0

    async def retry_agent_runner(_cls: Any, _model: str, _inst: str, _prompt: str) -> dict[str, Any]:
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            # Malformed: weights sum to 80 instead of 100 -> rejected at boundary
            return {"track": "ml", "rubric_weights": {"a": 80}}
        return GeneratedScenarioContract(
            track="ml",
            title="Feature Pipeline Covariate Shift Investigation",
            difficulty="intermediate",
            summary="Production click-through rate calibration degraded after schema change.",
            sla_seconds=1800,
            burn_rate_per_min=110.0,
            rubric_weights=dict(TRACK_DEFAULT_RUBRICS["ml"]),
            objective="Identify drifted feature PSI and configure calibrated canary threshold.",
            acceptance_criteria=["Select calibrated model", "Configure canary threshold"],
            starter_files={"experiment_plan.json": '{"selected_model": ""}'},
            initial_logs=[{"id": "1", "level": "WARN", "service": "ml-eval", "message": "PSI exceeded 0.35"}],
        ).model_dump()

    result = await run_scenario_generation_workflow(
        fake,
        request_id="req-ml-1",
        track="ml",
        topic="covariate shift calibration drop",
        difficulty="intermediate",
        allow_fallback=False,
        agent_runner=retry_agent_runner,
    )

    assert call_count == 2
    assert result["validated_scenario"]["track"] == "ml"
    assert round(sum(result["validated_scenario"]["rubric_weights"].values()), 2) == 100.0
    assert any(r["thread_id"] == "scen-gen:req-ml-1" for r in fake.db["workflow_checkpoints"])
    get_settings.cache_clear()


@pytest.mark.anyio
async def test_scraping_workflow_and_api_endpoints_enforce_contracts_and_ssrf(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakePostgresSupabaseClient()
    app.dependency_overrides[get_supabase_client] = lambda: fake
    monkeypatch.setenv("GEMINI_API_KEY", "")
    get_settings.cache_clear()

    try:
        client = TestClient(app)
        headers = {"Authorization": "Bearer user-a"}

        # Auth check
        assert client.post("/api/scenarios/draft", json={"track": "swe", "topic": "deadlock fix"}).status_code == 401

        # Offline scenario draft uses durable LangGraph + schema-validated fallback cleanly
        draft_res = client.post(
            "/api/scenarios/draft",
            headers=headers,
            json={"track": "devops", "topic": "Kubernetes ingress 502 spike", "difficulty": "intermediate"},
        )
        assert draft_res.status_code == 200
        draft_body = draft_res.json()
        assert draft_body["track"] == "devops"
        assert round(sum(draft_body["rubric_weights"].values()), 2) == 100.0

        # SSRF protection on /api/learn/{track}/synthesize
        ssrf_res = client.post(
            "/api/learn/swe/synthesize",
            headers=headers,
            json={"source_url": "http://127.0.0.1:8000/internal", "dimension": "System Design Thinking"},
        )
        assert ssrf_res.status_code == 422

        # Valid synthesis returns LearningCardContract and stores Postgres workflow checkpoint
        card_res = client.post(
            "/api/learn/swe/synthesize",
            headers=headers,
            json={
                "source_url": "https://example.com/docs/idempotency-keys",
                "dimension": "Root Cause Debugging",
                "raw_title": "Designing Idempotent APIs",
                "raw_text": "Store an idempotency_key keyed per caller alongside deterministic response snapshots.",
            },
        )
        assert card_res.status_code == 200
        card = card_res.json()
        assert card["track"] == "swe"
        assert card["source_url"] == "https://example.com/docs/idempotency-keys"
        assert any(r["thread_id"].startswith("scrape:swe:") for r in fake.db["workflow_checkpoints"])
    finally:
        app.dependency_overrides.clear()
        get_settings.cache_clear()
