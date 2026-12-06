import json
from copy import deepcopy

import pytest

from app.schemas.scenario import ScenarioDetail
from app.schemas.session import RecordEventRequest, SubmitSessionRequest
from app.services import ai_assistant, learning, sandbox_runner, sessions as session_service
from app.services.auth import AuthenticatedUser
from tests.test_ml_track import FakeSupabaseClient

DEVOPS_SCENARIO_ID = "11111111-1111-4111-8111-111111111501"

DEVOPS_SCENARIO = {
    "id": DEVOPS_SCENARIO_ID,
    "track": "devops",
    "title": "K8s Checkout API OOMKill & Terraform Lock Outage",
    "difficulty": "intermediate",
    "summary": "Diagnose simulated OOMKill and stale Terraform lock, define PromQL alert, and author blameless post-mortem.",
    "initial_codebase": {
        "task": {
            "channel": "#sre-prod-sev1",
            "objective": "Mitigate OOMKill and Terraform lock safely.",
            "acceptance_criteria": ["Run CLI checks", "Update remediation_plan.json", "Write postmortem.json"],
        },
        "topology": [
            {"id": "node-api", "name": "checkout-api-7d9f", "kind": "Deployment", "status": "CRITICAL", "detail": "OOMKilled 512Mi"}
        ],
        "grafana_metrics": [
            {"id": "m-mem", "panel": "container_memory_working_set_bytes", "current": "512Mi / 512Mi (100%)", "baseline": "290Mi / 1024Mi", "pct": 100, "severity": "CRITICAL"}
        ],
        "runbooks": [
            {"id": "RB-01", "title": "Mitigate OOMKill", "steps": ["Raise limit >= 1024Mi"]}
        ],
        "simulated_cli": {
            "kubectl get pods": "checkout-api-7d9f-abc12 0/1 CrashLoopBackOff 14 22m",
            "terraform lock-info": "Lock ID: tf-lock-8891a (STALE)",
        },
        "files": {
            "remediation_plan.json": {
                "language": "json",
                "content": json.dumps(
                    {
                        "root_cause_component": "unknown",
                        "oom_memory_limit_mi": 512,
                        "hpa_min_replicas": 1,
                        "terraform_lock_action": "wait",
                        "automation_guardrail": "",
                        "promql_alert_expr": "",
                        "alert_threshold_pct": 99,
                    }
                ),
            },
            "postmortem.json": {
                "language": "json",
                "content": json.dumps(
                    {
                        "incident_summary": "",
                        "root_cause": "",
                        "blameless_tone_confirmed": False,
                        "mitigation_steps": "",
                        "action_items": [],
                    }
                ),
            },
        },
        "timeline_events": [],
    },
    "initial_logs": [
        {"id": "d-1", "timestamp": "2026-12-06T08:42:10Z", "level": "ERROR", "service": "kubelet", "message": "OOMKilled limit=512Mi exit=137"}
    ],
    "sla_seconds": 1800,
    "burn_rate_per_min": 160.0,
    "rubric_weights": {
        "Infrastructure Diagnosis": 25,
        "Incident Response": 25,
        "Automation & Tooling": 20,
        "Monitoring & Alerting": 15,
        "Post-Mortem Documentation": 15,
    },
}

DEVOPS_RESOURCES = [
    {
        "id": f"22222222-2222-4222-8222-22222222260{i}",
        "track": "devops",
        "dimension": dim,
        "topic": "SRE",
        "title": f"{dim} Guide",
        "source_url": "https://sre.google/sre-book/managing-incidents/",
        "difficulty": "intermediate",
        "estimated_reading_minutes": 11,
        "summary": "Summary",
        "snippet": "Snippet",
        "takeaways": ["Point 1"],
        "is_canonical": True,
    }
    for i, dim in enumerate(
        [
            "Infrastructure Diagnosis",
            "Incident Response",
            "Automation & Tooling",
            "Monitoring & Alerting",
            "Post-Mortem Documentation",
        ],
        start=1,
    )
]


def _make_devops_fake_client() -> FakeSupabaseClient:
    client = FakeSupabaseClient()
    client.db["profiles"] = [
        {"id": "sre-u-1", "email": "sre@worksim.test", "full_name": "Staff SRE", "selected_track": "devops"}
    ]
    client.db["scenarios"] = [deepcopy(DEVOPS_SCENARIO)]
    client.db["learning_resources"] = deepcopy(DEVOPS_RESOURCES)
    return client


