import subprocess
import sys
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest

from app.schemas.scenario import ScenarioDetail
from app.schemas.session import (
    RecordEventRequest,
    SubmitSessionRequest,
    VerificationResult,
)
from app.services import sandbox_runner, sessions as session_service
from app.services.auth import AuthenticatedUser

RATE_LIMITER_ID = "11111111-1111-4111-8111-111111111102"
INVENTORY_ID = "11111111-1111-4111-8111-111111111103"

SWE_RUBRIC = {
    "Root Cause Debugging": 25,
    "Code Quality & Testing": 25,
    "System Design Thinking": 20,
    "Stakeholder Communication": 20,
    "Incident Prioritization": 10,
}

RATE_LIMITER_BUGGY = """class SlidingWindowLimiter:
    def __init__(self, max_requests: int, window_seconds: float):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.requests = {}

    def allow(self, client_id: str, now: float) -> bool:
        cutoff = now - self.window_seconds
        timestamps = self.requests.get(client_id, [])
        active = [ts for ts in timestamps if ts >= cutoff]
        if len(active) > self.max_requests:
            self.requests[client_id] = active
            return False
        active.append(now)
        self.requests[client_id] = active
        return True
"""

RATE_LIMITER_FIXED = """class SlidingWindowLimiter:
    def __init__(self, max_requests: int, window_seconds: float):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.requests = {}

    def allow(self, client_id: str, now: float) -> bool:
        cutoff = now - self.window_seconds
        timestamps = self.requests.get(client_id, [])
        active = [ts for ts in timestamps if ts > cutoff]
        if len(active) >= self.max_requests:
            self.requests[client_id] = active
            return False
        active.append(now)
        self.requests[client_id] = active
        return True
"""

INVENTORY_BUGGY = """import threading
import time


class InventoryService:
    def __init__(self, initial_stock: dict[str, int]):
        self.stock = dict(initial_stock)
        self._lock = threading.Lock()

    def available(self, sku: str) -> int:
        return int(self.stock.get(sku, 0))

    def reserve(self, sku: str, quantity: int) -> bool:
        if quantity <= 0:
            return False
        current = self.stock.get(sku, 0)
        time.sleep(0.01)
        if current < quantity:
            return False
        self.stock[sku] = current - quantity
        return True

    def release(self, sku: str, quantity: int) -> None:
        if quantity <= 0:
            return
        self.stock[sku] = self.stock.get(sku, 0) + quantity
"""

INVENTORY_FIXED = """import threading
import time


class InventoryService:
    def __init__(self, initial_stock: dict[str, int]):
        self.stock = dict(initial_stock)
        self._lock = threading.Lock()

    def available(self, sku: str) -> int:
        with self._lock:
            return int(self.stock.get(sku, 0))

    def reserve(self, sku: str, quantity: int) -> bool:
        if quantity <= 0:
            return False
        with self._lock:
            current = self.stock.get(sku, 0)
            time.sleep(0.01)
            if current < quantity:
                return False
            self.stock[sku] = current - quantity
            return True

    def release(self, sku: str, quantity: int) -> None:
        if quantity <= 0:
            return
        with self._lock:
            self.stock[sku] = self.stock.get(sku, 0) + quantity
"""

PART_D_SCENARIOS = [
    {
        "id": RATE_LIMITER_ID,
        "track": "swe",
        "title": "API Rate Limiter Sliding-Window Bug",
        "difficulty": "beginner",
        "summary": "Fix sliding-window eviction and cap comparison.",
        "initial_codebase": {
            "task": {"channel": "#incident-ratelimit", "objective": "Fix sliding window", "acceptance_criteria": ["Block at limit"]},
            "files": {
                "src/rate_limiter.py": {"language": "python", "content": RATE_LIMITER_BUGGY},
                "tests/test_rate_limiter.py": {"language": "python", "content": "def test_smoke(): assert True\n"},
            },
            "timeline_events": [],
        },
        "initial_logs": [{"id": "rl-1", "timestamp": "2026-12-01T09:10:01Z", "level": "ERROR", "service": "api", "message": "429 at boundary"}],
        "sla_seconds": 1200,
        "burn_rate_per_min": 80.0,
        "rubric_weights": deepcopy(SWE_RUBRIC),
    },
    {
        "id": INVENTORY_ID,
        "track": "swe",
        "title": "Inventory Oversell Race Condition",
        "difficulty": "advanced",
        "summary": "Synchronize concurrent reservations.",
        "initial_codebase": {
            "task": {"channel": "#incident-inventory", "objective": "Prevent oversell", "acceptance_criteria": ["Lock critical section"]},
            "files": {
                "src/inventory_service.py": {"language": "python", "content": INVENTORY_BUGGY},
                "tests/test_inventory_service.py": {"language": "python", "content": "def test_smoke(): assert True\n"},
            },
            "timeline_events": [],
        },
        "initial_logs": [{"id": "inv-1", "timestamp": "2026-12-01T10:05:01Z", "level": "ERROR", "service": "fulfillment", "message": "Oversell detected"}],
        "sla_seconds": 2100,
        "burn_rate_per_min": 180.0,
        "rubric_weights": deepcopy(SWE_RUBRIC),
    },
]


