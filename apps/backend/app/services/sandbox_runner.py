import json
from dataclasses import dataclass
from datetime import timedelta
from typing import Any, Awaitable, Callable

import anyio
from vercel import sandbox

from app.config import get_settings
from app.schemas.scenario import ScenarioDetail
from app.schemas.session import VerificationCheck, VerificationResult

MAX_OUTPUT_CHARS = 4000

_UNITTEST_JSON_FOOTER = """

if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(VerificationTests)
    checks = []
    for test in suite:
        result = unittest.TestResult()
        test.run(result)
        passed = result.wasSuccessful()
        detail = ""
        if result.failures:
            detail = result.failures[0][1].strip().splitlines()[-1]
        elif result.errors:
            detail = result.errors[0][1].strip().splitlines()[-1]
        checks.append({
            "name": test._testMethodName,
            "passed": passed,
            "detail": detail,
        })
    print("__WORKSIM_JSON__" + json.dumps({"checks": checks}))
"""

# Deterministic authoritative test harnesses run inside isolated sandboxes (stdlib unittest only, no network).
SWE_CHECKOUT_VERIFICATION_SCRIPT = """import json
import unittest

from src.payment_worker import PaymentWorker


class FakeGateway:
    def __init__(self):
        self.calls = []

    def charge(self, order_id: str, amount_cents: int, key: str) -> None:
        self.calls.append((order_id, amount_cents, key))


class VerificationTests(unittest.TestCase):
    def test_single_charge_succeeds(self):
        gw = FakeGateway()
        worker = PaymentWorker(gw)
        res = worker.process_checkout("ord-1", 2500, "key-1")
        self.assertEqual(len(gw.calls), 1)
        self.assertEqual(res.order_id, "ord-1")
        self.assertEqual(res.amount_cents, 2500)
        self.assertTrue(res.charged)

    def test_retry_same_idempotency_key_charges_once(self):
        gw = FakeGateway()
        worker = PaymentWorker(gw)
        first = worker.process_checkout("ord-2", 4900, "key-dup")
        second = worker.process_checkout("ord-2", 4900, "key-dup")
        self.assertEqual(len(gw.calls), 1)
        self.assertEqual(first.order_id, second.order_id)
        self.assertEqual(first.amount_cents, second.amount_cents)
        self.assertEqual(first.idempotency_key, second.idempotency_key)

    def test_different_idempotency_keys_charge_separately(self):
        gw = FakeGateway()
        worker = PaymentWorker(gw)
        worker.process_checkout("ord-3a", 1000, "key-a")
        worker.process_checkout("ord-3b", 2000, "key-b")
        self.assertEqual(len(gw.calls), 2)

    def test_returns_original_result_on_duplicate(self):
        gw = FakeGateway()
        worker = PaymentWorker(gw)
        first = worker.process_checkout("ord-4", 1500, "key-replay")
        second = worker.process_checkout("ord-4", 9999, "key-replay")
        self.assertEqual(len(gw.calls), 1)
        self.assertEqual(second.amount_cents, first.amount_cents)
""" + _UNITTEST_JSON_FOOTER

SWE_RATE_LIMITER_VERIFICATION_SCRIPT = """import json
import unittest

from src.rate_limiter import SlidingWindowLimiter


class VerificationTests(unittest.TestCase):
    def test_allows_requests_within_limit(self):
        limiter = SlidingWindowLimiter(max_requests=3, window_seconds=10.0)
        self.assertTrue(limiter.allow("client-a", 1.0))
        self.assertTrue(limiter.allow("client-a", 2.0))
        self.assertTrue(limiter.allow("client-a", 3.0))

    def test_blocks_request_over_limit(self):
        limiter = SlidingWindowLimiter(max_requests=3, window_seconds=10.0)
        for ts in (1.0, 2.0, 3.0):
            self.assertTrue(limiter.allow("client-a", ts))
        self.assertFalse(limiter.allow("client-a", 4.0))

    def test_evicts_expired_timestamps_at_window_boundary(self):
        limiter = SlidingWindowLimiter(max_requests=3, window_seconds=10.0)
        for ts in (0.0, 2.0, 4.0):
            self.assertTrue(limiter.allow("client-a", ts))
        self.assertFalse(limiter.allow("client-a", 5.0))
        self.assertTrue(limiter.allow("client-a", 10.0))

    def test_isolates_limits_per_client_key(self):
        limiter = SlidingWindowLimiter(max_requests=2, window_seconds=10.0)
        self.assertTrue(limiter.allow("client-a", 1.0))
        self.assertTrue(limiter.allow("client-a", 2.0))
        self.assertFalse(limiter.allow("client-a", 3.0))
        self.assertTrue(limiter.allow("client-b", 3.0))
""" + _UNITTEST_JSON_FOOTER

