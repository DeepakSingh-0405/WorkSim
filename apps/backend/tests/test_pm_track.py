import json
from copy import deepcopy

import pytest

from app.schemas.scenario import ScenarioDetail
from app.schemas.session import RecordEventRequest, SubmitSessionRequest
from app.services import ai_assistant, learning, sandbox_runner, sessions as session_service
from app.services.auth import AuthenticatedUser
from tests.test_ml_track import FakeSupabaseClient

PM_SCENARIO_ID = "11111111-1111-4111-8111-111111111301"

PM_SCENARIO = {
    "id": PM_SCENARIO_ID,
    "track": "pm",
    "title": "Self-Serve Onboarding Activation Drop",
    "difficulty": "intermediate",
    "summary": "Diagnose Day-7 self-serve onboarding drop in DuckDB, reprioritize roadmap via RICE, author PRD, and align stakeholders.",
    "initial_codebase": {
        "task": {
            "channel": "#pm-growth-warroom",
            "objective": "Restore self-serve activation with RICE roadmap and outcome PRD.",
            "acceptance_criteria": ["Run cohort SQL", "Prioritize RICE Kanban", "Author PRD"],
        },
        "analytics_tables": {
            "signup_cohorts": [
                {"cohort_week": "2026-W01", "segment": "self_serve", "signups": 1240, "activated_day7": 521},
                {"cohort_week": "2026-W04", "segment": "self_serve", "signups": 1350, "activated_day7": 298},
            ],
            "funnel_events": [
                {"step_order": 3, "step_name": "mandatory_saml_sso_gate", "self_serve_drop_pct": 61.5},
            ],
        },
        "roadmap_backlog": [
            {
                "id": "feat-defer-saml",
                "title": "Defer SAML SSO Gate Until Team Invite (>=5 seats)",
                "reach": 1200,
                "impact": 3.0,
                "confidence": 0.9,
                "effort": 2.0,
            },
            {
                "id": "feat-quickstart-templates",
                "title": "Role-Based One-Click Quickstart Templates",
                "reach": 850,
                "impact": 2.0,
                "confidence": 0.85,
                "effort": 2.0,
            },
            {
                "id": "feat-custom-dark-theme",
                "title": "Custom Branded Workspace Themes",
                "reach": 150,
                "impact": 0.5,
                "confidence": 0.6,
                "effort": 4.0,
            },
        ],
        "files": {
            "prd_document.json": {
                "language": "json",
                "content": json.dumps(
                    {
                        "title": "Self-Serve Onboarding Recovery PRD",
                        "target_segment": "self_serve",
                        "problem_statement": "",
                        "sql_evidence_summary": "",
                        "user_stories": [
                            {"id": "US-1", "role": "Self-serve trial user", "goal": "", "acceptance_criteria": ""}
                        ],
                        "north_star_metric": "",
                        "guardrail_metrics": [],
                        "non_goals": "",
                    }
                ),
            },
            "roadmap_plan.json": {
                "language": "json",
                "content": json.dumps(
                    {
                        "prioritization_framework": "gut_feel",
                        "columns": {
                            "now": [],
                            "next": ["feat-custom-dark-theme"],
                            "later": ["feat-defer-saml", "feat-quickstart-templates"],
                        },
                        "rice_rationale": "",
                        "stakeholder_tradeoff_note": "",
                    }
                ),
            },
        },
        "timeline_events": [],
    },
    "initial_logs": [
        {
            "id": "pm-log-1",
            "timestamp": "2026-12-06T09:05:00Z",
            "level": "ERROR",
            "service": "growth-funnel-alert",
            "message": "self_serve cohort 2026-W04 day7_activation=22.1% vs baseline=42.0%",
        }
    ],
    "sla_seconds": 1800,
    "burn_rate_per_min": 120.0,
    "rubric_weights": {
        "User Story Quality": 25,
        "Problem Definition": 20,
        "Prioritization Framework": 20,
        "Stakeholder Alignment": 20,
        "Metrics & Success Criteria": 15,
    },
}

