import json
import subprocess
import sys
import tempfile
from copy import deepcopy
from pathlib import Path

import pytest

from app.schemas.scenario import ScenarioDetail
from app.schemas.session import RecordEventRequest, SubmitSessionRequest, VerificationResult
from app.services import ai_assistant, learning, sandbox_runner, sessions as session_service
from app.services.auth import AuthenticatedUser
from tests.test_ml_track import FakeSupabaseClient


def _execute_verification_locally(
    files: dict[str, str],
    verification_script: str,
) -> VerificationResult:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        src_dir = root / "src"
        src_dir.mkdir(parents=True, exist_ok=True)
        (src_dir / "__init__.py").write_text("", encoding="utf-8")
        for rel_path, content in files.items():
            target = root / rel_path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        script_path = root / "_worksim_verify.py"
        script_path.write_text(verification_script, encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, str(script_path)],
            cwd=str(root),
            capture_output=True,
            text=True,
            timeout=15,
        )
        return sandbox_runner.parse_verification_output(proc.stdout, proc.stderr, proc.returncode)

FDE_SCENARIO_ID = "11111111-1111-4111-8111-111111111601"

FIXED_ADAPTER_CODE = """import hashlib
import hmac
from typing import Any


class WebhookAdapter:
    def __init__(self, primary_secret: str, secondary_secret: str | None = None) -> None:
        self.primary_secret = primary_secret
        self.secondary_secret = secondary_secret

    def verify_signature(self, payload_bytes: bytes, signature_header: str) -> bool:
        if not signature_header or not signature_header.startswith("sha256="):
            return False
        provided = signature_header.split("=", 1)[1].strip()
        for secret in (self.primary_secret, self.secondary_secret):
            if not secret:
                continue
            expected = hmac.new(secret.encode("utf-8"), payload_bytes, hashlib.sha256).hexdigest()
            if hmac.compare_digest(provided, expected):
                return True
        return False

    def normalize_payload(self, body: dict[str, Any]) -> dict[str, Any]:
        event_id = body.get("event_id") or body.get("txn_ref")
        amount = body.get("amount_cents") if "amount_cents" in body else body.get("amt_cents")
        timestamp = body.get("timestamp") or body.get("ts")
        if event_id is None or amount is None or timestamp is None:
            raise ValueError("Missing required webhook fields")
        return {
            "event_id": str(event_id),
            "amount_cents": int(amount),
            "timestamp": str(timestamp),
        }

    def handle_webhook(self, payload_bytes: bytes, signature_header: str, body: dict[str, Any]) -> dict[str, Any]:
        if not self.verify_signature(payload_bytes, signature_header):
            raise ValueError("Invalid webhook signature")
        return self.normalize_payload(body)
"""

FDE_SCENARIO = {
    "id": FDE_SCENARIO_ID,
    "track": "fde",
    "title": "Meridian Bank Webhook Adapter & HMAC Rotation Migration",
    "difficulty": "intermediate",
    "summary": "Build constant-time HMAC-SHA256 webhook adapter with dual-secret rotation and zero-downtime migration plan.",
    "initial_codebase": {
        "task": {
            "channel": "#fde-meridian-bank",
            "objective": "Ship verified webhook adapter and zero-downtime proposal.",
            "acceptance_criteria": ["Review Client Brief", "Fix src/webhook_adapter.py", "Coordinate in #fde-meridian-bank"],
        },
        "client_brief": {
            "client_name": "Meridian Bank",
            "executive_sponsor": "Claire Novak (VP Payments)",
            "technical_contact": "Arjun Mehta",
            "go_live_window": "Friday 22:00 UTC",
            "requirements": ["HMAC-SHA256 verification", "Dual-secret rotation", "Legacy payload support"],
        },
        "files": {
            "src/webhook_adapter.py": {
                "language": "python",
                "content": (
                    "class WebhookAdapter:\n"
                    "    def __init__(self, primary_secret: str, secondary_secret: str | None = None):\n"
                    "        self.primary_secret = primary_secret\n"
                    "        self.secondary_secret = secondary_secret\n"
                    "    def verify_signature(self, payload_bytes: bytes, signature_header: str) -> bool:\n"
                    "        return bool(signature_header)\n"
                    "    def normalize_payload(self, body: dict) -> dict:\n"
                    "        return {'event_id': body['event_id'], 'amount_cents': body['amount_cents'], 'timestamp': body['timestamp']}\n"
                    "    def handle_webhook(self, payload_bytes: bytes, signature_header: str, body: dict) -> dict:\n"
                    "        if not self.verify_signature(payload_bytes, signature_header):\n"
                    "            raise ValueError('bad')\n"
                    "        return self.normalize_payload(body)\n"
                ),
            },
            "client_proposal.json": {
                "language": "json",
                "content": json.dumps(
                    {
                        "architecture_summary": "",
                        "cutover_strategy": "big_bang",
                        "dual_secret_rotation_plan": "",
                        "stakeholder_next_step": "",
                    }
                ),
            },
        },
        "timeline_events": [],
    },
    "initial_logs": [
        {"id": "f-1", "timestamp": "2026-12-06T11:02:00Z", "level": "ERROR", "service": "bridge", "message": "KeyError: event_id on legacy txn_ref"}
    ],
    "sla_seconds": 1800,
    "burn_rate_per_min": 150.0,
    "rubric_weights": {
        "Client Engineering": 25,
        "Rapid Prototyping": 20,
        "Technical Communication": 20,
        "Solution Architecture": 20,
        "Stakeholder Management": 15,
    },
}