SWE_INVENTORY_VERIFICATION_SCRIPT = """import json
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor

from src.inventory_service import InventoryService


class VerificationTests(unittest.TestCase):
    def test_reserves_available_stock(self):
        svc = InventoryService({"sku-1": 5})
        self.assertTrue(svc.reserve("sku-1", 3))
        self.assertEqual(svc.available("sku-1"), 2)

    def test_rejects_reservation_when_insufficient_stock(self):
        svc = InventoryService({"sku-1": 5})
        self.assertFalse(svc.reserve("sku-1", 6))
        self.assertEqual(svc.available("sku-1"), 5)
        self.assertFalse(svc.reserve("sku-1", 0))

    def test_concurrent_reservations_never_oversell(self):
        svc = InventoryService({"sku-hot": 1})
        workers = 8
        barrier = threading.Barrier(workers)

        def attempt(_idx):
            barrier.wait(timeout=5)
            return svc.reserve("sku-hot", 1)

        with ThreadPoolExecutor(max_workers=workers) as pool:
            outcomes = list(pool.map(attempt, range(workers)))

        self.assertEqual(sum(1 for ok in outcomes if ok), 1)
        self.assertEqual(svc.available("sku-hot"), 0)

    def test_release_restores_stock_safely(self):
        svc = InventoryService({"sku-1": 5})
        self.assertTrue(svc.reserve("sku-1", 2))
        svc.release("sku-1", 2)
        self.assertEqual(svc.available("sku-1"), 5)
""" + _UNITTEST_JSON_FOOTER


@dataclass(frozen=True)
class SweScenarioVerifier:
    required_file: str
    verification_script: str


SWE_SCENARIO_VERIFIERS: dict[str, SweScenarioVerifier] = {
    "11111111-1111-4111-8111-111111111101": SweScenarioVerifier(
        required_file="src/payment_worker.py",
        verification_script=SWE_CHECKOUT_VERIFICATION_SCRIPT,
    ),
    "11111111-1111-4111-8111-111111111102": SweScenarioVerifier(
        required_file="src/rate_limiter.py",
        verification_script=SWE_RATE_LIMITER_VERIFICATION_SCRIPT,
    ),
    "11111111-1111-4111-8111-111111111103": SweScenarioVerifier(
        required_file="src/inventory_service.py",
        verification_script=SWE_INVENTORY_VERIFICATION_SCRIPT,
    ),
}


def parse_verification_output(stdout: str, stderr: str, exit_code: int) -> VerificationResult:
    marker = "__WORKSIM_JSON__"
    truncated_out = stdout[:MAX_OUTPUT_CHARS]
    truncated_err = stderr[:MAX_OUTPUT_CHARS]

    for line in stdout.splitlines():
        if line.startswith(marker):
            raw_json = line[len(marker):].strip()
            try:
                parsed = json.loads(raw_json)
                raw_checks = parsed.get("checks")
                if not isinstance(raw_checks, list) or not raw_checks:
                    raise ValueError("Missing checks list")
                checks = [VerificationCheck.model_validate(item) for item in raw_checks]
                passed_count = sum(1 for c in checks if c.passed)
                all_passed = exit_code == 0 and passed_count == len(checks)
                return VerificationResult(
                    status="PASSED" if all_passed else "FAILED",
                    passed=all_passed,
                    passed_count=passed_count,
                    total_count=len(checks),
                    checks=checks,
                    stdout=truncated_out,
                    stderr=truncated_err,
                )
            except Exception as exc:
                return VerificationResult(
                    status="FAILED",
                    passed=False,
                    passed_count=0,
                    total_count=0,
                    checks=[],
                    stdout=truncated_out,
                    stderr=f"Malformed verification output: {exc}\n{truncated_err}".strip(),
                )

    return VerificationResult(
        status="FAILED",
        passed=False,
        passed_count=0,
        total_count=0,
        checks=[],
        stdout=truncated_out,
        stderr=truncated_err or f"Verification exited with code {exit_code} without structured results.",
    )