PM_RESOURCES = [
    {
        "id": f"22222222-2222-4222-8222-22222222240{i}",
        "track": "pm",
        "dimension": dim,
        "topic": "Product Management",
        "title": f"{dim} Guide",
        "source_url": "https://www.atlassian.com/agile/project-management/user-stories",
        "difficulty": "intermediate",
        "estimated_reading_minutes": 11,
        "summary": "Summary",
        "snippet": "Snippet",
        "takeaways": ["Point 1"],
        "is_canonical": True,
    }
    for i, dim in enumerate(
        [
            "User Story Quality",
            "Problem Definition",
            "Prioritization Framework",
            "Stakeholder Alignment",
            "Metrics & Success Criteria",
        ],
        start=1,
    )
]


def _make_pm_fake_client() -> FakeSupabaseClient:
    client = FakeSupabaseClient()
    client.db["profiles"] = [
        {"id": "pm-u-1", "email": "pm@worksim.test", "full_name": "PM Lead", "selected_track": "pm"}
    ]
    client.db["scenarios"] = [deepcopy(PM_SCENARIO)]
    client.db["learning_resources"] = deepcopy(PM_RESOURCES)
    return client


def _valid_pm_files() -> dict[str, str]:
    return {
        "prd_document.json": json.dumps(
            {
                "title": "Self-Serve Onboarding Recovery PRD",
                "target_segment": "self_serve",
                "problem_statement": "Mandatory SAML SSO configuration before first project creation dropped self-serve Day-7 activation from 42% to 22.1%.",
                "sql_evidence_summary": "DuckDB cohort query shows 61.5% self-serve drop-off at mandatory_saml_sso_gate and TTFV rising from 10m to 37m in W03-W04.",
                "user_stories": [
                    {
                        "id": "US-1",
                        "role": "Solo self-serve trial user",
                        "goal": "Create and test my first workspace immediately without IT SAML setup.",
                        "acceptance_criteria": "Given a self-serve signup with <5 invited seats, when verifying email, then workspace opens with Quickstart templates.",
                    },
                    {
                        "id": "US-2",
                        "role": "Enterprise workspace admin",
                        "goal": "Enforce mandatory SAML SSO automatically when org seats reach >=5.",
                        "acceptance_criteria": "Given an Enterprise org or >=5 team invites, when configuring access, then SAML SSO remains strictly enforced.",
                    },
                ],
                "north_star_metric": "Self-serve Day-7 workspace activation rate >= 42% and median TTFV <= 12 minutes",
                "guardrail_metrics": [
                    "Enterprise SAML SSO enforcement compliance stays 100%",
                    "Onboarding IT-blocked support ticket volume drops >= 60%",
                ],
                "non_goals": "Custom workspace color palettes and theme marketplace",
            }
        ),
        "roadmap_plan.json": json.dumps(
            {
                "prioritization_framework": "RICE",
                "columns": {
                    "now": ["feat-defer-saml", "feat-quickstart-templates"],
                    "next": ["feat-inapp-checklist"],
                    "later": ["feat-custom-dark-theme"],
                },
                "rice_rationale": "Deferring SAML (RICE 1620) and Quickstart templates (722.5) stay within Engineering's 2-item sprint capacity while dark theme (11.25) moves to Later.",
                "stakeholder_tradeoff_note": "Preserves Enterprise Security SAML gate for >=5 seats and honors Engineering 2-item Now sprint capacity.",
            }
        ),
    }


def test_pm_assistant_context_includes_tables_and_backlog() -> None:
    scenario = ScenarioDetail.model_validate(PM_SCENARIO)
    msgs = ai_assistant.build_bounded_context(
        scenario,
        {"files": {"prd_document.json": "{}"}},
        "How should I prioritize the sprint backlog?",
    )
    assert "Principal Product Manager" in msgs[0]["content"]
    assert "signup_cohorts (2 rows)" in msgs[1]["content"]
    assert "feat-defer-saml" in msgs[1]["content"]