def _valid_devops_files() -> dict[str, str]:
    return {
        "remediation_plan.json": json.dumps(
            {
                "root_cause_component": "checkout-api pod OOMKilled at 512Mi memory limit",
                "oom_memory_limit_mi": 1536,
                "hpa_min_replicas": 3,
                "terraform_lock_action": "verify_stale_then_force_unlock_tf_lock_8891a",
                "automation_guardrail": "Enforce CI job timeout lock release and pre-deploy canary smoke rollback.",
                "promql_alert_expr": "container_memory_working_set_bytes / kube_pod_container_resource_limits > 0.80",
                "alert_threshold_pct": 80,
            }
        ),
        "postmortem.json": json.dumps(
            {
                "incident_summary": "Checkout API suffered 34.2% 5xx errors due to pod OOMKills paired with a stale CI Terraform lock.",
                "root_cause": "Memory working set exceeded 512Mi pod limit after payload spike while ci-runner-04 left lock tf-lock-8891a.",
                "blameless_tone_confirmed": True,
                "mitigation_steps": "Verified stale lock, cleared tf-lock-8891a, raised container memory limit to 1536Mi, and enabled 3 min replicas.",
                "action_items": [
                    "SRE Platform: Add PromQL saturation alert at 80% memory working set (Due Dec 10)",
                    "DevInfra: Add CI SIGTERM trap to auto-release Terraform locks on timeout (Due Dec 12)",
                ],
            }
        ),
    }


def test_devops_simulated_cli_and_assistant_context() -> None:
    fake = _make_devops_fake_client()
    user = AuthenticatedUser(id="sre-u-1", email="sre@worksim.test")
    session = session_service.create_or_resume_session(fake, user, DEVOPS_SCENARIO_ID)

    updated = session_service.record_session_event(
        fake, user, session.id, RecordEventRequest(type="terminal_command", payload={"command": "kubectl get pods"})
    )
    assert "CrashLoopBackOff" in updated.current_state["terminal_history"][-1]["output"]

    scenario = ScenarioDetail.model_validate(DEVOPS_SCENARIO)
    msgs = ai_assistant.build_bounded_context(scenario, updated.current_state, "Is tf-lock-8891a safe to clear?")
    assert "Principal Site Reliability Engineer" in msgs[0]["content"]
    assert "checkout-api-7d9f=CRITICAL" in msgs[1]["content"]


@pytest.mark.anyio
async def test_devops_verification_rejects_under_sized_memory_and_missing_postmortem() -> None:
    scenario = ScenarioDetail.model_validate(DEVOPS_SCENARIO)
    starter_only = {
        k: v["content"] for k, v in DEVOPS_SCENARIO["initial_codebase"]["files"].items()
    }
    res = await sandbox_runner.verify_submission(scenario, starter_only)
    assert res.passed is False
    assert res.runner == "devops-deterministic"
    assert res.passed_count == 1  # valid JSON only


@pytest.mark.anyio
async def test_devops_full_evaluation_scorecard_and_learning_hub(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "")
    fake = _make_devops_fake_client()
    user = AuthenticatedUser(id="sre-u-1", email="sre@worksim.test")

    session = session_service.create_or_resume_session(fake, user, DEVOPS_SCENARIO_ID)
    session_service.record_session_event(
        fake, user, session.id, RecordEventRequest(type="terminal_command", payload={"command": "kubectl get pods"})
    )
    for surface, detail in (
        ("grafana_dashboard", "container_memory"),
        ("topology_telemetry", "checkout-api-7d9f"),
        ("runbooks", "RB-01"),
    ):
        session_service.record_session_event(
            fake, user, session.id, RecordEventRequest(type="artifact_inspected", payload={"surface": surface, "detail": detail})
        )
    session_service.record_session_event(
        fake,
        user,
        session.id,
        RecordEventRequest(
            type="slack_message",
            payload={"text": "Root cause confirmed: checkout-api OOMKilled (exit 137 at 512Mi) and stale terraform lock tf-lock-8891a."},
        ),
    )
    session_service.record_session_event(
        fake,
        user,
        session.id,
        RecordEventRequest(
            type="slack_message",
            payload={"text": "Runbook RB-01/RB-02 applied: raising memory limit to 1536Mi, rollback check active."},
        ),
    )

    session_service.submit_session(fake, user, session.id, SubmitSessionRequest(files=_valid_devops_files()))
    scorecard = await session_service.evaluate_session(fake, user, session.id)

    assert scorecard.overall_score == 100.0
    assert scorecard.verification["runner"] == "devops-deterministic"
    assert scorecard.verification["passed_count"] == 5
    assert set(scorecard.dimension_scores.keys()) == set(DEVOPS_SCENARIO["rubric_weights"].keys())

    hub = learning.get_learning_hub(fake, user, "devops")
    assert len(hub.resources) == 5
    assert hub.skill_scores["Infrastructure Diagnosis"] == 100.0
