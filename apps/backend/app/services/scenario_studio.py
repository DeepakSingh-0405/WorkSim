import ast
import asyncio
from collections.abc import Callable
from datetime import datetime, timezone
import json
import re
from typing import Any, Literal, TypedDict
from uuid import uuid4

from fastapi import HTTPException, status
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field, model_validator

from app.schemas.profile import TrackId, VALID_TRACKS
from app.schemas.scenario import Difficulty, ScenarioDetail, ScenarioStudioRecord
from app.services.auth import AuthenticatedUser
from app.services.sandbox_runner import SandboxExecutor, _UNITTEST_JSON_FOOTER, verify_submission
from app.services.workflow_contracts import TRACK_DEFAULT_RUBRICS, run_structured_contract
from app.services.workflows import resolve_checkpointer

MAX_STUDIO_RETRIES = 2

BANNED_PYTHON_MODULES = {
    "subprocess",
    "socket",
    "urllib",
    "http",
    "requests",
    "httpx",
    "shutil",
    "ctypes",
    "pty",
    "multiprocessing",
}
BANNED_PYTHON_CALLS = {"eval", "exec", "compile", "__import__", "system", "popen"}

DEFAULT_TRACK_TOPICS: dict[str, dict[str, str]] = {
    "swe": {
        "beginner": "sliding-window API rate limiting on a login endpoint",
        "intermediate": "JWT session token refresh and clock-skew authentication",
        "advanced": "idempotent payment webhook worker under concurrent retries",
    },
    "ml": {
        "beginner": "missing feature fallback values causing score threshold drift",
        "intermediate": "covariate shift calibration drop on mobile fraud scoring",
        "advanced": "real-time ranking latency budget and shadow-to-canary rollout",
    },
    "pm": {
        "beginner": "checkout coupon validation friction hurting first-order conversion",
        "intermediate": "self-serve team invite bottleneck lowering day-7 activation",
        "advanced": "enterprise usage quota overage UX causing renewal churn",
    },
    "sales": {
        "beginner": "mid-market security questionnaire objection and annual pricing quote",
        "intermediate": "enterprise seat expansion with 30% discount pushback and SOC2 review",
        "advanced": "multi-year fintech renewal balancing margin floor and CISO SLA demands",
    },
    "devops": {
        "beginner": "readiness probe misconfiguration keeping new API pods out of service",
        "intermediate": "worker pod OOMKill crashes combined with a stale Terraform state lock",
        "advanced": "Postgres connection pool exhaustion and noisy retry storm recovery",
    },
    "fde": {
        "beginner": "bank CSV-to-JSON webhook payload normalization shim",
        "intermediate": "dual-secret HMAC webhook signature verification during key rotation",
        "advanced": "zero-downtime ERP event bridge with replay protection and dead-letter queue",
    },
}

DEFAULT_TRACK_STACKS: dict[str, str] = {
    "swe": "Python 3.13 (Backend Services)",
    "ml": "Python, XGBoost, Feature Store",
    "pm": "SQL, DuckDB Analytics, B2B SaaS",
    "sales": "B2B SaaS CPQ, MEDDIC CRM, InfoSec Review",
    "devops": "Kubernetes, Terraform, Prometheus",
    "fde": "Python 3.13, Webhooks, HMAC-SHA256",
}

DIFFICULTY_SLA_MINUTES = {
    "beginner": 20,
    "intermediate": 30,
    "advanced": 40,
}

DIFFICULTY_BURN_RATE = {
    "beginner": 80.0,
    "intermediate": 120.0,
    "advanced": 175.0,
}


class StudioScenarioBundleContract(BaseModel):
    """PydanticAI structured output contract for dynamically audited scenarios."""

    track: TrackId
    title: str = Field(min_length=6, max_length=120)
    difficulty: Difficulty
    summary: str = Field(min_length=25, max_length=450)
    objective: str = Field(min_length=20, max_length=400)
    acceptance_criteria: list[str] = Field(min_length=2, max_length=5)
    channel: str = Field(min_length=3, max_length=40)
    sla_seconds: int = Field(ge=600, le=3600)
    burn_rate_per_min: float = Field(ge=40.0, le=300.0)
    rubric_weights: dict[str, float] = Field(default_factory=dict)
    starter_files: dict[str, str] = Field(min_length=1)
    reference_solution_files: dict[str, str] = Field(min_length=1)
    verification_spec: dict[str, Any]
    track_workspace_payload: dict[str, Any] = Field(default_factory=dict)
    initial_logs: list[dict[str, str]] = Field(min_length=2, max_length=8)
    timeline_events: list[dict[str, Any]] = Field(min_length=2, max_length=5)

    @model_validator(mode="after")
    def _validate_structure(self) -> "StudioScenarioBundleContract":
        if self.track not in VALID_TRACKS:
            raise ValueError(f"Invalid track '{self.track}'.")
        expected_dims = set(TRACK_DEFAULT_RUBRICS[self.track].keys())
        if not self.rubric_weights or set(self.rubric_weights.keys()) != expected_dims:
            self.rubric_weights = dict(TRACK_DEFAULT_RUBRICS[self.track])
        total = round(sum(float(v) for v in self.rubric_weights.values()), 2)
        if total != 100.0 or any(float(v) <= 0 for v in self.rubric_weights.values()):
            self.rubric_weights = dict(TRACK_DEFAULT_RUBRICS[self.track])
        if not self.channel.startswith("#"):
            self.channel = "#" + self.channel.lstrip("#")
        return self


class _StudioLogEntry(BaseModel):
    timestamp: str = Field(min_length=8, max_length=40)
    level: Literal["INFO", "WARN", "ERROR"] = "WARN"
    service: str = Field(min_length=2, max_length=40)
    message: str = Field(min_length=10, max_length=220)


class _StudioTimelineEntry(BaseModel):
    at_seconds: int = Field(ge=0, le=3600)
    severity: Literal["info", "warning", "critical"] = "warning"
    title: str = Field(min_length=4, max_length=80)
    detail: str = Field(min_length=8, max_length=220)


class _CodeStudioAIDraft(BaseModel):
    """Strictly typed Gemini draft schema for code-verified tracks (swe, fde)."""

    title: str = Field(min_length=6, max_length=120)
    summary: str = Field(min_length=25, max_length=450)
    objective: str = Field(min_length=20, max_length=400)
    acceptance_criteria: list[str] = Field(min_length=2, max_length=5)
    channel: str = Field(min_length=3, max_length=40)
    module_path: str = Field(min_length=6, max_length=64)
    readme_markdown: str = Field(min_length=20, max_length=1200)
    starter_code: str = Field(min_length=40, max_length=4000)
    solution_code: str = Field(min_length=40, max_length=4000)
    unittest_code: str = Field(min_length=60, max_length=4000)
    design_keywords: list[str] = Field(min_length=2, max_length=8)
    comm_keywords: list[str] = Field(min_length=2, max_length=8)
    initial_logs: list[_StudioLogEntry] = Field(min_length=2, max_length=6)
    timeline_events: list[_StudioTimelineEntry] = Field(min_length=2, max_length=5)


class _DomainStudioAIDraft(BaseModel):
    """Strictly typed Gemini draft schema for non-code tracks (ml, pm, sales, devops)."""

    title: str = Field(min_length=6, max_length=120)
    summary: str = Field(min_length=25, max_length=450)
    objective: str = Field(min_length=20, max_length=400)
    acceptance_criteria: list[str] = Field(min_length=2, max_length=5)
    channel: str = Field(min_length=3, max_length=40)
    context_note: str = Field(min_length=20, max_length=400)
    design_keywords: list[str] = Field(min_length=2, max_length=8)
    comm_keywords: list[str] = Field(min_length=2, max_length=8)
    initial_logs: list[_StudioLogEntry] = Field(min_length=2, max_length=6)
    timeline_events: list[_StudioTimelineEntry] = Field(min_length=2, max_length=5)


def _code_draft_to_bundle(
    draft: _CodeStudioAIDraft,
    *,
    track: str,
    difficulty: Difficulty,
    tech_stack: str,
    topic: str,
) -> StudioScenarioBundleContract:
    base = build_studio_fallback_bundle(
        track=track,
        difficulty=difficulty,
        tech_stack=tech_stack,
        topic=topic,
    )
    mod_path = draft.module_path.strip().lstrip("/\\")
    if not mod_path.endswith(".py"):
        mod_path = f"{mod_path}.py"
    if not mod_path.startswith("src/"):
        mod_path = f"src/{mod_path.split('/')[-1]}"

    starter_files: dict[str, str] = {
        "README.md": draft.readme_markdown,
        mod_path: draft.starter_code,
    }
    solution_files: dict[str, str] = {
        "README.md": draft.readme_markdown,
        mod_path: draft.solution_code,
    }
    if track == "fde":
        starter_files["client_proposal.json"] = base.starter_files["client_proposal.json"]
        solution_files["client_proposal.json"] = base.reference_solution_files["client_proposal.json"]

    return StudioScenarioBundleContract(
        track=base.track,
        title=draft.title,
        difficulty=difficulty,
        summary=draft.summary,
        objective=draft.objective,
        acceptance_criteria=draft.acceptance_criteria,
        channel=draft.channel,
        sla_seconds=base.sla_seconds,
        burn_rate_per_min=base.burn_rate_per_min,
        rubric_weights=dict(base.rubric_weights),
        starter_files=starter_files,
        reference_solution_files=solution_files,
        verification_spec={
            "kind": "python_unittest",
            "required_file": mod_path,
            "test_code": draft.unittest_code,
            "design_keywords": draft.design_keywords,
            "comm_keywords": draft.comm_keywords,
        },
        track_workspace_payload=dict(base.track_workspace_payload),
        initial_logs=[
            {"id": f"log-{i + 1}", **entry.model_dump()}
            for i, entry in enumerate(draft.initial_logs)
        ],
        timeline_events=[
            {"id": f"evt-{i + 1}", **entry.model_dump()}
            for i, entry in enumerate(draft.timeline_events)
        ],
    )