FDE_RESOURCES = [
    {
        "id": f"22222222-2222-4222-8222-22222222270{i}",
        "track": "fde",
        "dimension": dim,
        "topic": "FDE",
        "title": f"{dim} Guide",
        "source_url": "https://docs.stripe.com/webhooks/signature",
        "difficulty": "intermediate",
        "estimated_reading_minutes": 10,
        "summary": "Summary",
        "snippet": "Snippet",
        "takeaways": ["Point 1"],
        "is_canonical": True,
    }
    for i, dim in enumerate(
        [
            "Client Engineering",
            "Rapid Prototyping",
            "Technical Communication",
            "Solution Architecture",
            "Stakeholder Management",
        ],
        start=1,
    )
]


def _make_fde_fake_client() -> FakeSupabaseClient:
    client = FakeSupabaseClient()
    client.db["profiles"] = [
        {"id": "fde-u-1", "email": "fde@worksim.test", "full_name": "Forward Deployed Eng", "selected_track": "fde"}
    ]
    client.db["scenarios"] = [deepcopy(FDE_SCENARIO)]
    client.db["learning_resources"] = deepcopy(FDE_RESOURCES)
    return client


def test_fde_assistant_context_and_buggy_vs_fixed_verifier() -> None:
    scenario = ScenarioDetail.model_validate(FDE_SCENARIO)
    msgs = ai_assistant.build_bounded_context(
        scenario,
        {"files": {"src/webhook_adapter.py": FDE_SCENARIO["initial_codebase"]["files"]["src/webhook_adapter.py"]["content"]}},
        "How should we support dual-secret rotation?",
    )
    assert "Forward Deployed Engineer" in msgs[0]["content"]
    assert "Meridian Bank" in msgs[1]["content"]

    buggy_files = {k: v["content"] for k, v in FDE_SCENARIO["initial_codebase"]["files"].items()}
    buggy_res = _execute_verification_locally(buggy_files, sandbox_runner.FDE_WEBHOOK_VERIFICATION_SCRIPT)
    assert buggy_res.passed is False

    fixed_files = {
        "src/webhook_adapter.py": FIXED_ADAPTER_CODE,
        "client_proposal.json": json.dumps(
            {
                "architecture_summary": "Anti-corruption webhook adapter verifying SHA-256 HMAC and normalizing legacy schemas.",
                "cutover_strategy": "zero_downtime_rolling",
                "dual_secret_rotation_plan": "Accept primary_secret and secondary_secret in memory during 24h key rotation window.",
                "stakeholder_next_step": "Confirm Meridian Bank InfoSec and Claire Novak sign-off before Friday 22:00 UTC cutover.",
            }
        ),
    }
    fixed_res = _execute_verification_locally(fixed_files, sandbox_runner.FDE_WEBHOOK_VERIFICATION_SCRIPT)
    assert fixed_res.passed is True
    assert fixed_res.passed_count == 5


@pytest.mark.anyio
async def test_fde_full_evaluation_scorecard_and_learning_hub(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "")
    fake = _make_fde_fake_client()
    user = AuthenticatedUser(id="fde-u-1", email="fde@worksim.test")

    session = session_service.create_or_resume_session(fake, user, FDE_SCENARIO_ID)
    session_service.record_session_event(
        fake, user, session.id, RecordEventRequest(type="artifact_inspected", payload={"surface": "client_brief", "detail": "meridian_bank"})
    )
    session_service.record_session_event(
        fake, user, session.id, RecordEventRequest(type="log_inspected", payload={"filter": "KeyError"})
    )
    session_service.record_session_event(
        fake,
        user,
        session.id,
        RecordEventRequest(
            type="slack_message",
            payload={"text": "Fixed HMAC-SHA256 verification using hmac.compare_digest and dual-secret rotation for Meridian Bank."},
        ),
    )
    session_service.record_session_event(
        fake,
        user,
        session.id,
        RecordEventRequest(
            type="slack_message",
            payload={"text": "Zero-downtime cutover plan and legacy schema normalization verified ahead of Friday window."},
        ),
    )

    files = {
        "src/webhook_adapter.py": FIXED_ADAPTER_CODE,
        "client_proposal.json": json.dumps(
            {
                "architecture_summary": "Anti-corruption webhook adapter verifying SHA-256 HMAC and normalizing legacy schemas.",
                "cutover_strategy": "zero_downtime_rolling",
                "dual_secret_rotation_plan": "Accept primary_secret and secondary_secret in memory during 24h key rotation window.",
                "stakeholder_next_step": "Confirm Meridian Bank InfoSec and Claire Novak sign-off before Friday 22:00 UTC cutover.",
            }
        ),
    }
    session_service.submit_session(fake, user, session.id, SubmitSessionRequest(files=files))

    async def fake_executor(submitted_files: dict[str, str]):
        return _execute_verification_locally(submitted_files, sandbox_runner.FDE_WEBHOOK_VERIFICATION_SCRIPT)

    scorecard = await session_service.evaluate_session(fake, user, session.id, executor=fake_executor)
    assert scorecard.overall_score == 100.0
    assert scorecard.verification["passed_count"] == 5
    assert set(scorecard.dimension_scores.keys()) == set(FDE_SCENARIO["rubric_weights"].keys())

    hub = learning.get_learning_hub(fake, user, "fde")
    assert len(hub.resources) == 5
    assert hub.skill_scores["Client Engineering"] == 100.0