async def run_in_vercel_sandbox(
    files: dict[str, str],
    verification_script: str = SWE_CHECKOUT_VERIFICATION_SCRIPT,
) -> VerificationResult:
    settings = get_settings()
    if not settings.sandbox_configured:
        return VerificationResult(
            status="INFRA_ERROR",
            passed=False,
            stderr=(
                "Authoritative execution sandbox is not configured. Set VERCEL_TOKEN, "
                "VERCEL_TEAM_ID, and VERCEL_PROJECT_ID on the backend."
            ),
        )

    async def _creds_factory() -> sandbox.SandboxCredentials:
        return sandbox.SandboxCredentials(
            token=settings.vercel_token.strip(),
            team_id=settings.vercel_team_id.strip(),
            project_id=settings.vercel_project_id.strip(),
        )

    timeout_seconds = max(5, int(settings.sandbox_timeout_seconds))
    client = sandbox.SandboxClient.create(
        options=sandbox.SandboxServiceOptions(credentials_factory=_creds_factory)
    )

    try:
        with anyio.fail_after(timeout_seconds + 30):
            async with client.create_sandbox(
                execution_time_limit=timedelta(seconds=timeout_seconds),
                resources=sandbox.SandboxResources(vcpus=1, memory=2048),
                network_policy=sandbox.NetworkPolicy.deny_all(),
                env={},
                destroy=True,
            ) as box:
                await box.fs.write_text("src/__init__.py", "")
                for rel_path, content in files.items():
                    safe_path = rel_path.lstrip("/")
                    await box.fs.write_text(safe_path, content)
                await box.fs.write_text(
                    "_worksim_verify.py",
                    verification_script,
                )

                cmd_result = await box.run_command(
                    "python3",
                    ["_worksim_verify.py"],
                    capture_output=True,
                    kill_after=timedelta(seconds=timeout_seconds),
                )
                raw_out = cmd_result.stdout
                raw_err = cmd_result.stderr
                stdout = (
                    raw_out.decode("utf-8", errors="replace")
                    if isinstance(raw_out, (bytes, bytearray))
                    else str(raw_out or "")
                )
                stderr = (
                    raw_err.decode("utf-8", errors="replace")
                    if isinstance(raw_err, (bytes, bytearray))
                    else str(raw_err or "")
                )
                return parse_verification_output(stdout, stderr, int(cmd_result.returncode))
    except TimeoutError:
        return VerificationResult(
            status="FAILED",
            passed=False,
            stderr=f"Sandbox execution timed out after {timeout_seconds}s.",
        )
    except Exception as exc:
        return VerificationResult(
            status="INFRA_ERROR",
            passed=False,
            stderr=f"Isolated sandbox startup or execution failed: {type(exc).__name__}",
        )
    finally:
        await client.aclose()


SandboxExecutor = Callable[[dict[str, str]], Awaitable[VerificationResult]]


def _parse_json_artifact(raw: str) -> tuple[dict[str, Any] | None, str]:
    try:
        parsed = json.loads(raw)
        if not isinstance(parsed, dict):
            return None, "Artifact must be a JSON object."
        return parsed, ""
    except Exception as exc:
        return None, f"Invalid JSON ({exc})"