def _domain_draft_to_bundle(
    draft: _DomainStudioAIDraft,
    *,
    track: str,
    difficulty: Difficulty,
    tech_stack: str,
    topic: str,
) -> StudioScenarioBundleContract:
    base = build_studio_fallback_bundle(
        track=track,
        difficulty=difficulty,
        tech_stack=tech_stack,
        topic=topic,
    )
    starter_files = dict(base.starter_files)
    starter_files["README.md"] = (
        f"# {draft.title}\n\n"
        f"{draft.summary}\n\n"
        f"- **Focus Context:** {draft.context_note}\n"
    )
    solution_files = dict(base.reference_solution_files)
    solution_files["README.md"] = starter_files["README.md"]
    ver_spec = dict(base.verification_spec)
    ver_spec["design_keywords"] = list(dict.fromkeys([*ver_spec.get("design_keywords", []), *draft.design_keywords]))[:10]
    ver_spec["comm_keywords"] = list(dict.fromkeys([*ver_spec.get("comm_keywords", []), *draft.comm_keywords]))[:10]

    return StudioScenarioBundleContract(
        track=base.track,
        title=draft.title,
        difficulty=difficulty,
        summary=draft.summary,
        objective=draft.objective,
        acceptance_criteria=draft.acceptance_criteria,
        channel=draft.channel,
        sla_seconds=base.sla_seconds,
        burn_rate_per_min=base.burn_rate_per_min,
        rubric_weights=dict(base.rubric_weights),
        starter_files=starter_files,
        reference_solution_files=solution_files,
        verification_spec=ver_spec,
        track_workspace_payload=dict(base.track_workspace_payload),
        initial_logs=[
            {"id": f"log-{i + 1}", **entry.model_dump()}
            for i, entry in enumerate(draft.initial_logs)
        ],
        timeline_events=[
            {"id": f"evt-{i + 1}", **entry.model_dump()}
            for i, entry in enumerate(draft.timeline_events)
        ],
    )


class StudioWorkflowState(TypedDict, total=False):
    scenario_id: str
    user_id: str
    track: str
    difficulty: str
    tech_stack: str
    topic: str
    brief: str
    raw_bundle: dict[str, Any]
    structural_passed: bool
    structural_checks: list[dict[str, Any]]
    audit_report: dict[str, Any]
    final_status: Literal["READY", "REJECTED"]
    validation_error: str
    attempts: int
    max_attempts: int


def _safe_rel_path(path: str) -> bool:
    if not path or path.startswith("/") or path.startswith("\\") or ":" in path:
        return False
    parts = re.split(r"[\\/]+", path)
    return not any(p in {"", ".", ".."} for p in parts)


def _inspect_python_ast(source: str, *, require_tests: bool = False) -> list[str]:
    errors: list[str] = []
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        return [f"SyntaxError line {exc.lineno}: {exc.msg}"]

    assert_count = 0
    found_test_class = False
    test_methods: list[str] = []

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root in BANNED_PYTHON_MODULES:
                    errors.append(f"Disallowed module import '{alias.name}'.")
        elif isinstance(node, ast.ImportFrom):
            root = (node.module or "").split(".")[0]
            if root in BANNED_PYTHON_MODULES:
                errors.append(f"Disallowed module import '{node.module}'.")
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in BANNED_PYTHON_CALLS:
                errors.append(f"Disallowed builtin call '{node.func.id}()'.")
            elif isinstance(node.func, ast.Attribute):
                attr = node.func.attr
                if attr in {"system", "popen"}:
                    errors.append(f"Disallowed OS process call '.{attr}()'.")
                if attr.startswith("assert"):
                    assert_count += 1
        elif isinstance(node, ast.Assert):
            if isinstance(node.test, ast.Constant) and node.test.value is True:
                errors.append("Trivial 'assert True' statement is not permitted.")
            else:
                assert_count += 1
        elif isinstance(node, ast.While):
            if isinstance(node.test, ast.Constant) and node.test.value is True:
                errors.append("Unbounded 'while True' loop is not permitted.")

        if isinstance(node, ast.ClassDef) and node.name == "VerificationTests":
            found_test_class = True
            for item in node.body:
                if isinstance(item, ast.FunctionDef) and item.name.startswith("test_"):
                    test_methods.append(item.name)

    if require_tests:
        if not found_test_class:
            errors.append("Test suite must define 'class VerificationTests(unittest.TestCase)'.")
        if len(test_methods) < 3:
            errors.append("Test suite must include at least 3 'test_*' methods.")
        if assert_count < 3:
            errors.append("Test suite must contain at least 3 meaningful assertions.")

    return errors


def _build_verification_config(bundle: StudioScenarioBundleContract) -> dict[str, Any]:
    spec = dict(bundle.verification_spec or {})
    if bundle.track in {"swe", "fde"}:
        test_code = str(spec.get("test_code") or "").strip()
        return {
            "kind": "python_unittest",
            "runner": "vercel-sandbox",
            "required_file": str(spec.get("required_file") or ""),
            "verification_script": test_code + _UNITTEST_JSON_FOOTER,
            "design_keywords": [str(k) for k in (spec.get("design_keywords") or [])][:10],
            "comm_keywords": [str(k) for k in (spec.get("comm_keywords") or [])][:10],
        }
    return {
        "kind": "structured_artifact_rules",
        "runner": f"{bundle.track}-deterministic",
        "checks": list(spec.get("checks") or []),
        "design_keywords": [str(k) for k in (spec.get("design_keywords") or [])][:10],
        "comm_keywords": [str(k) for k in (spec.get("comm_keywords") or [])][:10],
    }


def _build_initial_codebase(bundle: StudioScenarioBundleContract) -> dict[str, Any]:
    files_payload: dict[str, dict[str, str]] = {}
    for path, content in bundle.starter_files.items():
        lang = "python" if path.endswith(".py") else ("json" if path.endswith(".json") else "markdown")
        files_payload[path] = {"language": lang, "content": content}

    codebase: dict[str, Any] = {
        "task": {
            "channel": bundle.channel,
            "objective": bundle.objective,
            "acceptance_criteria": list(bundle.acceptance_criteria),
        },
        "files": files_payload,
        "timeline_events": list(bundle.timeline_events),
    }
    for key, val in (bundle.track_workspace_payload or {}).items():
        if key not in {"task", "files", "timeline_events"}:
            codebase[key] = val
    return codebase


def run_structural_and_ast_audit(
    bundle: StudioScenarioBundleContract,
) -> tuple[bool, list[dict[str, Any]]]:
    """Run mandatory structural, workspace-schema, and AST security checks."""
    checks: list[dict[str, Any]] = []

    all_paths = list(bundle.starter_files.keys()) + list(bundle.reference_solution_files.keys())
    paths_ok = all(_safe_rel_path(p) for p in all_paths) and bool(bundle.starter_files)
    checks.append(
        {
            "name": "safe_relative_paths",
            "passed": paths_ok,
            "detail": "" if paths_ok else "Every file path must be a safe relative path.",
        }
    )

    differs_ok = bundle.starter_files != bundle.reference_solution_files
    checks.append(
        {
            "name": "starter_differs_from_solution",
            "passed": differs_ok,
            "detail": "" if differs_ok else "Starter files cannot already match reference solution.",
        }
    )

    payload = bundle.track_workspace_payload or {}
    required_track_keys: dict[str, tuple[str, ...]] = {
        "swe": (),
        "ml": ("datasets", "candidate_models", "drift_metrics"),
        "pm": ("analytics_tables", "preset_queries", "roadmap_backlog"),
        "sales": ("cpq_catalog", "crm_pipeline"),
        "devops": ("topology", "grafana_metrics", "runbooks", "simulated_cli"),
        "fde": ("client_brief",),
    }
    missing = [k for k in required_track_keys[bundle.track] if not payload.get(k)]
    track_keys_ok = len(missing) == 0
    checks.append(
        {
            "name": "track_workspace_schema",
            "passed": track_keys_ok,
            "detail": "" if track_keys_ok else f"Missing required track keys: {missing}",
        }
    )

    json_errors: list[str] = []
    for src_name, file_map in (("starter", bundle.starter_files), ("solution", bundle.reference_solution_files)):
        for path, raw in file_map.items():
            if path.endswith(".json"):
                try:
                    parsed = json.loads(raw)
                    if not isinstance(parsed, dict):
                        json_errors.append(f"{src_name}:{path} must be a JSON object")
                except json.JSONDecodeError as exc:
                    json_errors.append(f"{src_name}:{path} invalid JSON: {exc.msg}")
    checks.append(
        {
            "name": "valid_json_artifacts",
            "passed": len(json_errors) == 0,
            "detail": "; ".join(json_errors),
        }
    )

    if bundle.track in {"swe", "fde"}:
        spec = bundle.verification_spec or {}
        req_file = str(spec.get("required_file") or "")
        test_code = str(spec.get("test_code") or "")
        req_ok = req_file in bundle.starter_files and req_file in bundle.reference_solution_files
        checks.append(
            {
                "name": "required_code_file_present",
                "passed": req_ok,
                "detail": "" if req_ok else f"Missing required_file '{req_file}' in starter/solution.",
            }
        )

        ast_errors: list[str] = []
        for fname, content in {**bundle.starter_files, **bundle.reference_solution_files}.items():
            if fname.endswith(".py"):
                ast_errors.extend(f"{fname}: {err}" for err in _inspect_python_ast(content))
        ast_errors.extend(f"verification_suite: {err}" for err in _inspect_python_ast(test_code, require_tests=True))
        checks.append(
            {
                "name": "python_ast_safety_and_tests",
                "passed": len(ast_errors) == 0,
                "detail": "; ".join(ast_errors[:4]),
            }
        )
    else:
        rules = (bundle.verification_spec or {}).get("checks")
        rules_ok = isinstance(rules, list) and len(rules) >= 4
        checks.append(
            {
                "name": "deterministic_artifact_rules",
                "passed": rules_ok,
                "detail": "" if rules_ok else "Require >=4 deterministic verification checks.",
            }
        )

    passed = all(c["passed"] for c in checks)
    return passed, checks


