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


async def verify_submission(
    scenario: ScenarioDetail,
    submitted_files: dict[str, str],
    executor: SandboxExecutor | None = None,
) -> VerificationResult:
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
