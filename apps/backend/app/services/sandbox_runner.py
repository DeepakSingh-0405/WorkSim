import json
from datetime import timedelta
from typing import Any, Awaitable, Callable

import anyio
from vercel import sandbox

from app.config import get_settings
from app.schemas.scenario import ScenarioDetail
from app.schemas.session import VerificationCheck, VerificationResult

MAX_OUTPUT_CHARS = 4000

# Deterministic authoritative test harness run inside the isolated sandbox (stdlib unittest only, no network).
SWE_CHECKOUT_VERIFICATION_SCRIPT = """import json
import unittest

from src.payment_worker import PaymentWorker


class FakeGateway:
    def __init__(self):
        self.calls = []

    def charge(self, order_id: str, amount_cents: int, key: str) -> None:
        self.calls.append((order_id, amount_cents, key))


class CheckoutVerificationTests(unittest.TestCase):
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


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(CheckoutVerificationTests)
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


async def run_in_vercel_sandbox(files: dict[str, str]) -> VerificationResult:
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
                    SWE_CHECKOUT_VERIFICATION_SCRIPT,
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
    if not submitted_files or "src/payment_worker.py" not in submitted_files:
        return VerificationResult(
            status="FAILED",
            passed=False,
            stderr="Missing required submission file 'src/payment_worker.py'.",
        )

    runner = executor or run_in_vercel_sandbox
    return await runner(submitted_files)