def _run_verifier_locally(tmp_path: Path, files: dict[str, str], script: str) -> VerificationResult:
    (tmp_path / "src").mkdir(parents=True, exist_ok=True)
    (tmp_path / "src" / "__init__.py").write_text("", encoding="utf-8")
    for rel_path, content in files.items():
        target = tmp_path / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    script_path = tmp_path / "_worksim_verify.py"
    script_path.write_text(script, encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, str(script_path)],
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    return sandbox_runner.parse_verification_output(proc.stdout, proc.stderr, proc.returncode)


@pytest.mark.parametrize(
    ("scenario_id", "file_path", "buggy_code", "fixed_code"),
    [
        (RATE_LIMITER_ID, "src/rate_limiter.py", RATE_LIMITER_BUGGY, RATE_LIMITER_FIXED),
        (INVENTORY_ID, "src/inventory_service.py", INVENTORY_BUGGY, INVENTORY_FIXED),
    ],
)
def test_part_d_verifiers_distinguish_buggy_and_fixed_submissions(
    tmp_path: Path,
    scenario_id: str,
    file_path: str,
    buggy_code: str,
    fixed_code: str,
) -> None:
    verifier = sandbox_runner.SWE_SCENARIO_VERIFIERS[scenario_id]
    assert verifier.required_file == file_path

    buggy_result = _run_verifier_locally(tmp_path / "buggy", {file_path: buggy_code}, verifier.verification_script)
    assert buggy_result.passed is False
    assert buggy_result.status == "FAILED"
    assert buggy_result.total_count == 4
    assert buggy_result.passed_count < 4

    fixed_result = _run_verifier_locally(tmp_path / "fixed", {file_path: fixed_code}, verifier.verification_script)
    assert fixed_result.passed is True
    assert fixed_result.status == "PASSED"
    assert fixed_result.passed_count == 4
    assert fixed_result.total_count == 4


@pytest.mark.anyio
async def test_verify_submission_rejects_missing_required_file_per_scenario() -> None:
    scenario = ScenarioDetail.model_validate(PART_D_SCENARIOS[0])
    res = await sandbox_runner.verify_submission(scenario, {"README.md": "# brief"})
    assert res.passed is False
    assert res.status == "FAILED"
    assert "src/rate_limiter.py" in res.stderr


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
            "profiles": [{"id": "u-1", "email": "u@worksim.test", "full_name": "Candidate", "selected_track": "swe"}],
            "scenarios": deepcopy(PART_D_SCENARIOS),
            "simulation_sessions": [],
            "scorecards": [],
            "learning_resources": [
                {"id": "22222222-2222-4222-8222-222222222206", "track": "swe", "dimension": "System Design Thinking"},
                {"id": "22222222-2222-4222-8222-222222222207", "track": "swe", "dimension": "Root Cause Debugging"},
            ],
            "user_skill_graph": [],
        }

    def table(self, name: str) -> FakeTableQuery:
        return FakeTableQuery(self.db, name)


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("scenario_id", "file_path", "fixed_code", "chat_update"),
    [
        (
            RATE_LIMITER_ID,
            "src/rate_limiter.py",
            RATE_LIMITER_FIXED,
            "Root cause: rate limit window boundary failed to evict expired timestamps and overshoot limit. Fixed eviction.",
        ),
        (
            INVENTORY_ID,
            "src/inventory_service.py",
            INVENTORY_FIXED,
            "Root cause: concurrent reservations raced without threading lock causing oversell. Fixed stock locking.",
        ),
    ],
)
async def test_part_d_scenarios_evaluate_and_score_independently(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    scenario_id: str,
    file_path: str,
    fixed_code: str,
    chat_update: str,
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "")
    fake = FakeSupabaseClient()
    user = AuthenticatedUser(id="u-1", email="u@worksim.test")

    session = session_service.create_or_resume_session(fake, user, scenario_id)
    assert session.status == "ACTIVE"

    session_service.record_session_event(
        fake,
        user,
        session.id,
        RecordEventRequest(type="log_inspected", payload={"filter": "ERROR"}),
    )
    session_service.record_session_event(
        fake,
        user,
        session.id,
        RecordEventRequest(type="slack_message", payload={"text": chat_update}),
    )
    session_service.record_session_event(
        fake,
        user,
        session.id,
        RecordEventRequest(type="slack_message", payload={"text": "Verification update ready for review."}),
    )

    submitted_files = dict(session.current_state["files"])
    submitted_files[file_path] = fixed_code
    session_service.submit_session(fake, user, session.id, SubmitSessionRequest(files=submitted_files))

    verifier = sandbox_runner.SWE_SCENARIO_VERIFIERS[scenario_id]

    async def local_exec(files: dict[str, str]) -> VerificationResult:
        return _run_verifier_locally(tmp_path / scenario_id, files, verifier.verification_script)

    scorecard = await session_service.evaluate_session(fake, user, session.id, executor=local_exec)
    assert scorecard.overall_score == 100.0
    assert all(score == 100.0 for score in scorecard.dimension_scores.values())
    assert scorecard.verification["passed"] is True
    assert scorecard.verification["passed_count"] == 4
