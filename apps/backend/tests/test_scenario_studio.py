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
from app.schemas.session import VerificationCheck, VerificationResult
from app.services import scenario_studio
from app.services.auth import AuthenticatedUser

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
        self._on_conflict: str = "id"
        self._single = False
        self._order_col: str | None = None
        self._order_desc = False

    def select(self, _cols: str) -> "FakeTableQuery":
        self._op = "select"
        return self

    def eq(self, col: str, val: Any) -> "FakeTableQuery":
        self._filters.append((col, val))
        return self

    def order(self, col: str, desc: bool = False) -> "FakeTableQuery":
        self._order_col = col
        self._order_desc = desc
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

    def delete(self) -> "FakeTableQuery":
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
            out: list[dict[str, Any]] = []
            for raw in items:
                payload = deepcopy(raw)
                replaced = False
                for idx, existing in enumerate(rows):
                    if all(existing.get(c) == payload.get(c) for c in conflict_cols):
                        rows[idx] = {**existing, **payload}
                        out.append(deepcopy(rows[idx]))
                        replaced = True
                        break
                if not replaced:
                    rows.append(payload)
                    out.append(deepcopy(payload))
            return FakeResponse(out)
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
            self._db[self._table] = [r for r in rows if not self._matches(r)]
            return FakeResponse([])
        return FakeResponse(None)


class FakeStudioSupabaseClient:
    def __init__(self) -> None:
        self.auth = FakeAuth()
        self.db: dict[str, list[dict[str, Any]]] = {
            "profiles": [],
            "scenarios": [],
            "simulation_sessions": [],
            "scorecards": [],
            "learning_resources": [],
            "user_skill_graph": [],
            "workflow_checkpoints": [],
            "workflow_checkpoint_blobs": [],
            "workflow_checkpoint_writes": [],
        }

    def table(self, name: str) -> FakeTableQuery:
        return FakeTableQuery(self.db, name)


def test_scenario_studio_migration_adds_lifecycle_and_rls() -> None:
    sql = (
        Path(__file__).resolve().parents[3]
        / "supabase"
        / "migrations"
        / "0013_scenario_studio_lifecycle.sql"
    ).read_text(encoding="utf-8")
    assert "'DRAFT', 'AUDITING', 'READY', 'PUBLISHED', 'REJECTED'" in sql
    assert "audit_report" in sql
    assert "verification_config" in sql


def test_ast_safety_audit_rejects_banned_imports_and_trivial_assertions() -> None:
    bundle = scenario_studio.build_studio_fallback_bundle(
        track="swe",
        difficulty="beginner",
        tech_stack="Python 3.13 (Auth & HMAC Security)",
        topic="authentication",
    )
    bad = bundle.model_copy(
        update={
            "verification_spec": {
                **bundle.verification_spec,
                "test_code": (
                    "import subprocess, unittest\n"
                    "class VerificationTests(unittest.TestCase):\n"
                    "    def test_a(self): assert True\n"
                    "    def test_b(self): assert True\n"
                    "    def test_c(self): assert True\n"
                ),
            }
        }
    )
    ok, checks = scenario_studio.run_structural_and_ast_audit(bad)
    assert ok is False
    ast_check = next(c for c in checks if c["name"] == "python_ast_safety_and_tests")
    assert ast_check["passed"] is False
    assert "subprocess" in ast_check["detail"]


@pytest.mark.anyio
@pytest.mark.parametrize("track", ["swe", "ml", "pm", "sales", "devops", "fde"])
async def test_all_six_tracks_generate_audit_and_publish_cleanly(
    monkeypatch: pytest.MonkeyPatch,
    track: str,
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "")
    get_settings.cache_clear()
    fake = FakeStudioSupabaseClient()
    user_a = AuthenticatedUser(id="user-a-id", email="a@worksim.test")

    async def code_executor(files: dict[str, str]) -> VerificationResult:
        joined = "\n".join(files.values())
        fixed = "# BUG:" not in joined and "hmac.compare_digest" in joined or "cutoff" in joined or "_seen" in joined
        if track == "fde":
            fixed = "hmac.compare_digest" in joined and "normalize_payload" in joined and "bool(sig_header)" not in joined
        return VerificationResult(
            status="PASSED" if fixed else "FAILED",
            passed=fixed,
            passed_count=3 if fixed else 1,
            total_count=3,
            checks=[
                VerificationCheck(name="test_one", passed=True),
                VerificationCheck(name="test_two", passed=fixed),
                VerificationCheck(name="test_three", passed=fixed),
            ],
            runner="vercel-sandbox",
        )

    rec = await scenario_studio.generate_and_audit_studio_scenario(
        fake,
        user_a,
        track=track,
        difficulty="intermediate",
        tech_stack="",
        topic="",
        executor=code_executor if track in {"swe", "fde"} else None,
    )

    assert rec.track == track
    assert rec.status == "READY"
    assert rec.audit_report["passed"] is True
    assert rec.audit_report["starter_failed"] is True
    assert rec.audit_report["solution_passed"] is True
    assert round(sum(rec.rubric_weights.values()), 2) == 100.0

    # Publishing transitions READY -> PUBLISHED cleanly
    published = scenario_studio.publish_studio_scenario(fake, user_a, rec.id)
    assert published.status == "PUBLISHED"
    get_settings.cache_clear()