def build_studio_fallback_bundle(
    *,
    track: str,
    difficulty: Difficulty,
    tech_stack: str,
    topic: str,
) -> StudioScenarioBundleContract:
    """Build a crisp, plain-human technical scenario bundle tailored to track, stack, and topic."""
    stack_label = tech_stack.strip() or DEFAULT_TRACK_STACKS[track]
    topic_label = topic.strip() or DEFAULT_TRACK_TOPICS[track][difficulty]
    sla_seconds = DIFFICULTY_SLA_MINUTES[difficulty] * 60
    burn_rate = DIFFICULTY_BURN_RATE[difficulty]
    weights = dict(TRACK_DEFAULT_RUBRICS[track])
    slug = re.sub(r"[^a-z0-9]+", "_", topic_label.lower()).strip("_")[:24] or "service"

    if track == "swe":
        is_auth = any(k in topic_label.lower() for k in ("auth", "jwt", "token", "login", "session"))
        is_rate = any(k in topic_label.lower() for k in ("rate", "limit", "throttle", "quota"))
        if is_auth:
            return StudioScenarioBundleContract(
                track="swe",
                title=f"Fix Expired Token Refresh Handling ({stack_label})",
                difficulty=difficulty,
                summary=(
                    f"Users using {stack_label} are getting signed out mid-session when API clocks drift by a few seconds "
                    f"during {topic_label}. Fix the token validation window, keep signature checks strict, and explain the rollout."
                ),
                objective=(
                    f"Update src/auth_guard.py so valid tokens within bounded clock skew succeed while expired or forged tokens fail."
                ),
                acceptance_criteria=[
                    "Reject missing or unsigned tokens explicitly.",
                    "Allow bounded clock skew (<= 30 seconds) without accepting old tokens.",
                    "Post a plain summary of the fix and edge cases in #incident-auth.",
                ],
                channel="#incident-auth",
                sla_seconds=sla_seconds,
                burn_rate_per_min=burn_rate,
                rubric_weights=weights,
                starter_files={
                    "README.md": (
                        f"# Auth Session Bug ({stack_label})\n\n"
                        f"- **Topic:** {topic_label}\n"
                        f"- **Symptom:** Legitimate mobile requests fail with 401 right around token expiry under 10s clock drift.\n"
                    ),
                    "src/auth_guard.py": (
                        "import hmac\nimport hashlib\n\n"
                        "def verify_session_token(token: str, secret: str, now_ts: int, issued_at: int, expires_at: int, skew_seconds: int = 30) -> bool:\n"
                        "    # BUG: allows expired tokens when signature is valid and ignores future issued_at skew\n"
                        "    if not token or ':' not in token:\n"
                        "        return False\n"
                        "    payload, sig = token.rsplit(':', 1)\n"
                        "    expected = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()\n"
                        "    return hmac.compare_digest(expected, sig)\n"
                    ),
                    "tests/test_auth_guard.py": (
                        "import hashlib, hmac, unittest\nfrom src.auth_guard import verify_session_token\n\n"
                        "def sign(payload, secret):\n    return payload + ':' + hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()\n"
                    ),
                },
                reference_solution_files={
                    "README.md": (
                        f"# Auth Session Bug ({stack_label})\n\n"
                        f"- **Topic:** {topic_label}\n"
                        f"- **Symptom:** Legitimate mobile requests fail with 401 right around token expiry under 10s clock drift.\n"
                    ),
                    "src/auth_guard.py": (
                        "import hmac\nimport hashlib\n\n"
                        "def verify_session_token(token: str, secret: str, now_ts: int, issued_at: int, expires_at: int, skew_seconds: int = 30) -> bool:\n"
                        "    if not token or ':' not in token:\n"
                        "        return False\n"
                        "    if issued_at - skew_seconds > now_ts:\n"
                        "        return False\n"
                        "    if now_ts > expires_at + skew_seconds:\n"
                        "        return False\n"
                        "    payload, sig = token.rsplit(':', 1)\n"
                        "    expected = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()\n"
                        "    return hmac.compare_digest(expected, sig)\n"
                    ),
                    "tests/test_auth_guard.py": (
                        "import hashlib, hmac, unittest\nfrom src.auth_guard import verify_session_token\n\n"
                        "def sign(payload, secret):\n    return payload + ':' + hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()\n"
                    ),
                },
                verification_spec={
                    "kind": "python_unittest",
                    "required_file": "src/auth_guard.py",
                    "test_code": (
                        "import hashlib\nimport hmac\nimport unittest\n"
                        "from src.auth_guard import verify_session_token\n\n"
                        "def _tok(payload: str, secret: str) -> str:\n"
                        "    sig = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()\n"
                        "    return f'{payload}:{sig}'\n\n"
                        "class VerificationTests(unittest.TestCase):\n"
                        "    def test_accepts_valid_token(self):\n"
                        "        t = _tok('u1', 'sec')\n"
                        "        self.assertTrue(verify_session_token(t, 'sec', 100, 90, 200))\n\n"
                        "    def test_accepts_within_skew(self):\n"
                        "        t = _tok('u1', 'sec')\n"
                        "        self.assertTrue(verify_session_token(t, 'sec', 220, 90, 200, skew_seconds=30))\n\n"
                        "    def test_rejects_expired_beyond_skew(self):\n"
                        "        t = _tok('u1', 'sec')\n"
                        "        self.assertFalse(verify_session_token(t, 'sec', 260, 90, 200, skew_seconds=30))\n\n"
                        "    def test_rejects_bad_signature(self):\n"
                        "        t = _tok('u1', 'wrong')\n"
                        "        self.assertFalse(verify_session_token(t, 'sec', 100, 90, 200))\n"
                    ),
                    "design_keywords": ["skew", "expir", "hmac", "signature", "token"],
                    "comm_keywords": ["root cause", "auth", "skew", "expir", "fix"],
                },
                initial_logs=[
                    {"id": "log-1", "timestamp": "2026-12-28T09:00:00Z", "level": "WARN", "service": "auth-api", "message": "HTTP 401 spike on /v1/session/refresh near exp boundary"},
                    {"id": "log-2", "timestamp": "2026-12-28T09:00:08Z", "level": "ERROR", "service": "auth-audit", "message": "Expired token from stale mobile client accepted with old exp"},
                ],
                timeline_events=[
                    {"id": "evt-1", "at_seconds": 0, "severity": "critical", "title": "Auth 401 Alert", "detail": f"Support reports login drops on {stack_label}"},
                    {"id": "evt-2", "at_seconds": 120, "severity": "warning", "title": "Security Check", "detail": "Verify expired tokens past 30s skew are strictly denied."},
                ],
            )
        if is_rate:
            return StudioScenarioBundleContract(
                track="swe",
                title=f"Fix API Rate Limiter Window Calculation ({stack_label})",
                difficulty=difficulty,
                summary=(
                    f"Clients on {stack_label} are bypassing per-tenant request caps when timestamps cross window edges "
                    f"during {topic_label}. Fix the eviction check in src/service_limiter.py without breaking healthy traffic."
                ),
                objective="Fix src/service_limiter.py so expired timestamps are evicted cleanly per client key.",
                acceptance_criteria=[
                    "Allow requests under max_requests inside the active window.",
                    "Block requests once max_requests is reached and isolate limits per client_id.",
                    "Share root cause and fix status in #incident-ratelimit.",
                ],
                channel="#incident-ratelimit",
                sla_seconds=sla_seconds,
                burn_rate_per_min=burn_rate,
                rubric_weights=weights,
                starter_files={
                    "README.md": f"# Rate Limit Incident ({stack_label})\n\n- **Topic:** {topic_label}\n",
                    "src/service_limiter.py": (
                        "class TenantRateLimiter:\n"
                        "    def __init__(self, max_requests: int, window_seconds: float) -> None:\n"
                        "        self.max_requests = max_requests\n"
                        "        self.window_seconds = window_seconds\n"
                        "        self._hits: dict[str, list[float]] = {}\n\n"
                        "    def allow(self, client_id: str, now: float) -> bool:\n"
                        "        # BUG: stores global hits or never enforces max_requests properly\n"
                        "        bucket = self._hits.setdefault('global', [])\n"
                        "        bucket.append(now)\n"
                        "        return len(bucket) <= self.max_requests\n"
                    ),
                    "tests/test_service_limiter.py": "from src.service_limiter import TenantRateLimiter\n",
                },
                reference_solution_files={
                    "README.md": f"# Rate Limit Incident ({stack_label})\n\n- **Topic:** {topic_label}\n",
                    "src/service_limiter.py": (
                        "class TenantRateLimiter:\n"
                        "    def __init__(self, max_requests: int, window_seconds: float) -> None:\n"
                        "        self.max_requests = max_requests\n"
                        "        self.window_seconds = window_seconds\n"
                        "        self._hits: dict[str, list[float]] = {}\n\n"
                        "    def allow(self, client_id: str, now: float) -> bool:\n"
                        "        cutoff = now - self.window_seconds\n"
                        "        bucket = [ts for ts in self._hits.get(client_id, []) if ts > cutoff]\n"
                        "        if len(bucket) >= self.max_requests:\n"
                        "            self._hits[client_id] = bucket\n"
                        "            return False\n"
                        "        bucket.append(now)\n"
                        "        self._hits[client_id] = bucket\n"
                        "        return True\n"
                    ),
                    "tests/test_service_limiter.py": "from src.service_limiter import TenantRateLimiter\n",
                },
                verification_spec={
                    "kind": "python_unittest",
                    "required_file": "src/service_limiter.py",
                    "test_code": (
                        "import unittest\nfrom src.service_limiter import TenantRateLimiter\n\n"
                        "class VerificationTests(unittest.TestCase):\n"
                        "    def test_allows_up_to_limit(self):\n"
                        "        rl = TenantRateLimiter(2, 10.0)\n"
                        "        self.assertTrue(rl.allow('a', 1.0))\n"
                        "        self.assertTrue(rl.allow('a', 2.0))\n"
                        "        self.assertFalse(rl.allow('a', 3.0))\n\n"
                        "    def test_evicts_expired_hits(self):\n"
                        "        rl = TenantRateLimiter(2, 10.0)\n"
                        "        self.assertTrue(rl.allow('a', 0.0))\n"
                        "        self.assertTrue(rl.allow('a', 2.0))\n"
                        "        self.assertTrue(rl.allow('a', 11.0))\n\n"
                        "    def test_isolates_per_client(self):\n"
                        "        rl = TenantRateLimiter(1, 10.0)\n"
                        "        self.assertTrue(rl.allow('a', 1.0))\n"
                        "        self.assertFalse(rl.allow('a', 2.0))\n"
                        "        self.assertTrue(rl.allow('b', 2.0))\n"
                    ),
                    "design_keywords": ["window", "evict", "client", "limit", "cutoff"],
                    "comm_keywords": ["root cause", "rate limit", "bucket", "window", "fix"],
                },
                initial_logs=[
                    {"id": "log-1", "timestamp": "2026-12-28T09:05:00Z", "level": "WARN", "service": "edge-gateway", "message": "Tenant B hit false 429 due to shared bucket leak"},
                    {"id": "log-2", "timestamp": "2026-12-28T09:05:10Z", "level": "ERROR", "service": "rate-limiter", "message": "Expired timestamps never evicted after window boundary"},
                ],
                timeline_events=[
                    {"id": "evt-1", "at_seconds": 0, "severity": "critical", "title": "API 429 Spike", "detail": "Customers throttled across unrelated tenants."},
                    {"id": "evt-2", "at_seconds": 120, "severity": "warning", "title": "Support Update", "detail": "Confirm per-client bucket isolation before deploy."},
                ],
            )
        return StudioScenarioBundleContract(
            track="swe",
            title=f"Fix Service Timeout & Retry Idempotency ({topic_label[:45]})",
            difficulty=difficulty,
            summary=(
                f"Background jobs in {stack_label} are repeating side effects when requests retry during {topic_label}. "
                f"Deduplicate repeated event IDs safely and report your fix."
            ),
            objective="Update src/worker_service.py so duplicate event_id calls return the saved result once.",
            acceptance_criteria=[
                "Process a new event_id once and cache its outcome.",
                "Return the existing result when the same event_id retries.",
                "Post a short incident note in #incident-services.",
            ],
            channel="#incident-services",
            sla_seconds=sla_seconds,
            burn_rate_per_min=burn_rate,
            rubric_weights=weights,
            starter_files={
                "README.md": f"# Service Reliability Incident\n\n- **Stack:** {stack_label}\n- **Topic:** {topic_label}\n",
                "src/worker_service.py": (
                    "class ServiceProcessor:\n"
                    "    def __init__(self, downstream) -> None:\n"
                    "        self.downstream = downstream\n"
                    "        self._seen: dict[str, dict] = {}\n\n"
                    "    def handle(self, event_id: str, payload: dict) -> dict:\n"
                    "        # BUG: ignores _seen cache and invokes downstream on every retry\n"
                    "        result = self.downstream.execute(event_id, payload)\n"
                    "        return {'event_id': event_id, 'status': 'ok', 'result': result}\n"
                ),
                "tests/test_worker_service.py": "from src.worker_service import ServiceProcessor\n",
            },
            reference_solution_files={
                "README.md": f"# Service Reliability Incident\n\n- **Stack:** {stack_label}\n- **Topic:** {topic_label}\n",
                "src/worker_service.py": (
                    "class ServiceProcessor:\n"
                    "    def __init__(self, downstream) -> None:\n"
                    "        self.downstream = downstream\n"
                    "        self._seen: dict[str, dict] = {}\n\n"
                    "    def handle(self, event_id: str, payload: dict) -> dict:\n"
                    "        if event_id in self._seen:\n"
                    "            return self._seen[event_id]\n"
                    "        result = self.downstream.execute(event_id, payload)\n"
                    "        record = {'event_id': event_id, 'status': 'ok', 'result': result}\n"
                    "        self._seen[event_id] = record\n"
                    "        return record\n"
                ),
                "tests/test_worker_service.py": "from src.worker_service import ServiceProcessor\n",
            },
            verification_spec={
                "kind": "python_unittest",
                "required_file": "src/worker_service.py",
                "test_code": (
                    "import unittest\nfrom src.worker_service import ServiceProcessor\n\n"
                    "class FakeDownstream:\n"
                    "    def __init__(self): self.calls = 0\n"
                    "    def execute(self, eid, payload): self.calls += 1; return {'eid': eid, **payload}\n\n"
                    "class VerificationTests(unittest.TestCase):\n"
                    "    def test_executes_once(self):\n"
                    "        d = FakeDownstream()\n        p = ServiceProcessor(d)\n"
                    "        out = p.handle('e-1', {'v': 10})\n"
                    "        self.assertEqual(d.calls, 1)\n        self.assertEqual(out['event_id'], 'e-1')\n\n"
                    "    def test_deduplicates_retry(self):\n"
                    "        d = FakeDownstream()\n        p = ServiceProcessor(d)\n"
                    "        r1 = p.handle('e-2', {'v': 5})\n        r2 = p.handle('e-2', {'v': 99})\n"
                    "        self.assertEqual(d.calls, 1)\n        self.assertEqual(r1, r2)\n\n"
                    "    def test_distinct_ids_execute(self):\n"
                    "        d = FakeDownstream()\n        p = ServiceProcessor(d)\n"
                    "        p.handle('e-a', {'v': 1})\n        p.handle('e-b', {'v': 2})\n"
                    "        self.assertEqual(d.calls, 2)\n"
                ),
                "design_keywords": ["idempoten", "retry", "cache", "duplicate", "event_id"],
                "comm_keywords": ["root cause", "retry", "duplicate", "idempoten", "fix"],
            },
            initial_logs=[
                {"id": "log-1", "timestamp": "2026-12-28T09:10:00Z", "level": "WARN", "service": f"{slug}-api", "message": "Timeout on downstream RPC; job retrying"},
                {"id": "log-2", "timestamp": "2026-12-28T09:10:04Z", "level": "ERROR", "service": f"{slug}-worker", "message": "Duplicate downstream side effect recorded for event_id=e-101"},
            ],
            timeline_events=[
                {"id": "evt-1", "at_seconds": 0, "severity": "critical", "title": "Duplicate Worker Execution", "detail": f"Retries spiking on {stack_label}"},
                {"id": "evt-2", "at_seconds": 120, "severity": "warning", "title": "Lead Check-In", "detail": "Verify cached response preserves original payload."},
            ],
        )

    if track == "fde":
        return StudioScenarioBundleContract(
            track="fde",
            title=f"Client Adapter Integration: {topic_label[:48]}",
            difficulty=difficulty,
            summary=(
                f"A banking integration partner using {stack_label} is failing live checks on {topic_label}. "
                f"Update src/webhook_adapter.py to handle both legacy and v2 fields and document the rollout in client_proposal.json."
            ),
            objective="Validate signatures cleanly, support both payload formats, and summarize the client rollout plan.",
            acceptance_criteria=[
                "Verify HMAC-SHA256 signatures against primary or secondary secret with hmac.compare_digest.",
                "Normalize legacy and v2 event payloads cleanly.",
                "Complete client_proposal.json and post an update in #fde-client-ops.",
            ],
            channel="#fde-client-ops",
            sla_seconds=sla_seconds,
            burn_rate_per_min=burn_rate,
            rubric_weights=weights,
            starter_files={
                "src/webhook_adapter.py": (
                    "import hmac, hashlib\nfrom typing import Any\n\n"
                    "class WebhookAdapter:\n"
                    "    def __init__(self, primary_secret: str, secondary_secret: str | None = None) -> None:\n"
                    "        self.primary_secret = primary_secret\n"
                    "        self.secondary_secret = secondary_secret\n\n"
                    "    def verify_signature(self, payload: bytes, sig_header: str) -> bool:\n"
                    "        return bool(sig_header)\n\n"
                    "    def normalize_payload(self, body: dict[str, Any]) -> dict[str, Any]:\n"
                    "        return {'event_id': body['event_id'], 'amount_cents': int(body['amount_cents'])}\n"
                ),
                "client_proposal.json": json.dumps(
                    {
                        "architecture_summary": "",
                        "cutover_strategy": "big_bang",
                        "dual_secret_rotation_plan": "",
                        "stakeholder_next_step": "",
                    },
                    indent=2,
                ),
                "tests/test_webhook_adapter.py": "from src.webhook_adapter import WebhookAdapter\n",
            },
            reference_solution_files={
                "src/webhook_adapter.py": (
                    "import hmac, hashlib\nfrom typing import Any\n\n"
                    "class WebhookAdapter:\n"
                    "    def __init__(self, primary_secret: str, secondary_secret: str | None = None) -> None:\n"
                    "        self.primary_secret = primary_secret\n"
                    "        self.secondary_secret = secondary_secret\n\n"
                    "    def verify_signature(self, payload: bytes, sig_header: str) -> bool:\n"
                    "        if not sig_header or not sig_header.startswith('sha256='):\n"
                    "            return False\n"
                    "        provided = sig_header.split('=', 1)[1]\n"
                    "        secrets = [s for s in (self.primary_secret, self.secondary_secret) if s]\n"
                    "        return any(\n"
                    "            hmac.compare_digest(hmac.new(s.encode(), payload, hashlib.sha256).hexdigest(), provided)\n"
                    "            for s in secrets\n"
                    "        )\n\n"
                    "    def normalize_payload(self, body: dict[str, Any]) -> dict[str, Any]:\n"
                    "        eid = body.get('event_id') or body.get('txn_ref')\n"
                    "        amt = body.get('amount_cents') if 'amount_cents' in body else body.get('amt_cents')\n"
                    "        return {'event_id': str(eid), 'amount_cents': int(amt)}\n"
                ),
                "client_proposal.json": json.dumps(
                    {
                        "architecture_summary": f"Zero-downtime adapter using {stack_label} with dual-secret SHA-256 HMAC and legacy schema normalization.",
                        "cutover_strategy": "canary_rolling",
                        "dual_secret_rotation_plan": "Verify primary and secondary secrets concurrently for 24h before retiring legacy secret.",
                        "stakeholder_next_step": "Run UAT replay check with partner engineering lead before cutover window.",
                    },
                    indent=2,
                ),
                "tests/test_webhook_adapter.py": "from src.webhook_adapter import WebhookAdapter\n",
            },
            verification_spec={
                "kind": "python_unittest",
                "required_file": "src/webhook_adapter.py",
                "test_code": (
                    "import hashlib, hmac, unittest\nfrom src.webhook_adapter import WebhookAdapter\n\n"
                    "class VerificationTests(unittest.TestCase):\n"
                    "    def test_verifies_primary_secret(self):\n"
                    "        a = WebhookAdapter('new', 'old')\n"
                    "        raw = b'{\"event_id\":\"1\"}'\n"
                    "        sig = 'sha256=' + hmac.new(b'new', raw, hashlib.sha256).hexdigest()\n"
                    "        self.assertTrue(a.verify_signature(raw, sig))\n\n"
                    "    def test_verifies_secondary_secret(self):\n"
                    "        a = WebhookAdapter('new', 'old')\n"
                    "        raw = b'{\"txn_ref\":\"2\"}'\n"
                    "        sig = 'sha256=' + hmac.new(b'old', raw, hashlib.sha256).hexdigest()\n"
                    "        self.assertTrue(a.verify_signature(raw, sig))\n\n"
                    "    def test_rejects_tampered_and_normalizes(self):\n"
                    "        a = WebhookAdapter('new')\n"
                    "        self.assertFalse(a.verify_signature(b'x', 'sha256=deadbeef'))\n"
                    "        out = a.normalize_payload({'txn_ref': 't9', 'amt_cents': 500})\n"
                    "        self.assertEqual(out['event_id'], 't9')\n        self.assertEqual(out['amount_cents'], 500)\n"
                ),
                "design_keywords": ["hmac", "rotation", "legacy", "canary"],
                "comm_keywords": ["client", "hmac", "cutover", "rotation"],
            },
            track_workspace_payload={
                "client_brief": {
                    "client_name": "Northbridge Bank",
                    "executive_sponsor": "Claire Novak (VP Payments)",
                    "technical_contact": "Arjun Mehta (Integration Lead)",
                    "go_live_window": "Friday 22:00 UTC",
                    "requirements": [
                        f"Use {stack_label} for constant-time SHA-256 verification.",
                        "Support dual-secret key rotation during zero-downtime migration.",
                        f"Address {topic_label} in rollout summary.",
                    ],
                }
            },
            initial_logs=[
                {"id": "log-1", "timestamp": "2026-12-28T10:00:00Z", "level": "ERROR", "service": "fde-adapter", "message": "KeyError normalizing legacy partner payload"},
                {"id": "log-2", "timestamp": "2026-12-28T10:00:12Z", "level": "WARN", "service": "security-gate", "message": "Secondary rotation key rejected during UAT"},
            ],
            timeline_events=[
                {"id": "evt-1", "at_seconds": 0, "severity": "critical", "title": "UAT Blocker", "detail": "Legacy client events failing adapter ingestion."},
                {"id": "evt-2", "at_seconds": 120, "severity": "warning", "title": "Go-Live Check", "detail": "Confirm cutover plan in #fde-client-ops."},
            ],
        )

    if track == "ml":
        starter_exp = {
            "selected_model": "baseline-v1",
            "calibration_method": "none",
            "decision_threshold": 0.9,
            "validation_split": "random_shuffle",
            "primary_metric": "accuracy",
            "hypothesis": "",
        }
        starter_prod = {
            "rollout_mode": "direct_100",
            "canary_percent": 100,
            "rollback_psi_threshold": 0.9,
            "max_p99_latency_ms": 120,
            "shadow_logging": False,
        }
        sol_exp = {
            "selected_model": "calibrated-gbdt-v2",
            "calibration_method": "isotonic",
            "decision_threshold": 0.45,
            "validation_split": "time_based_out_of_time",
            "primary_metric": "pr_auc",
            "hypothesis": f"Recent drift in {topic_label} degraded baseline calibration; isotonic GBDT recovers PR-AUC within latency budget.",
        }
        sol_prod = {
            "rollout_mode": "canary",
            "canary_percent": 15,
            "rollback_psi_threshold": 0.25,
            "max_p99_latency_ms": 25,
            "shadow_logging": True,
        }
        return StudioScenarioBundleContract(
            track="ml",
            title=f"Fix Model Drift & Calibration ({topic_label[:42]})",
            difficulty=difficulty,
            summary=(
                f"Live predictions on {stack_label} lost accuracy after {topic_label}. "
                f"Compare candidate models, set calibration and time-based validation, and add safe canary limits."
            ),
            objective="Pick a calibrated low-latency model, configure time-based validation, and set strict canary guardrails.",
            acceptance_criteria=[
                "Inspect baseline vs live feature splits and drift metrics.",
                "Select calibrated-gbdt-v2 with isotonic calibration and time-based validation.",
                "Configure <=25% canary rollout, <=0.30 PSI rollback, and shadow logging.",
            ],
            channel="#ml-model-ops",
            sla_seconds=sla_seconds,
            burn_rate_per_min=burn_rate,
            rubric_weights=weights,
            starter_files={
                "experiment_plan.json": json.dumps(starter_exp, indent=2),
                "production_readiness.json": json.dumps(starter_prod, indent=2),
            },
            reference_solution_files={
                "experiment_plan.json": json.dumps(sol_exp, indent=2),
                "production_readiness.json": json.dumps(sol_prod, indent=2),
            },
            verification_spec={
                "kind": "structured_artifact_rules",
                "checks": [
                    {"name": "valid_experiment_and_prod_json", "kind": "json_pair", "files": ["experiment_plan.json", "production_readiness.json"]},
                    {"name": "calibrated_model_selected", "kind": "field_equals", "file": "experiment_plan.json", "path": "selected_model", "expected": "calibrated-gbdt-v2"},
                    {"name": "temporal_validation_split", "kind": "field_contains_any", "file": "experiment_plan.json", "path": "validation_split", "tokens": ["time", "temporal", "out_of_time"]},
                    {"name": "canary_rollout_guardrails", "kind": "field_range", "file": "production_readiness.json", "path": "canary_percent", "min_val": 1, "max_val": 25},
                    {"name": "shadow_logging_enabled", "kind": "field_true", "file": "production_readiness.json", "path": "shadow_logging"},
                ],
                "design_keywords": ["calibrat", "drift", "canary", "psi"],
                "comm_keywords": ["drift", "calibrat", "canary", "rollback"],
            },
            track_workspace_payload={
                "datasets": {
                    "training_baseline": {
                        "label": "Training Holdout",
                        "rows": [
                            {"row_id": "tr-1", "feature_score": 0.82, "latency_ms": 11, "missing_ratio": 0.01, "target": 1},
                            {"row_id": "tr-2", "feature_score": 0.24, "latency_ms": 12, "missing_ratio": 0.02, "target": 0},
                        ],
                    },
                    "production_live": {
                        "label": "Production Window (Last 24h)",
                        "rows": [
                            {"row_id": "pr-1", "feature_score": 0.41, "latency_ms": 19, "missing_ratio": 0.38, "target": 1},
                            {"row_id": "pr-2", "feature_score": 0.39, "latency_ms": 21, "missing_ratio": 0.41, "target": 0},
                        ],
                    },
                },
                "candidate_models": [
                    {"id": "baseline-v1", "name": "Legacy Model (v1)", "pr_auc": 0.72, "recall_at_5fpr": 0.58, "brier_score": 0.21, "p99_latency_ms": 18, "shift_resilience": "Low", "notes": "Uncalibrated under missing features"},
                    {"id": "calibrated-gbdt-v2", "name": f"Calibrated GBDT ({stack_label})", "pr_auc": 0.89, "recall_at_5fpr": 0.85, "brier_score": 0.06, "p99_latency_ms": 14, "shift_resilience": "High", "notes": "Passes 30ms SLA with isotonic calibration"},
                ],
                "drift_metrics": {
                    "evaluation_window": "Last 24h vs Baseline",
                    "baseline_pr_auc": 0.88,
                    "current_pr_auc": 0.72,
                    "baseline_ece": 0.03,
                    "current_ece": 0.16,
                    "features": [
                        {"feature": "missing_ratio", "psi": 0.46, "status": "CRITICAL", "summary": f"Telemetry gap during {topic_label}"},
                        {"feature": "feature_score", "psi": 0.24, "status": "WARNING", "summary": "Distribution shifted lower post-release"},
                    ],
                },
            },
            initial_logs=[
                {"id": "log-1", "timestamp": "2026-12-28T09:30:00Z", "level": "ERROR", "service": "ml-monitor", "message": "Calibration ECE climbed from 0.03 to 0.16"},
                {"id": "log-2", "timestamp": "2026-12-28T09:30:10Z", "level": "WARN", "service": "feature-store", "message": "missing_ratio PSI crossed 0.40 threshold"},
            ],
            timeline_events=[
                {"id": "evt-1", "at_seconds": 0, "severity": "critical", "title": "Model Drift Alert", "detail": f"PSI alert triggered for {topic_label}"},
                {"id": "evt-2", "at_seconds": 120, "severity": "warning", "title": "Latency Gate", "detail": "Candidate model must stay below 30ms p99 latency."},
            ],
        )

    if track == "pm":
        starter_prd = {
            "problem_statement": "",
            "sql_evidence_summary": "",
            "user_stories": [],
            "north_star_metric": "",
            "guardrail_metrics": [],
        }
        starter_roadmap = {
            "prioritization_framework": "adhoc",
            "columns": {"now": ["feat-nice-to-have"], "next": ["feat-fix-core"], "later": []},
            "rice_rationale": "",
        }
        sol_prd = {
            "problem_statement": f"Conversion dropped cleanly because of {topic_label} affecting new self-serve teams.",
            "sql_evidence_summary": "Funnel table shows 58% step drop at step 2 with rising time-to-value.",
            "user_stories": [
                {"role": "New user", "goal": "complete initial setup without blocker steps", "acceptance_criteria": "Given a verified email, When creating workspace, Then onboarding loads in under 5s."},
                {"role": "Admin", "goal": "apply team policy only when inviting peers", "acceptance_criteria": "Given >=3 teammates invited, When configuring SSO, Then enforcement toggles cleanly."},
            ],
            "north_star_metric": "Day-7 Workspace Activation Rate",
            "guardrail_metrics": ["Support ticket rate per signup", "Enterprise SSO policy compliance"],
        }
        sol_roadmap = {
            "prioritization_framework": "RICE",
            "columns": {"now": ["feat-fix-core"], "next": ["feat-guided-tips"], "later": ["feat-nice-to-have"]},
            "rice_rationale": "RICE places core onboarding fix first cleanly inside the 2-item sprint cap.",
        }
        return StudioScenarioBundleContract(
            track="pm",
            title=f"Fix Product Funnel Drop: {topic_label[:42]}",
            difficulty=difficulty,
            summary=(
                f"Analytics on {stack_label} show a sharp signup drop tied to {topic_label}. "
                f"Run SQL checks in DuckDB, reprioritize the backlog with RICE, and draft a clear PRD."
            ),
            objective="Identify the funnel bottleneck in SQL, prioritize the highest-RICE fix in Now, and write a testable PRD.",
            acceptance_criteria=[
                "Query analytics tables to pinpoint the bottleneck step.",
                "Use RICE prioritization with feat-fix-core in Now (max 2 items).",
                "Write >=2 user stories with acceptance criteria and guardrail metrics.",
            ],
            channel="#pm-product-ops",
            sla_seconds=sla_seconds,
            burn_rate_per_min=burn_rate,
            rubric_weights=weights,
            starter_files={
                "prd_document.json": json.dumps(starter_prd, indent=2),
                "roadmap_plan.json": json.dumps(starter_roadmap, indent=2),
            },
            reference_solution_files={
                "prd_document.json": json.dumps(sol_prd, indent=2),
                "roadmap_plan.json": json.dumps(sol_roadmap, indent=2),
            },
            verification_spec={
                "kind": "structured_artifact_rules",
                "checks": [
                    {"name": "valid_pm_json", "kind": "json_pair", "files": ["prd_document.json", "roadmap_plan.json"]},
                    {"name": "problem_and_sql_evidence", "kind": "field_min_len", "file": "prd_document.json", "path": "problem_statement", "min_len": 25},
                    {"name": "two_user_stories", "kind": "field_min_len", "file": "prd_document.json", "path": "user_stories", "min_len": 2},
                    {"name": "rice_prioritization", "kind": "pm_now_includes", "file": "roadmap_plan.json", "required_item": "feat-fix-core", "max_now": 2},
                    {"name": "north_star_and_guardrails", "kind": "field_min_len", "file": "prd_document.json", "path": "guardrail_metrics", "min_len": 2},
                ],
                "design_keywords": ["rice", "funnel", "cohort", "guardrail"],
                "comm_keywords": ["funnel", "rice", "activation", "prd"],
            },
            track_workspace_payload={
                "analytics_tables": {
                    "funnel_steps": [
                        {"step_order": 1, "step_name": "signup_started", "drop_pct": 5.0, "median_sec": 30},
                        {"step_order": 2, "step_name": slug, "drop_pct": 58.0, "median_sec": 920},
                        {"step_order": 3, "step_name": "first_value_reached", "drop_pct": 7.5, "median_sec": 120},
                    ]
                },
                "preset_queries": [
                    {"id": "q-funnel", "label": "Funnel Bottleneck", "sql": "SELECT step_order, step_name, drop_pct, median_sec FROM funnel_steps ORDER BY drop_pct DESC;"}
                ],
                "roadmap_backlog": [
                    {"id": "feat-fix-core", "title": f"Remove Friction in {topic_label[:40]}", "owner_team": "Growth", "reach": 1100, "impact": 3.0, "confidence": 0.9, "effort": 2.0, "summary": "Fixes primary drop-off step"},
                    {"id": "feat-guided-tips", "title": "Add Inline Setup Checklist", "owner_team": "Onboarding", "reach": 700, "impact": 2.0, "confidence": 0.8, "effort": 2.0, "summary": "Helps users finish first workflow"},
                    {"id": "feat-nice-to-have", "title": "Custom Workspace Themes", "owner_team": "UI", "reach": 150, "impact": 1.0, "confidence": 0.7, "effort": 3.0, "summary": "Cosmetic polish with low activation impact"},
                ],
            },
            initial_logs=[
                {"id": "log-1", "timestamp": "2026-12-28T09:40:00Z", "level": "WARN", "service": "analytics-etl", "message": "Self-serve Day-7 activation fell below 25% target"},
                {"id": "log-2", "timestamp": "2026-12-28T09:40:15Z", "level": "INFO", "service": "support-ops", "message": f"User interviews cite friction on {topic_label}"},
            ],
            timeline_events=[
                {"id": "evt-1", "at_seconds": 0, "severity": "warning", "title": "Activation Drop Alert", "detail": "Exec review requested before weekly planning."},
                {"id": "evt-2", "at_seconds": 120, "severity": "warning", "title": "Engineering Capacity Cap", "detail": "Sprint cap is strictly 2 items in Now."},
            ],
        )

    if track == "sales":
        starter_quote = {
            "account": "HarborPay Enterprise",
            "seats": 60,
            "term_months": 12,
            "discount_pct": 30,
            "include_soc2_package": False,
            "include_implementation": False,
            "payment_terms": "Net 90",
            "close_plan_next_step": "",
        }
        sol_quote = {
            "account": "HarborPay Enterprise",
            "seats": 100,
            "term_months": 12,
            "discount_pct": 12,
            "include_soc2_package": True,
            "include_implementation": True,
            "payment_terms": "Net 30",
            "close_plan_next_step": "Joint security + legal sign-off call on Thursday",
        }
        starter_strat = {"stage": "Negotiation", "meddic_metrics": "", "economic_buyer": "", "decision_criteria": "", "champion": "", "identified_pain": "", "discovery_notes": ""}
        sol_strat = {
            "stage": "Negotiation",
            "meddic_metrics": "$180k/yr manual audit cost saved",
            "economic_buyer": "CFO Priya Shah",
            "decision_criteria": "SOC2 Type II, SAML SSO, margin compliance",
            "champion": "VP Eng David Kim",
            "identified_pain": f"Blocked on {topic_label}",
            "discovery_notes": "Aligned on 12% volume discount with Net 30 annual upfront.",
        }
        return StudioScenarioBundleContract(
            track="sales",
            title=f"Enterprise Renewal: {topic_label[:42]}",
            difficulty=difficulty,
            summary=(
                f"Buyer asks for a steep discount while raising blockers around {topic_label} ({stack_label}). "
                f"Build a margin-safe quote in CPQ, document MEDDIC, and write a crisp follow-up email."
            ),
            objective="Configure >=100 seats with <=15% discount and >=72% gross margin, complete MEDDIC, and write buyer email.",
            acceptance_criteria=[
                "Keep CPQ discount <= 15% and gross margin >= 72% with SOC2 package included.",
                "Fill all MEDDIC fields cleanly in deal_strategy.json.",
                "Write a clear buyer email proposing a mutual close plan.",
            ],
            channel="#deal-enterprise-room",
            sla_seconds=sla_seconds,
            burn_rate_per_min=burn_rate,
            rubric_weights=weights,
            starter_files={
                "cpq_quote.json": json.dumps(starter_quote, indent=2),
                "deal_strategy.json": json.dumps(starter_strat, indent=2),
                "customer_email.txt": "Subject: Renewal Follow-Up\n\nHi team,\n[Draft pricing and security response.]\n",
            },
            reference_solution_files={
                "cpq_quote.json": json.dumps(sol_quote, indent=2),
                "deal_strategy.json": json.dumps(sol_strat, indent=2),
                "customer_email.txt": (
                    f"Subject: HarborPay 100-Seat Renewal & {topic_label}\n\n"
                    "Hi Priya and David,\n\nWe can offer a 12% expansion discount at 100 seats with Net 30 terms "
                    "and include our SOC2 Type II + SAML SSO compliance package. Let's hold our mutual close check-in on Thursday.\n"
                ),
            },
            verification_spec={
                "kind": "structured_artifact_rules",
                "checks": [
                    {"name": "valid_sales_json", "kind": "json_pair", "files": ["cpq_quote.json", "deal_strategy.json"]},
                    {"name": "cpq_margin_guard", "kind": "cpq_margin_guard", "file": "cpq_quote.json"},
                    {"name": "meddic_complete", "kind": "field_min_len", "file": "deal_strategy.json", "path": "economic_buyer", "min_len": 4},
                    {"name": "email_has_close_plan", "kind": "text_contains_any", "file": "customer_email.txt", "min_len": 40, "tokens": ["soc2", "discount", "close", "thursday", "plan"]},
                ],
                "design_keywords": ["margin", "discount", "meddic", "soc2"],
                "comm_keywords": ["margin", "meddic", "discount", "close"],
            },
            track_workspace_payload={
                "cpq_catalog": {
                    "list_seat_annual_usd": 1000,
                    "cost_per_seat_annual_usd": 190,
                    "min_seats": 100,
                    "max_discount_pct": 15,
                    "min_gross_margin_pct": 72,
                    "soc2_package_annual_usd": 5000,
                    "soc2_package_cost_usd": 1000,
                    "implementation_fee_usd": 6000,
                    "implementation_cost_usd": 2500,
                },
                "crm_pipeline": [
                    {
                        "id": "opp-harbor-100",
                        "account": "HarborPay Enterprise",
                        "stage": "Negotiation",
                        "arr_potential_usd": 105000,
                        "target_seats": 100,
                        "champion": "David Kim (VP Eng)",
                        "economic_buyer": "Priya Shah (CFO)",
                        "blockers": [f"Security/Procurement review on {topic_label}", "Requests 30% discount"],
                        "is_primary": True,
                    }
                ],
            },
            initial_logs=[
                {"id": "log-1", "timestamp": "2026-12-28T09:50:00Z", "level": "WARN", "service": "deal-desk", "message": "30% discount quote breaches 72% gross margin floor"},
                {"id": "log-2", "timestamp": "2026-12-28T09:50:12Z", "level": "INFO", "service": "crm-notes", "message": f"Buyer raised concern on {topic_label}"},
            ],
            timeline_events=[
                {"id": "evt-1", "at_seconds": 0, "severity": "warning", "title": "Deal Desk Margin Alert", "detail": "Discount > 15% requires executive override."},
                {"id": "evt-2", "at_seconds": 120, "severity": "warning", "title": "CISO Security Review", "detail": "Attach SOC2 compliance package to unblock sign-off."},
            ],
        )

    # Default: devops
    starter_rem = {
        "root_cause_component": "unknown",
        "oom_memory_limit_mi": 512,
        "hpa_min_replicas": 1,
        "terraform_lock_action": "wait",
        "automation_guardrail": "",
        "promql_alert_expr": "",
        "alert_threshold_pct": 99,
    }
    sol_rem = {
        "root_cause_component": "checkout-api",
        "oom_memory_limit_mi": 1024,
        "hpa_min_replicas": 3,
        "terraform_lock_action": "force_unlock_stale_verified",
        "automation_guardrail": "Pre-deploy CI rollback check & stale lock cleanup",
        "promql_alert_expr": "container_memory_working_set_bytes / kube_pod_container_resource_limits > 0.85",
        "alert_threshold_pct": 85,
    }
    starter_pm = {"incident_summary": "", "root_cause": "", "blameless_tone_confirmed": False, "mitigation_steps": "", "action_items": []}
    sol_pm = {
        "incident_summary": f"Production outage caused by {topic_label} on {stack_label}.",
        "root_cause": "Memory limit 512Mi caused OOMKill while stale CI lock blocked recovery.",
        "blameless_tone_confirmed": True,
        "mitigation_steps": "Raised memory to 1024Mi, cleared verified stale lock, added PromQL alert.",
        "action_items": ["Add memory limit CI check", "Enforce PromQL 85% alert threshold"],
    }
    return StudioScenarioBundleContract(
        track="devops",
        title=f"Triage Cluster Outage: {topic_label[:44]}",
        difficulty=difficulty,
        summary=(
            f"Services running on {stack_label} are degraded due to {topic_label}. "
            f"Inspect telemetry, set safe resource limits and alerts, and write a blameless post-mortem."
        ),
        objective="Raise memory limits >=1024Mi, configure a PromQL alert, and author a blameless postmortem.",
        acceptance_criteria=[
            "Set oom_memory_limit_mi >= 1024 and hpa_min_replicas >= 2.",
            "Write a PromQL alert expression with threshold <= 90%.",
            "Complete blameless postmortem.json with >= 2 concrete action items.",
        ],
        channel="#sre-sev1-channel",
        sla_seconds=sla_seconds,
        burn_rate_per_min=burn_rate,
        rubric_weights=weights,
        starter_files={
            "remediation_plan.json": json.dumps(starter_rem, indent=2),
            "postmortem.json": json.dumps(starter_pm, indent=2),
        },
        reference_solution_files={
            "remediation_plan.json": json.dumps(sol_rem, indent=2),
            "postmortem.json": json.dumps(sol_pm, indent=2),
        },
        verification_spec={
            "kind": "structured_artifact_rules",
            "checks": [
                {"name": "valid_devops_json", "kind": "json_pair", "files": ["remediation_plan.json", "postmortem.json"]},
                {"name": "memory_limit_sized", "kind": "field_range", "file": "remediation_plan.json", "path": "oom_memory_limit_mi", "min_val": 1024, "max_val": 8192},
                {"name": "promql_alert_defined", "kind": "field_min_len", "file": "remediation_plan.json", "path": "promql_alert_expr", "min_len": 15},
                {"name": "blameless_postmortem_done", "kind": "field_true", "file": "postmortem.json", "path": "blameless_tone_confirmed"},
                {"name": "two_action_items", "kind": "field_min_len", "file": "postmortem.json", "path": "action_items", "min_len": 2},
            ],
            "design_keywords": ["1024", "promql", "rollback", "oom"],
            "comm_keywords": ["root cause", "oom", "1024", "postmortem", "alert"],
        },
        track_workspace_payload={
            "topology": [
                {"id": "n-api", "name": "core-service-pod", "kind": "Deployment", "status": "CRITICAL", "detail": f"CrashLoopBackOff / degraded ({topic_label})"},
                {"id": "n-ing", "name": "edge-ingress", "kind": "LoadBalancer", "status": "DEGRADED", "detail": "Elevated 5xx upstream errors"},
            ],
            "grafana_metrics": [
                {"id": "m-1", "panel": "container_memory_working_set_bytes", "current": "511Mi / 512Mi", "baseline": "280Mi / 1024Mi", "pct": 99, "severity": "CRITICAL"},
                {"id": "m-2", "panel": "http_requests_5xx_rate", "current": "28.4%", "baseline": "0.1%", "pct": 65, "severity": "CRITICAL"},
            ],
            "runbooks": [
                {"id": "RB-101", "title": "Fix Pod OOMKill & Lock Recovery", "steps": ["Check kubectl pods & top", "Raise memory limit >= 1024Mi", "Add 85% memory alert"]},
            ],
            "simulated_cli": {
                "kubectl get pods": "NAME                     READY   STATUS             RESTARTS\ncore-service-pod-9x1a    0/1     CrashLoopBackOff   9",
                "terraform lock-info": "Lock ID: tf-lock-prod-44 (STALE)",
            },
        },
        initial_logs=[
            {"id": "log-1", "timestamp": "2026-12-28T09:55:00Z", "level": "ERROR", "service": "kubelet", "message": "Pod core-service-pod killed (OOMKilled exit 137)"},
            {"id": "log-2", "timestamp": "2026-12-28T09:55:10Z", "level": "WARN", "service": "ci-deploy", "message": "Terraform state lock prevented automated rollback"},
        ],
        timeline_events=[
            {"id": "evt-1", "at_seconds": 0, "severity": "critical", "title": "SEV-1 PagerDuty", "detail": f"Cluster alert on {stack_label}"},
            {"id": "evt-2", "at_seconds": 120, "severity": "warning", "title": "Postmortem Policy", "detail": "Require blameless root cause and >=2 follow-up actions."},
        ],
    )


