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
    import json as _worksim_json
    import unittest as _worksim_unittest

    suite = _worksim_unittest.defaultTestLoader.loadTestsFromTestCase(VerificationTests)
    checks = []
    for test in suite:
        result = _worksim_unittest.TestResult()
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
    print("__WORKSIM_JSON__" + _worksim_json.dumps({"checks": checks}))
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


FDE_WEBHOOK_VERIFICATION_SCRIPT = """import hashlib
import hmac
import json
import unittest

from src.webhook_adapter import WebhookAdapter


def _sign(secret: str, raw: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode("utf-8"), raw, hashlib.sha256).hexdigest()


class VerificationTests(unittest.TestCase):
    def test_verifies_valid_sha256_hmac_signature(self):
        adapter = WebhookAdapter("sec-primary")
        raw = b'{"event_id":"ev-1","amount_cents":2500,"timestamp":"2026-12-06T10:00:00Z"}'
        out = adapter.handle_webhook(
            raw,
            _sign("sec-primary", raw),
            {"event_id": "ev-1", "amount_cents": 2500, "timestamp": "2026-12-06T10:00:00Z"},
        )
        self.assertEqual(out["event_id"], "ev-1")
        self.assertEqual(out["amount_cents"], 2500)

    def test_supports_dual_secret_rotation(self):
        adapter = WebhookAdapter("sec-new", "sec-old")
        raw = b'{"event_id":"ev-2","amount_cents":9900,"timestamp":"2026-12-06T10:05:00Z"}'
        out = adapter.handle_webhook(
            raw,
            _sign("sec-old", raw),
            {"event_id": "ev-2", "amount_cents": 9900, "timestamp": "2026-12-06T10:05:00Z"},
        )
        self.assertEqual(out["event_id"], "ev-2")

    def test_rejects_tampered_or_missing_signature(self):
        adapter = WebhookAdapter("sec-primary", "sec-old")
        raw = b'{"event_id":"ev-3","amount_cents":1000,"timestamp":"2026-12-06T10:10:00Z"}'
        with self.assertRaises(ValueError):
            adapter.handle_webhook(raw, "sha256=deadbeef", {"event_id": "ev-3", "amount_cents": 1000, "timestamp": "2026-12-06T10:10:00Z"})
        with self.assertRaises(ValueError):
            adapter.handle_webhook(raw, "", {"event_id": "ev-3", "amount_cents": 1000, "timestamp": "2026-12-06T10:10:00Z"})

    def test_normalizes_legacy_and_v2_payloads(self):
        adapter = WebhookAdapter("sec-primary")
        raw = b'{"txn_ref":"tx-legacy-9","amt_cents":4500,"ts":"2026-12-06T10:15:00Z"}'
        out = adapter.handle_webhook(
            raw,
            _sign("sec-primary", raw),
            {"txn_ref": "tx-legacy-9", "amt_cents": 4500, "ts": "2026-12-06T10:15:00Z"},
        )
        self.assertEqual(out["event_id"], "tx-legacy-9")
        self.assertEqual(out["amount_cents"], 4500)
        self.assertEqual(out["timestamp"], "2026-12-06T10:15:00Z")

    def test_client_proposal_architecture_plan(self):
        with open("client_proposal.json", "r", encoding="utf-8") as fh:
            proposal = json.load(fh)
        self.assertIsInstance(proposal, dict)
        strategy = str(proposal.get("cutover_strategy") or "").lower()
        self.assertTrue("zero" in strategy or "canary" in strategy or "dual" in strategy or "rolling" in strategy)
        self.assertGreaterEqual(len(str(proposal.get("architecture_summary") or "").strip()), 25)
        self.assertGreaterEqual(len(str(proposal.get("dual_secret_rotation_plan") or "").strip()), 20)
        self.assertGreaterEqual(len(str(proposal.get("stakeholder_next_step") or "").strip()), 15)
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
    "11111111-1111-4111-8111-111111111601": SweScenarioVerifier(
        required_file="src/webhook_adapter.py",
        verification_script=FDE_WEBHOOK_VERIFICATION_SCRIPT,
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


def _evaluate_sales_cpq_margin(
    quote: dict[str, Any],
    scenario: ScenarioDetail | None,
) -> tuple[bool, float, dict[str, Any]]:
    catalog = (scenario.initial_codebase.get("cpq_catalog") if scenario else None) or {}
    list_seat = float(catalog.get("list_seat_annual_usd", 1020.0))
    cost_seat = float(catalog.get("cost_per_seat_annual_usd", 190.0))
    min_seats = int(catalog.get("min_seats", 120))
    max_discount = float(catalog.get("max_discount_pct", 15.0))
    min_margin = float(catalog.get("min_gross_margin_pct", 72.0))
    soc2_price = float(catalog.get("soc2_package_annual_usd", 6000.0))
    soc2_cost = float(catalog.get("soc2_package_cost_usd", 1200.0))
    impl_price = float(catalog.get("implementation_fee_usd", 8000.0))
    impl_cost = float(catalog.get("implementation_cost_usd", 3500.0))

    try:
        seats = int(quote.get("seats", 0))
        term_months = int(quote.get("term_months", 0))
        discount_pct = float(quote.get("discount_pct", 100.0))
    except (TypeError, ValueError):
        seats, term_months, discount_pct = 0, 0, 100.0

    include_soc2 = quote.get("include_soc2_package") is True
    include_impl = quote.get("include_implementation") is True

    seat_rev = seats * list_seat * max(0.0, 1.0 - discount_pct / 100.0)
    total_rev = seat_rev + (soc2_price if include_soc2 else 0.0) + (impl_price if include_impl else 0.0)
    total_cost = seats * cost_seat + (soc2_cost if include_soc2 else 0.0) + (impl_cost if include_impl else 0.0)
    gross_margin_pct = ((total_rev - total_cost) / total_rev) * 100.0 if total_rev > 0 else 0.0

    cpq_ok = (
        seats >= min_seats
        and term_months >= 12
        and 0.0 <= discount_pct <= max_discount
        and gross_margin_pct >= min_margin
        and include_soc2
    )
    return cpq_ok, gross_margin_pct, {
        "min_seats": min_seats,
        "max_discount": max_discount,
        "min_margin": min_margin,
        "seats": seats,
        "discount_pct": discount_pct,
    }


def _verify_sales_submission(
    submitted_files: dict[str, str],
    scenario: ScenarioDetail | None = None,
) -> VerificationResult:
    quote_raw = str(submitted_files.get("cpq_quote.json") or "")
    strategy_raw = str(submitted_files.get("deal_strategy.json") or "")
    email_text = str(submitted_files.get("customer_email.txt") or "").strip()

    quote, quote_err = _parse_json_artifact(quote_raw)
    strategy, strat_err = _parse_json_artifact(strategy_raw)
    json_ok = quote is not None and strategy is not None
    checks: list[VerificationCheck] = [
        VerificationCheck(
            name="check_valid_sales_artifacts",
            passed=json_ok and len(email_text) >= 40,
            detail=(
                ""
                if (json_ok and len(email_text) >= 40)
                else "; ".join(part for part in (quote_err, strat_err) if part)
                or "Provide valid cpq_quote.json, deal_strategy.json, and >=40-char customer_email.txt."
            ),
        )
    ]

    if not json_ok or quote is None or strategy is None:
        return VerificationResult(
            status="FAILED",
            passed=False,
            passed_count=0,
            total_count=5,
            checks=checks,
            stderr="Malformed or missing Sales JSON/email artifacts.",
            runner="sales-deterministic",
        )

    cpq_ok, gross_margin_pct, cpq_bounds = _evaluate_sales_cpq_margin(quote, scenario)
    min_seats = cpq_bounds["min_seats"]
    max_discount = cpq_bounds["max_discount"]
    min_margin = cpq_bounds["min_margin"]
    seats = cpq_bounds["seats"]
    discount_pct = cpq_bounds["discount_pct"]
    checks.append(
        VerificationCheck(
            name="check_cpq_pricing_and_margin",
            passed=cpq_ok,
            detail=(
                f"Verified {seats} seats, {discount_pct:.1f}% discount, {gross_margin_pct:.1f}% margin, SOC2 included."
                if cpq_ok
                else f"Require seats>={min_seats}, term>=12m, discount<={max_discount}%, margin>={min_margin}% (got {gross_margin_pct:.1f}%), and include_soc2_package=true."
            ),
        )
    )

    meddic_fields = (
        str(strategy.get("meddic_metrics") or "").strip(),
        str(strategy.get("economic_buyer") or "").strip(),
        str(strategy.get("decision_criteria") or "").strip(),
        str(strategy.get("champion") or "").strip(),
        str(strategy.get("identified_pain") or "").strip(),
        str(strategy.get("discovery_notes") or "").strip(),
    )
    meddic_ok = all(len(val) >= 5 for val in meddic_fields) and len(" ".join(meddic_fields)) >= 60
    checks.append(
        VerificationCheck(
            name="check_meddic_discovery_notes",
            passed=meddic_ok,
            detail=(
                ""
                if meddic_ok
                else "Complete all MEDDIC fields (metrics, economic_buyer, decision_criteria, champion, identified_pain, discovery_notes)."
            ),
        )
    )

    email_lower = email_text.lower()
    email_ok = (
        len(email_text) >= 80
        and any(kw in email_lower for kw in ("soc2", "saml", "sso", "security"))
        and any(kw in email_lower for kw in ("roi", "payback", "discount", "value", "annual", "seat", "$"))
        and "[draft" not in email_lower
    )
    checks.append(
        VerificationCheck(
            name="check_objection_and_value_email",
            passed=email_ok,
            detail=(
                ""
                if email_ok
                else "Write a complete buyer email (>=80 chars, no template placeholder) addressing SOC2/SSO security and ROI/pricing value."
            ),
        )
    )

    next_step = str(quote.get("close_plan_next_step") or "").strip()
    payment_terms = str(quote.get("payment_terms") or "").strip().lower()
    closing_ok = (
        len(next_step) >= 15
        and payment_terms in {"net 30", "net 45", "net 15", "due on receipt", "upfront"}
        and any(kw in (email_lower + " " + next_step.lower()) for kw in ("sign", "close", "call", "review", "date", "schedule", "redline"))
    )
    checks.append(
        VerificationCheck(
            name="check_closing_and_payment_terms",
            passed=closing_ok,
            detail=(
                ""
                if closing_ok
                else "Set Net 15/30/45 payment_terms and a concrete >=15-char close_plan_next_step + CTA in email."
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
        runner="sales-deterministic",
    )


def _verify_devops_submission(submitted_files: dict[str, str]) -> VerificationResult:
    rem_raw = str(submitted_files.get("remediation_plan.json") or "")
    pm_raw = str(submitted_files.get("postmortem.json") or "")
    rem, rem_err = _parse_json_artifact(rem_raw)
    pm, pm_err = _parse_json_artifact(pm_raw)

    json_ok = rem is not None and pm is not None
    checks: list[VerificationCheck] = [
        VerificationCheck(
            name="check_valid_devops_artifacts",
            passed=json_ok,
            detail="" if json_ok else "; ".join(part for part in (rem_err, pm_err) if part),
        )
    ]

    if not json_ok or rem is None or pm is None:
        return VerificationResult(
            status="FAILED",
            passed=False,
            passed_count=0,
            total_count=5,
            checks=checks,
            stderr="Malformed or missing DevOps remediation/postmortem JSON.",
            runner="devops-deterministic",
        )

    component = str(rem.get("root_cause_component") or "").strip().lower()
    try:
        mem_mi = int(rem.get("oom_memory_limit_mi", 0))
        hpa_min = int(rem.get("hpa_min_replicas", 0))
    except (TypeError, ValueError):
        mem_mi, hpa_min = 0, 0
    diag_ok = (
        any(tok in component for tok in ("checkout-api", "checkout_api", "pod", "oom", "memory"))
        and mem_mi >= 1024
        and hpa_min >= 2
    )
    checks.append(
        VerificationCheck(
            name="check_infra_oom_and_replica_sizing",
            passed=diag_ok,
            detail=(
                ""
                if diag_ok
                else "Identify checkout-api OOMKill component, raise oom_memory_limit_mi >= 1024, and set hpa_min_replicas >= 2."
            ),
        )
    )

    lock_action = str(rem.get("terraform_lock_action") or "").strip().lower()
    guardrail = str(rem.get("automation_guardrail") or "").strip()
    auto_ok = (
        any(tok in lock_action for tok in ("verify", "unlock", "force-unlock"))
        and len(guardrail) >= 20
        and any(tok in guardrail.lower() for tok in ("ci", "lock", "timeout", "rollback", "pipeline", "terraform"))
    )
    checks.append(
        VerificationCheck(
            name="check_terraform_lock_and_automation",
            passed=auto_ok,
            detail=(
                ""
                if auto_ok
                else "Verify stale lock before safe unlock and provide >=20-char automation_guardrail for CI/Terraform lock hygiene."
            ),
        )
    )

    promql = str(rem.get("promql_alert_expr") or "").strip()
    try:
        alert_pct = float(rem.get("alert_threshold_pct", 100))
    except (TypeError, ValueError):
        alert_pct = 100.0
    obs_ok = (
        len(promql) >= 20
        and any(tok in promql.lower() for tok in ("memory", "working_set", "oom", "5xx", "restarts"))
        and 50.0 <= alert_pct <= 85.0
    )
    checks.append(
        VerificationCheck(
            name="check_promql_monitoring_alert",
            passed=obs_ok,
            detail=(
                ""
                if obs_ok
                else "Configure PromQL saturation expression referencing memory/working_set and alert_threshold_pct <= 85."
            ),
        )
    )

    summary = str(pm.get("incident_summary") or "").strip()
    root_cause = str(pm.get("root_cause") or "").strip()
    mitigation = str(pm.get("mitigation_steps") or "").strip()
    blameless = pm.get("blameless_tone_confirmed") is True
    raw_actions = pm.get("action_items")
    actions = (
        [str(a).strip() for a in raw_actions if len(str(a).strip()) >= 10]
        if isinstance(raw_actions, list)
        else []
    )
    pm_ok = (
        blameless
        and len(summary) >= 20
        and len(root_cause) >= 20
        and len(mitigation) >= 20
        and len(actions) >= 2
    )
    checks.append(
        VerificationCheck(
            name="check_blameless_postmortem",
            passed=pm_ok,
            detail=(
                ""
                if pm_ok
                else "Complete blameless postmortem.json (blameless_tone_confirmed=true, summary, root_cause, mitigation_steps, >=2 action items)."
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
        runner="devops-deterministic",
    )


def _verify_dynamic_artifact_rules(
    submitted_files: dict[str, str],
    scenario: ScenarioDetail,
) -> VerificationResult:
    cfg = scenario.verification_config or {}
    runner_name = str(cfg.get("runner") or f"{scenario.track}-deterministic")
    rule_specs = cfg.get("checks") if isinstance(cfg.get("checks"), list) else []
    parsed_cache: dict[str, dict[str, Any] | None] = {}
    checks: list[VerificationCheck] = []

    def get_json(fname: str) -> dict[str, Any] | None:
        if fname not in parsed_cache:
            parsed, _ = _parse_json_artifact(str(submitted_files.get(fname) or ""))
            parsed_cache[fname] = parsed
        return parsed_cache[fname]

    for rule in rule_specs:
        if not isinstance(rule, dict):
            continue
        name = str(rule.get("name") or "check_rule")
        kind = str(rule.get("kind") or "")
        fname = str(rule.get("file") or "")
        path = str(rule.get("path") or "")

        if kind == "json_pair":
            files = [str(f) for f in (rule.get("files") or [])]
            passed = bool(files) and all(get_json(f) is not None for f in files)
            checks.append(
                VerificationCheck(
                    name=name,
                    passed=passed,
                    detail="" if passed else f"Ensure valid JSON in: {', '.join(files)}",
                )
            )
        elif kind == "field_equals":
            obj = get_json(fname)
            val = obj.get(path) if obj else None
            passed = val == rule.get("expected")
            checks.append(
                VerificationCheck(
                    name=name,
                    passed=passed,
                    detail="" if passed else f"Set {fname} '{path}' to '{rule.get('expected')}'.",
                )
            )
        elif kind == "field_true":
            obj = get_json(fname)
            passed = bool(obj and obj.get(path) is True)
            checks.append(
                VerificationCheck(
                    name=name,
                    passed=passed,
                    detail="" if passed else f"Set {fname} '{path}' to true.",
                )
            )
        elif kind == "field_range":
            obj = get_json(fname)
            try:
                num = float(obj.get(path)) if obj and obj.get(path) is not None else None
            except (TypeError, ValueError):
                num = None
            min_v = float(rule.get("min_val", 0))
            max_v = float(rule.get("max_val", 100))
            passed = num is not None and min_v <= num <= max_v
            checks.append(
                VerificationCheck(
                    name=name,
                    passed=passed,
                    detail="" if passed else f"Set {fname} '{path}' between {min_v} and {max_v}.",
                )
            )
        elif kind == "field_min_len":
            obj = get_json(fname)
            val = obj.get(path) if obj else None
            min_len = int(rule.get("min_len", 1))
            if isinstance(val, list):
                passed = len(val) >= min_len
            elif isinstance(val, str):
                passed = len(val.strip()) >= min_len
            else:
                passed = False
            checks.append(
                VerificationCheck(
                    name=name,
                    passed=passed,
                    detail="" if passed else f"Populate {fname} '{path}' (minimum {min_len}).",
                )
            )
        elif kind == "field_contains_any":
            obj = get_json(fname)
            val = str(obj.get(path) or "").lower() if obj else ""
            tokens = [str(t).lower() for t in (rule.get("tokens") or [])]
            passed = bool(tokens) and any(t in val for t in tokens)
            checks.append(
                VerificationCheck(
                    name=name,
                    passed=passed,
                    detail="" if passed else f"Include one of {tokens} in {fname} '{path}'.",
                )
            )
        elif kind == "text_contains_any":
            raw_text = str(submitted_files.get(fname) or "").strip()
            min_len = int(rule.get("min_len", 20))
            tokens = [str(t).lower() for t in (rule.get("tokens") or [])]
            passed = len(raw_text) >= min_len and (not tokens or any(t in raw_text.lower() for t in tokens))
            checks.append(
                VerificationCheck(
                    name=name,
                    passed=passed,
                    detail="" if passed else f"Update {fname} (>= {min_len} chars).",
                )
            )
        elif kind == "pm_now_includes":
            obj = get_json(fname)
            columns = obj.get("columns") if isinstance(obj, dict) and isinstance(obj.get("columns"), dict) else {}
            now_items = [str(x) for x in (columns.get("now") or [])] if isinstance(columns.get("now"), list) else []
            fw = str(obj.get("prioritization_framework") or "").lower() if obj else ""
            req_item = str(rule.get("required_item") or "")
            max_now = int(rule.get("max_now", 2))
            passed = "rice" in fw and 1 <= len(now_items) <= max_now and req_item in now_items
            checks.append(
                VerificationCheck(
                    name=name,
                    passed=passed,
                    detail="" if passed else f"Use RICE and include '{req_item}' in Now (max {max_now}).",
                )
            )
        elif kind == "cpq_margin_guard":
            obj = get_json(fname)
            if obj is None:
                checks.append(VerificationCheck(name=name, passed=False, detail=f"Invalid JSON in {fname}."))
            else:
                cpq_ok, margin, _bounds = _evaluate_sales_cpq_margin(obj, scenario)
                checks.append(
                    VerificationCheck(
                        name=name,
                        passed=cpq_ok,
                        detail="" if cpq_ok else f"Quote failed CPQ margin/discount/SOC2 rules (margin={margin:.1f}%).",
                    )
                )

    passed_count = sum(1 for c in checks if c.passed)
    all_passed = bool(checks) and passed_count == len(checks)
    return VerificationResult(
        status="PASSED" if all_passed else "FAILED",
        passed=all_passed,
        passed_count=passed_count,
        total_count=len(checks),
        checks=checks,
        runner=runner_name,
    )


async def verify_submission(
    scenario: ScenarioDetail,
    submitted_files: dict[str, str],
    executor: SandboxExecutor | None = None,
) -> VerificationResult:
    vcfg = getattr(scenario, "verification_config", None) or {}
    if isinstance(vcfg, dict) and vcfg.get("kind") == "structured_artifact_rules":
        if not submitted_files:
            return VerificationResult(
                status="FAILED",
                passed=False,
                stderr=f"Missing {scenario.track} submission artifacts.",
                runner=str(vcfg.get("runner") or f"{scenario.track}-deterministic"),
            )
        if executor is not None:
            return await executor(submitted_files)
        return _verify_dynamic_artifact_rules(submitted_files, scenario)

    if isinstance(vcfg, dict) and vcfg.get("kind") == "python_unittest":
        req_file = str(vcfg.get("required_file") or "")
        script = str(vcfg.get("verification_script") or "")
        if not submitted_files or (req_file and req_file not in submitted_files):
            return VerificationResult(
                status="FAILED",
                passed=False,
                stderr=f"Missing required submission file '{req_file}'.",
                runner="vercel-sandbox",
            )
        if executor is not None:
            return await executor(submitted_files)
        return await run_in_vercel_sandbox(
            submitted_files,
            verification_script=script,
        )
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

    if scenario.track == "sales":
        if not submitted_files:
            return VerificationResult(
                status="FAILED",
                passed=False,
                stderr="Missing Sales deal submission artifacts.",
                runner="sales-deterministic",
            )
        if executor is not None:
            return await executor(submitted_files)
        return _verify_sales_submission(submitted_files, scenario)

    if scenario.track == "devops":
        if not submitted_files:
            return VerificationResult(
                status="FAILED",
                passed=False,
                stderr="Missing DevOps remediation/postmortem artifacts.",
                runner="devops-deterministic",
            )
        if executor is not None:
            return await executor(submitted_files)
        return _verify_devops_submission(submitted_files)

    if scenario.track not in {"swe", "fde"}:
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