@pytest.mark.anyio
async def test_pm_verification_rejects_malformed_and_starter_artifacts() -> None:
    scenario = ScenarioDetail.model_validate(PM_SCENARIO)
    malformed = await sandbox_runner.verify_submission(
        scenario,
        {"prd_document.json": "{bad-json", "roadmap_plan.json": "{}"},
    )
    assert malformed.passed is False
    assert malformed.status == "FAILED"
    assert malformed.runner == "pm-deterministic"

    starter_only = {
        k: v["content"] for k, v in PM_SCENARIO["initial_codebase"]["files"].items()
    }
    starter_res = await sandbox_runner.verify_submission(scenario, starter_only)
    assert starter_res.passed is False
    assert starter_res.passed_count == 1  # valid JSON only


@pytest.mark.anyio
async def test_pm_full_session_evaluation_scorecard_and_learning_hub(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "")
    fake = _make_pm_fake_client()
    user = AuthenticatedUser(id="pm-u-1", email="pm@worksim.test")

    session = session_service.create_or_resume_session(fake, user, PM_SCENARIO_ID)
    assert session.status == "ACTIVE"

    session_service.record_session_event(
        fake,
        user,
        session.id,
        RecordEventRequest(type="artifact_inspected", payload={"surface": "duckdb_studio", "detail": "cohort_sql"}),
    )
    session_service.record_session_event(
        fake,
        user,
        session.id,
        RecordEventRequest(type="artifact_inspected", payload={"surface": "feature_kanban", "detail": "rice_reorder"}),
    )
    session_service.record_session_event(
        fake,
        user,
        session.id,
        RecordEventRequest(type="artifact_inspected", payload={"surface": "prd_editor", "detail": "prd_document.json"}),
    )
    session_service.record_session_event(
        fake,
        user,
        session.id,
        RecordEventRequest(
            type="slack_message",
            payload={
                "text": "DuckDB SQL confirmed 61.5% self-serve drop at mandatory SAML gate. Using RICE (Now cap 2): prioritizing Defer SAML + Quickstart Templates."
            },
        ),
    )
    session_service.record_session_event(
        fake,
        user,
        session.id,
        RecordEventRequest(
            type="slack_message",
            payload={
                "text": "Enterprise security & Sales guardrail preserved: SAML SSO stays mandatory for Enterprise accounts and >=5 invited seats."
            },
        ),
    )

    session_service.submit_session(fake, user, session.id, SubmitSessionRequest(files=_valid_pm_files()))
    scorecard = await session_service.evaluate_session(fake, user, session.id)

    assert scorecard.overall_score == 100.0
    assert scorecard.verification["runner"] == "pm-deterministic"
    assert scorecard.verification["passed"] is True
    assert scorecard.verification["passed_count"] == 5
    assert set(scorecard.dimension_scores.keys()) == set(PM_SCENARIO["rubric_weights"].keys())

    hub = learning.get_learning_hub(fake, user, "pm")
    assert len(hub.resources) == 5
    assert hub.skill_scores["User Story Quality"] == 100.0

    updated_hub = learning.mark_resource_studied(fake, user, "pm", PM_RESOURCES[0]["id"], True)
    assert PM_RESOURCES[0]["id"] in updated_hub.studied_resource_ids


@pytest.mark.anyio
async def test_pm_partial_evidence_receives_partial_credit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "")
    fake = _make_pm_fake_client()
    user = AuthenticatedUser(id="pm-u-1", email="pm@worksim.test")

    session = session_service.create_or_resume_session(fake, user, PM_SCENARIO_ID)
    # Submit valid PRD + Kanban without DuckDB/Kanban inspection events or Slack messages
    session_service.submit_session(fake, user, session.id, SubmitSessionRequest(files=_valid_pm_files()))
    scorecard = await session_service.evaluate_session(fake, user, session.id)

    assert scorecard.verification["passed"] is True
    assert scorecard.overall_score < 100.0
    assert scorecard.dimension_scores["Problem Definition"] < 100.0
    assert scorecard.dimension_scores["Prioritization Framework"] < 100.0
    assert scorecard.dimension_scores["Stakeholder Alignment"] < 100.0