async def generate_and_audit_studio_scenario(
    client: Any,
    user: AuthenticatedUser,
    *,
    track: str,
    difficulty: Difficulty,
    tech_stack: str = "",
    topic: str = "",
    executor: SandboxExecutor | None = None,
    agent_runner: Callable[..., Any] | None = None,
) -> ScenarioStudioRecord:
    """Run the durable Scenario Studio LangGraph workflow and persist a gated READY or REJECTED scenario."""
    if track not in VALID_TRACKS:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"Unsupported track '{track}'.")

    scenario_id = str(uuid4())
    clean_stack = tech_stack.strip()
    clean_topic = topic.strip()
    effective_stack = clean_stack or DEFAULT_TRACK_STACKS[track]
    effective_topic = clean_topic or DEFAULT_TRACK_TOPICS[track][difficulty]
    saver = resolve_checkpointer(client)
    thread_config = {"configurable": {"thread_id": f"studio:{scenario_id}"}}

    def plan_brief(state: StudioWorkflowState) -> dict[str, Any]:
        brief = (
            f"Track={state['track']} | Difficulty={state['difficulty']} | "
            f"Tech Stack={effective_stack} | Focus Topic={effective_topic}"
        )
        return {"brief": brief, "attempts": 0, "max_attempts": MAX_STUDIO_RETRIES}

    async def synthesize_bundle(state: StudioWorkflowState) -> dict[str, Any]:
        attempt = int(state.get("attempts") or 0) + 1
        prior_error = state.get("validation_error") or ""
        rubric = TRACK_DEFAULT_RUBRICS[track]
        prompt = (
            f"Create a practical, realistic {difficulty}-level work simulation scenario for track '{track}'.\n"
            f"Tech stack context: {effective_stack}\n"
            f"Practice focus topic: {effective_topic}\n"
            f"Exact 5 rubric dimensions (must sum to 100.0): {rubric}\n\n"
            "Writing style rules (VERY IMPORTANT):\n"
            "- Write in clear, natural, everyday technical English like a real senior teammate or incident ticket.\n"
            "- Keep sentences direct and short. Avoid robotic AI phrases or marketing fluff.\n"
            "- starter_files MUST contain an authentic bug or incomplete artifact that FAILS verification tests.\n"
            "- reference_solution_files MUST fix the bug cleanly so 100% of verification checks PASS.\n"
            + (f"\nFix this previous audit failure:\n{prior_error}" if prior_error else "")
        )

        fallback = lambda: build_studio_fallback_bundle(  # noqa: E731
            track=track,
            difficulty=difficulty,
            tech_stack=effective_stack,
            topic=effective_topic,
        )
        try:
            if agent_runner is not None:
                contract, _ = await asyncio.wait_for(
                    run_structured_contract(
                        StudioScenarioBundleContract,
                        instructions=(
                            "You author human-friendly engineering and cross-functional work simulations. "
                            "Use simple, natural, technical prose. Ensure starter_files fails tests and "
                            "reference_solution_files passes 100% of checks."
                        ),
                        user_prompt=prompt,
                        fallback_factory=fallback,
                        agent_runner=agent_runner,
                        timeout_seconds=12.0,
                        preferred_models=("gemini-3.1-flash-lite", "gemini-3.5-flash-lite", "gemini-3.8-flash"),
                    ),
                    timeout=26.0,
                )
            elif track in {"swe", "fde"}:
                code_prompt = (
                    f"{prompt}\n\nCode sandbox rules (STRICT):\n"
                    "- Set module_path like 'src/auth_guard.py'.\n"
                    "- Use ONLY Python standard library modules (unittest, hmac, hashlib, json, collections, time, dataclasses, typing) — NO fastapi, pytest, redis, or external packages.\n"
                    "- starter_code MUST contain a realistic bug matching the topic/tech stack so VerificationTests FAILS on starter_code.\n"
                    "- solution_code MUST fix the bug cleanly so ALL tests in VerificationTests PASS.\n"
                    "- unittest_code MUST import the module from module_path (e.g. `from src.auth_guard import ...`), "
                    "and define `class VerificationTests(unittest.TestCase):` with at least 3 `test_*` methods using `self.assert*`.\n"
                )

                def code_fallback() -> _CodeStudioAIDraft:
                    fb = fallback()
                    req = str(fb.verification_spec.get("required_file") or "src/service.py")
                    return _CodeStudioAIDraft(
                        title=fb.title,
                        summary=fb.summary,
                        objective=fb.objective,
                        acceptance_criteria=fb.acceptance_criteria,
                        channel=fb.channel,
                        module_path=req,
                        readme_markdown=fb.starter_files.get("README.md") or f"# {fb.title}\n\n{fb.summary}",
                        starter_code=fb.starter_files[req],
                        solution_code=fb.reference_solution_files[req],
                        unittest_code=str(fb.verification_spec["test_code"]),
                        design_keywords=list(fb.verification_spec.get("design_keywords") or ["fix", "edge"]),
                        comm_keywords=list(fb.verification_spec.get("comm_keywords") or ["root cause", "fix"]),
                        initial_logs=[
                            _StudioLogEntry(
                                timestamp=str(l.get("timestamp") or "2026-12-28T09:00:00Z"),
                                level=str(l.get("level") or "WARN") if str(l.get("level")) in {"INFO", "WARN", "ERROR"} else "WARN",
                                service=str(l.get("service") or "api"),
                                message=str(l.get("message") or "Service error triggered"),
                            )
                            for l in fb.initial_logs[:6]
                        ],
                        timeline_events=[
                            _StudioTimelineEntry(
                                at_seconds=int(e.get("at_seconds") or 0),
                                severity=str(e.get("severity") or "warning") if str(e.get("severity")) in {"info", "warning", "critical"} else "warning",
                                title=str(e.get("title") or "Incident Alert"),
                                detail=str(e.get("detail") or "Check logs and failing tests."),
                            )
                            for e in fb.timeline_events[:5]
                        ],
                    )

                try:
                    draft, _ = await asyncio.wait_for(
                        run_structured_contract(
                            _CodeStudioAIDraft,
                            instructions=(
                                "You author human-friendly software and solutions engineering scenarios. "
                                "Keep prose clear and concise like a real teammate. All Python snippets must run in pure stdlib Python."
                            ),
                            user_prompt=code_prompt,
                            fallback_factory=code_fallback,
                            timeout_seconds=12.0,
                            preferred_models=("gemini-3.1-flash-lite", "gemini-3.5-flash-lite", "gemini-3.8-flash"),
                        ),
                        timeout=26.0,
                    )
                except asyncio.TimeoutError:
                    draft = code_fallback()
                contract = _code_draft_to_bundle(
                    draft,
                    track=track,
                    difficulty=difficulty,
                    tech_stack=effective_stack,
                    topic=effective_topic,
                )
            else:
                def domain_fallback() -> _DomainStudioAIDraft:
                    fb = fallback()
                    return _DomainStudioAIDraft(
                        title=fb.title,
                        summary=fb.summary,
                        objective=fb.objective,
                        acceptance_criteria=fb.acceptance_criteria,
                        channel=fb.channel,
                        context_note=f"Tailored for {effective_stack} practicing {effective_topic}.",
                        design_keywords=list(fb.verification_spec.get("design_keywords") or ["metric", "guardrail"]),
                        comm_keywords=list(fb.verification_spec.get("comm_keywords") or ["summary", "risk"]),
                        initial_logs=[
                            _StudioLogEntry(
                                timestamp=str(l.get("timestamp") or "2026-12-28T09:00:00Z"),
                                level=str(l.get("level") or "WARN") if str(l.get("level")) in {"INFO", "WARN", "ERROR"} else "WARN",
                                service=str(l.get("service") or track),
                                message=str(l.get("message") or "Threshold alert"),
                            )
                            for l in fb.initial_logs[:6]
                        ],
                        timeline_events=[
                            _StudioTimelineEntry(
                                at_seconds=int(e.get("at_seconds") or 0),
                                severity=str(e.get("severity") or "warning") if str(e.get("severity")) in {"info", "warning", "critical"} else "warning",
                                title=str(e.get("title") or "Escalation"),
                                detail=str(e.get("detail") or "Review workspace telemetry."),
                            )
                            for e in fb.timeline_events[:5]
                        ],
                    )

                try:
                    draft, _ = await asyncio.wait_for(
                        run_structured_contract(
                            _DomainStudioAIDraft,
                            instructions=(
                                "You author realistic, plain-English technical scenarios for ML, PM, Sales, and DevOps tracks. "
                                "Keep copy direct, human-readable, and practical."
                            ),
                            user_prompt=prompt,
                            fallback_factory=domain_fallback,
                            timeout_seconds=12.0,
                            preferred_models=("gemini-3.1-flash-lite", "gemini-3.5-flash-lite", "gemini-3.8-flash"),
                        ),
                        timeout=26.0,
                    )
                except asyncio.TimeoutError:
                    draft = domain_fallback()
                contract = _domain_draft_to_bundle(
                    draft,
                    track=track,
                    difficulty=difficulty,
                    tech_stack=effective_stack,
                    topic=effective_topic,
                )
            return {"raw_bundle": contract.model_dump(), "attempts": attempt, "validation_error": ""}
        except Exception as exc:
            return {"raw_bundle": {}, "attempts": attempt, "validation_error": str(exc)}

    async def audit_and_verify(state: StudioWorkflowState) -> dict[str, Any]:
        try:
            bundle = StudioScenarioBundleContract.model_validate(state.get("raw_bundle") or {})
        except Exception as exc:
            report = {
                "passed": False,
                "structural_passed": False,
                "starter_failed": False,
                "solution_passed": False,
                "reason": f"Schema validation error: {exc}",
                "audited_at": datetime.now(timezone.utc).isoformat(),
            }
            return {
                "structural_passed": False,
                "audit_report": report,
                "final_status": "REJECTED",
                "validation_error": report["reason"],
            }

        structural_ok, structural_checks = run_structural_and_ast_audit(bundle)
        if not structural_ok:
            reasons = "; ".join(f"{c['name']}: {c['detail']}" for c in structural_checks if not c["passed"])
            report = {
                "passed": False,
                "structural_passed": False,
                "structural_checks": structural_checks,
                "starter_failed": False,
                "solution_passed": False,
                "reason": reasons,
                "audited_at": datetime.now(timezone.utc).isoformat(),
            }
            return {
                "structural_passed": False,
                "structural_checks": structural_checks,
                "audit_report": report,
                "final_status": "REJECTED",
                "validation_error": reasons,
            }

        verification_cfg = _build_verification_config(bundle)
        codebase = _build_initial_codebase(bundle)
        temp_detail = ScenarioDetail(
            id=scenario_id,
            track=bundle.track,
            title=bundle.title,
            difficulty=bundle.difficulty,
            summary=bundle.summary,
            sla_seconds=bundle.sla_seconds,
            burn_rate_per_min=bundle.burn_rate_per_min,
            rubric_weights=bundle.rubric_weights,
            status="AUDITING",
            source="ai_generated",
            tech_stack=effective_stack,
            topic=effective_topic,
            initial_codebase=codebase,
            initial_logs=bundle.initial_logs,
            verification_config=verification_cfg,
        )

        starter_ver, solution_ver = await asyncio.gather(
            verify_submission(temp_detail, bundle.starter_files, executor=executor),
            verify_submission(temp_detail, bundle.reference_solution_files, executor=executor),
        )

        starter_failed = starter_ver.status == "FAILED" and starter_ver.passed is False
        solution_passed = (
            solution_ver.status == "PASSED"
            and solution_ver.passed is True
            and solution_ver.total_count > 0
            and solution_ver.passed_count == solution_ver.total_count
        )
        all_ok = structural_ok and starter_failed and solution_passed

        reason_parts: list[str] = []
        if not starter_failed:
            reason_parts.append(
                f"Starter template must fail bug checks (got {starter_ver.status} {starter_ver.passed_count}/{starter_ver.total_count})."
            )
        if not solution_passed:
            reason_parts.append(
                f"Reference solution failed checks ({solution_ver.status} {solution_ver.passed_count}/{solution_ver.total_count}: {solution_ver.stderr})."
            )

        report = {
            "passed": all_ok,
            "structural_passed": structural_ok,
            "structural_checks": structural_checks,
            "starter_failed": starter_failed,
            "starter_verification": starter_ver.model_dump(),
            "solution_passed": solution_passed,
            "solution_verification": solution_ver.model_dump(),
            "reason": "; ".join(reason_parts),
            "audited_at": datetime.now(timezone.utc).isoformat(),
        }
        return {
            "structural_passed": structural_ok,
            "structural_checks": structural_checks,
            "audit_report": report,
            "final_status": "READY" if all_ok else "REJECTED",
            "validation_error": report["reason"],
        }

    def route_after_audit(state: StudioWorkflowState) -> str:
        if state.get("final_status") == "READY":
            return "done"
        if int(state.get("attempts") or 0) < int(state.get("max_attempts") or MAX_STUDIO_RETRIES):
            return "retry"
        return "done"

    builder = StateGraph(StudioWorkflowState)
    builder.add_node("plan_brief", plan_brief)
    builder.add_node("synthesize_bundle", synthesize_bundle)
    builder.add_node("audit_and_verify", audit_and_verify)
    builder.add_edge(START, "plan_brief")
    builder.add_edge("plan_brief", "synthesize_bundle")
    builder.add_edge("synthesize_bundle", "audit_and_verify")
    builder.add_conditional_edges(
        "audit_and_verify",
        route_after_audit,
        {"retry": "synthesize_bundle", "done": END},
    )
    graph = builder.compile(checkpointer=saver)

    final_state = await graph.ainvoke(
        {
            "scenario_id": scenario_id,
            "user_id": user.id,
            "track": track,
            "difficulty": difficulty,
            "tech_stack": effective_stack,
            "topic": effective_topic,
        },
        thread_config,
    )

    # If AI output failed schema validation across retries, fail cleanly without persisting broken state.
    audit_report = dict(final_state.get("audit_report") or {})
    if not isinstance(final_state.get("raw_bundle"), dict) or not final_state.get("raw_bundle"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=audit_report.get("reason") or final_state.get("validation_error") or "Scenario draft failed validation audit.",
        )

    bundle = StudioScenarioBundleContract.model_validate(final_state["raw_bundle"])
    final_status = "READY" if audit_report.get("passed") is True else "REJECTED"

    codebase = _build_initial_codebase(bundle)
    verification_cfg = _build_verification_config(bundle)
    row_payload = {
        "id": scenario_id,
        "track": bundle.track,
        "title": bundle.title,
        "difficulty": bundle.difficulty,
        "summary": bundle.summary,
        "initial_codebase": codebase,
        "initial_logs": bundle.initial_logs,
        "sla_seconds": bundle.sla_seconds,
        "burn_rate_per_min": bundle.burn_rate_per_min,
        "rubric_weights": bundle.rubric_weights,
        "status": final_status,
        "source": "ai_generated",
        "created_by": user.id,
        "tech_stack": effective_stack,
        "topic": effective_topic,
        "audit_report": audit_report,
        "verification_config": verification_cfg,
    }

    inserted = client.table("scenarios").insert(row_payload).execute()
    data = getattr(inserted, "data", None)
    saved_row = data[0] if isinstance(data, list) and data else data
    if not isinstance(saved_row, dict):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to persist audited Scenario Studio scenario.",
        )
    return ScenarioStudioRecord.model_validate(saved_row)