def _verify_ml_submission(submitted_files: dict[str, str]) -> VerificationResult:
    exp_raw = str(submitted_files.get("experiment_plan.json") or "")
    prod_raw = str(submitted_files.get("production_readiness.json") or "")
    exp, exp_err = _parse_json_artifact(exp_raw)
    prod, prod_err = _parse_json_artifact(prod_raw)

    json_ok = exp is not None and prod is not None
    checks: list[VerificationCheck] = [
        VerificationCheck(
            name="check_valid_artifact_json",
            passed=json_ok,
            detail="" if json_ok else "; ".join(part for part in (exp_err, prod_err) if part),
        )
    ]

    if not json_ok or exp is None or prod is None:
        return VerificationResult(
            status="FAILED",
            passed=False,
            passed_count=0,
            total_count=5,
            checks=checks,
            stderr="Malformed or missing ML JSON configuration artifacts.",
            runner="ml-deterministic",
        )

    selected_model = str(exp.get("selected_model") or "").strip()
    calibration = str(exp.get("calibration_method") or "").strip().lower()
    try:
        threshold = float(exp.get("decision_threshold"))
    except (TypeError, ValueError):
        threshold = -1.0
    model_ok = (
        selected_model == "xgb-calibrated-isotonic"
        and any(tok in calibration for tok in ("isotonic", "sigmoid", "platt"))
        and 0.25 <= threshold <= 0.65
    )
    checks.append(
        VerificationCheck(
            name="check_model_selection_and_calibration",
            passed=model_ok,
            detail=(
                ""
                if model_ok
                else "Select xgb-calibrated-isotonic with isotonic/sigmoid calibration and threshold in [0.25, 0.65]."
            ),
        )
    )

    val_split = str(exp.get("validation_split") or "").strip().lower()
    metric = str(exp.get("primary_metric") or "").strip().lower()
    exp_ok = (
        any(tok in val_split for tok in ("time", "temporal", "out_of_time"))
        and "random" not in val_split
        and any(tok in metric for tok in ("pr_auc", "pr-auc", "precision_recall", "f1", "fbeta", "recall"))
    )
    checks.append(
        VerificationCheck(
            name="check_experiment_split_and_metric",
            passed=exp_ok,
            detail=(
                ""
                if exp_ok
                else "Use a time-based validation split (avoiding random shuffle leakage) and PR-AUC / recall metric."
            ),
        )
    )

    rollout_mode = str(prod.get("rollout_mode") or "").strip().lower()
    try:
        canary_pct = float(prod.get("canary_percent"))
        psi_limit = float(prod.get("rollback_psi_threshold"))
        p99_ms = float(prod.get("max_p99_latency_ms"))
    except (TypeError, ValueError):
        canary_pct, psi_limit, p99_ms = -1.0, -1.0, -1.0
    shadow_on = prod.get("shadow_logging") is True
    prod_ok = (
        rollout_mode in {"canary", "shadow", "shadow_then_canary"}
        and 0.0 < canary_pct <= 25.0
        and 0.0 < psi_limit <= 0.30
        and 0.0 < p99_ms <= 30.0
        and shadow_on
    )
    checks.append(
        VerificationCheck(
            name="check_production_rollout_guardrails",
            passed=prod_ok,
            detail=(
                ""
                if prod_ok
                else "Require canary/shadow mode (<=25%), rollback_psi_threshold <= 0.30, max_p99_latency_ms <= 30, and shadow_logging=true."
            ),
        )
    )

    hypothesis = str(exp.get("hypothesis") or "").strip()
    hyp_ok = len(hypothesis) >= 20 and any(
        kw in hypothesis.lower()
        for kw in ("drift", "shift", "psi", "calibrat", "sentinel", "device_age", "velocity")
    )
    checks.append(
        VerificationCheck(
            name="check_hypothesis_evidence",
            passed=hyp_ok,
            detail=(
                ""
                if hyp_ok
                else "Provide a specific >=20-char hypothesis linking observed feature drift/calibration to model choice."
            ),
        )
    )

    passed_count = sum(1 for c in checks if c.passed)
    all_passed = passed_count == len(checks)
    return VerificationResult(
        status="PASSED" if all_passed else "FAILED",
        passed=all_passed,
        passed_count=passed_count,
        total_count=len(checks),
        checks=checks,
        runner="ml-deterministic",
    )