@pytest.mark.anyio
async def test_mandatory_audit_gate_blocks_unverified_publish_and_allows_verified_play(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "")
    get_settings.cache_clear()
    fake = FakeStudioSupabaseClient()
    app.dependency_overrides[get_supabase_client] = lambda: fake

    # Force code sandbox check to pass starter unexpectedly -> starter_failed becomes False -> REJECTED!
    original_verifier = scenario_studio.verify_submission

    async def broken_sandbox_always_passes(_sc: Any, _files: dict[str, str], executor: Any = None) -> VerificationResult:
        return VerificationResult(
            status="PASSED",
            passed=True,
            passed_count=3,
            total_count=3,
            checks=[VerificationCheck(name="test_a", passed=True)],
            runner="vercel-sandbox",
        )

    monkeypatch.setattr(scenario_studio, "verify_submission", broken_sandbox_always_passes)

    try:
        client = TestClient(app)
        headers_a = {"Authorization": "Bearer user-a"}
        headers_b = {"Authorization": "Bearer user-b"}

        gen_bad = client.post(
            "/api/scenarios/studio/generate",
            headers=headers_a,
            json={
                "track": "swe",
                "difficulty": "beginner",
                "tech_stack": "Python 3.13 (Rate Limiting & Workers)",
                "topic": "rate limiting",
            },
        )
        assert gen_bad.status_code == 200
        bad_rec = gen_bad.json()
        assert bad_rec["status"] == "REJECTED"
        assert bad_rec["audit_report"]["passed"] is False

        # Strictly blocked from publishing OR starting a session!
        assert client.post(f"/api/scenarios/studio/{bad_rec['id']}/publish", headers=headers_a).status_code == 409
        assert client.post("/api/sessions", headers=headers_a, json={"scenario_id": bad_rec["id"]}).status_code == 409

        # Restore real verifier for ML deterministic verification
        monkeypatch.setattr(scenario_studio, "verify_submission", original_verifier)

        # Now generate a valid ML studio scenario (deterministic verifier) & verify full publish -> play -> evaluate!
        gen_ml = client.post(
            "/api/scenarios/studio/generate",
            headers=headers_a,
            json={
                "track": "ml",
                "difficulty": "advanced",
                "tech_stack": "PyTorch, Feast, Canary Rollout",
                "topic": "feature calibration drift",
            },
        )
        assert gen_ml.status_code == 200
        ml_rec = gen_ml.json()
        assert ml_rec["status"] == "READY"
        assert ml_rec["audit_report"]["passed"] is True

        # Non-owner cannot publish (403)
        assert client.post(f"/api/scenarios/studio/{ml_rec['id']}/publish", headers=headers_b).status_code == 403

        # Cannot play before publish (409)
        assert client.post("/api/sessions", headers=headers_a, json={"scenario_id": ml_rec["id"]}).status_code == 409

        # Publish & verify it shows up in playable scenarios and can start & evaluate!
        pub_res = client.post(f"/api/scenarios/studio/{ml_rec['id']}/publish", headers=headers_a)
        assert pub_res.status_code == 200
        assert pub_res.json()["status"] == "PUBLISHED"

        listed = client.get("/api/scenarios?track=ml", headers=headers_a).json()
        assert any(item["id"] == ml_rec["id"] for item in listed)

        sess = client.post("/api/sessions", headers=headers_a, json={"scenario_id": ml_rec["id"]}).json()
        sol = scenario_studio.build_studio_fallback_bundle(
            track="ml",
            difficulty="advanced",
            tech_stack="PyTorch, Feast, Canary Rollout",
            topic="feature calibration drift",
        ).reference_solution_files
        assert client.post(f"/api/sessions/{sess['id']}/submit", headers=headers_a, json={"files": sol}).status_code == 200
        eval_res = client.post(f"/api/sessions/{sess['id']}/evaluate", headers=headers_a)
        assert eval_res.status_code == 200
        assert eval_res.json()["verification"]["passed"] is True
        assert eval_res.json()["overall_score"] >= 70.0
    finally:
        app.dependency_overrides.clear()
        get_settings.cache_clear()


def test_unsupported_tech_stack_and_topic_are_rejected() -> None:
    fake = FakeStudioSupabaseClient()
    app.dependency_overrides[get_supabase_client] = lambda: fake
    try:
        client = TestClient(app)
        headers_a = {"Authorization": "Bearer user-a"}

        bad_stack = client.post(
            "/api/scenarios/studio/generate",
            headers=headers_a,
            json={"track": "swe", "difficulty": "beginner", "tech_stack": "Java, Spring Boot", "topic": ""},
        )
        assert bad_stack.status_code == 422

        bad_topic = client.post(
            "/api/scenarios/studio/generate",
            headers=headers_a,
            json={"track": "swe", "difficulty": "beginner", "tech_stack": "", "topic": "quantum circuits"},
        )
        assert bad_topic.status_code == 422
    finally:
        app.dependency_overrides.clear()