def list_my_studio_scenarios(
    client: Any,
    user: AuthenticatedUser,
) -> list[ScenarioStudioRecord]:
    response = (
        client.table("scenarios")
        .select(
            "id, track, title, difficulty, summary, initial_codebase, initial_logs, "
            "sla_seconds, burn_rate_per_min, rubric_weights, status, source, "
            "created_by, tech_stack, topic, audit_report, created_at"
        )
        .eq("created_by", user.id)
        .order("created_at", desc=True)
        .execute()
    )
    rows = getattr(response, "data", None) or []
    return [ScenarioStudioRecord.model_validate(r) for r in rows]


def publish_studio_scenario(
    client: Any,
    user: AuthenticatedUser,
    scenario_id: str,
) -> ScenarioStudioRecord:
    """Strictly gate publishing: ONLY READY scenarios passing all audit stages can become PUBLISHED."""
    response = (
        client.table("scenarios")
        .select(
            "id, track, title, difficulty, summary, initial_codebase, initial_logs, "
            "sla_seconds, burn_rate_per_min, rubric_weights, status, source, "
            "created_by, tech_stack, topic, audit_report, verification_config, created_at"
        )
        .eq("id", scenario_id)
        .maybe_single()
        .execute()
    )
    row = getattr(response, "data", None)
    if not isinstance(row, dict):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Scenario not found.")
    if str(row.get("created_by") or "") != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to publish this scenario.")

    if row.get("status") == "PUBLISHED":
        return ScenarioStudioRecord.model_validate(row)

    audit_report = row.get("audit_report") if isinstance(row.get("audit_report"), dict) else {}
    gates_ok = (
        row.get("status") == "READY"
        and audit_report.get("passed") is True
        and audit_report.get("structural_passed") is True
        and audit_report.get("starter_failed") is True
        and audit_report.get("solution_passed") is True
    )
    if not gates_ok:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Cannot publish scenario in status '{row.get('status')}': "
                "all mandatory structural, AST, and dual-run sandbox audits must pass first."
            ),
        )

    updated = (
        client.table("scenarios")
        .update({"status": "PUBLISHED"})
        .eq("id", scenario_id)
        .eq("created_by", user.id)
        .execute()
    )
    data = getattr(updated, "data", None)
    saved = data[0] if isinstance(data, list) and data else data
    if not isinstance(saved, dict):
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to publish scenario.")
    return ScenarioStudioRecord.model_validate(saved)