def _verify_pm_submission(submitted_files: dict[str, str]) -> VerificationResult:
    prd_raw = str(submitted_files.get("prd_document.json") or "")
    roadmap_raw = str(submitted_files.get("roadmap_plan.json") or "")
    prd, prd_err = _parse_json_artifact(prd_raw)
    roadmap, roadmap_err = _parse_json_artifact(roadmap_raw)

    json_ok = prd is not None and roadmap is not None
    checks: list[VerificationCheck] = [
        VerificationCheck(
            name="check_valid_pm_artifact_json",
            passed=json_ok,
            detail="" if json_ok else "; ".join(part for part in (prd_err, roadmap_err) if part),
        )
    ]

    if not json_ok or prd is None or roadmap is None:
        return VerificationResult(
            status="FAILED",
            passed=False,
            passed_count=0,
            total_count=5,
            checks=checks,
            stderr="Malformed or missing PM JSON artifacts.",
            runner="pm-deterministic",
        )

    problem_stmt = str(prd.get("problem_statement") or "").strip()
    sql_evidence = str(prd.get("sql_evidence_summary") or "").strip()
    problem_ok = (
        len(problem_stmt) >= 30
        and any(kw in problem_stmt.lower() for kw in ("saml", "sso", "onboard", "activat", "drop", "ttfv", "cohort"))
        and len(sql_evidence) >= 20
        and any(kw in sql_evidence.lower() for kw in ("saml", "cohort", "funnel", "activat", "ttfv", "61", "42", "24", "22", "drop"))
    )
    checks.append(
        VerificationCheck(
            name="check_problem_definition_and_evidence",
            passed=problem_ok,
            detail=(
                ""
                if problem_ok
                else "Provide >=30-char problem_statement and >=20-char sql_evidence_summary citing cohort/funnel findings."
            ),
        )
    )

    stories = prd.get("user_stories")
    valid_stories = 0
    if isinstance(stories, list):
        for item in stories:
            if not isinstance(item, dict):
                continue
            role = str(item.get("role") or "").strip()
            goal = str(item.get("goal") or "").strip()
            criteria = str(item.get("acceptance_criteria") or "").strip()
            if len(role) >= 3 and len(goal) >= 15 and len(criteria) >= 25:
                valid_stories += 1
    stories_ok = valid_stories >= 2
    checks.append(
        VerificationCheck(
            name="check_user_stories_and_acceptance_criteria",
            passed=stories_ok,
            detail=(
                ""
                if stories_ok
                else "Author at least 2 structured user stories with role, goal (>=15 chars), and testable acceptance_criteria (>=25 chars)."
            ),
        )
    )

    framework = str(roadmap.get("prioritization_framework") or "").strip().lower()
    columns = roadmap.get("columns") if isinstance(roadmap.get("columns"), dict) else {}
    now_items = [str(x) for x in (columns.get("now") or [])] if isinstance(columns.get("now"), list) else []
    later_items = [str(x) for x in (columns.get("later") or [])] if isinstance(columns.get("later"), list) else []
    rice_rationale = str(roadmap.get("rice_rationale") or "").strip()
    prioritization_ok = (
        "rice" in framework
        and 1 <= len(now_items) <= 2
        and "feat-defer-saml" in now_items
        and "feat-custom-dark-theme" not in now_items
        and "feat-custom-dark-theme" in later_items
        and len(rice_rationale) >= 20
    )
    checks.append(
        VerificationCheck(
            name="check_prioritization_framework_rice",
            passed=prioritization_ok,
            detail=(
                ""
                if prioritization_ok
                else "Use RICE prioritization, place feat-defer-saml in Now (<=2 items sprint cap), move feat-custom-dark-theme to Later, and provide >=20-char rice_rationale."
            ),
        )
    )

    north_star = str(prd.get("north_star_metric") or "").strip()
    raw_guardrails = prd.get("guardrail_metrics")
    guardrails = (
        [str(g).strip() for g in raw_guardrails if len(str(g).strip()) >= 8]
        if isinstance(raw_guardrails, list)
        else []
    )
    metrics_ok = (
        len(north_star) >= 10
        and any(kw in north_star.lower() for kw in ("activat", "ttfv", "conver", "day-7", "day 7", "retention"))
        and len(guardrails) >= 2
    )
    checks.append(
        VerificationCheck(
            name="check_metrics_and_guardrails",
            passed=metrics_ok,
            detail=(
                ""
                if metrics_ok
                else "Define a concrete activation/TTFV north_star_metric and at least 2 guardrail_metrics (e.g. enterprise SAML compliance, support tickets)."
            ),
        )
    )

    passed_count = sum(1 for c in checks if c.passed)
    all_passed = passed_count == len(checks)
    return VerificationResult(
        status="PASSED" if all_passed else "FAILED",
        passed=all_passed,
        passed_count=passed_count,
        total_count=len(checks),
        checks=checks,
        runner="pm-deterministic",
    )


async def verify_submission(
    scenario: ScenarioDetail,
    submitted_files: dict[str, str],
    executor: SandboxExecutor | None = None,
) -> VerificationResult:
    if scenario.track == "ml":
        if not submitted_files:
            return VerificationResult(
                status="FAILED",
                passed=False,
                stderr="Missing ML submission artifacts.",
                runner="ml-deterministic",
            )
        if executor is not None:
            return await executor(submitted_files)
        return _verify_ml_submission(submitted_files)

    if scenario.track == "pm":
        if not submitted_files:
            return VerificationResult(
                status="FAILED",
                passed=False,
                stderr="Missing PM submission artifacts.",
                runner="pm-deterministic",
            )
        if executor is not None:
            return await executor(submitted_files)
        return _verify_pm_submission(submitted_files)

    if scenario.track != "swe":
        return VerificationResult(
            status="FAILED",
            passed=False,
            stderr=f"No authoritative verification suite defined for track '{scenario.track}'.",
        )

    verifier = SWE_SCENARIO_VERIFIERS.get(scenario.id)
    if verifier is None:
        return VerificationResult(
            status="FAILED",
            passed=False,
            stderr=f"No authoritative verification suite registered for SWE scenario '{scenario.id}'.",
        )

    if not submitted_files or verifier.required_file not in submitted_files:
        return VerificationResult(
            status="FAILED",
            passed=False,
            stderr=f"Missing required submission file '{verifier.required_file}'.",
        )

    if executor is not None:
        return await executor(submitted_files)
    return await run_in_vercel_sandbox(
        submitted_files,
        verification_script=verifier.verification_script,
    )
