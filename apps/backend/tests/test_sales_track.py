import json
from copy import deepcopy

import pytest

from app.schemas.scenario import ScenarioDetail
from app.schemas.session import RecordEventRequest, SubmitSessionRequest
from app.services import ai_assistant, learning, sandbox_runner, sessions as session_service
from app.services.auth import AuthenticatedUser
from tests.test_ml_track import FakeSupabaseClient

SALES_SCENARIO_ID = "11111111-1111-4111-8111-111111111401"

SALES_SCENARIO = {
    "id": SALES_SCENARIO_ID,
    "track": "sales",
    "title": "Apex FinTech Renewal & SOC2 Security Objection",
    "difficulty": "intermediate",
    "summary": "Protect margin in CPQ, address SOC2/SSO objections, document MEDDIC, and close expansion.",
    "initial_codebase": {
        "task": {
            "channel": "#deal-apex-enterprise",
            "objective": "Close 120-seat expansion with >=72% margin and SOC2 compliance.",
            "acceptance_criteria": ["Complete MEDDIC", "Configure CPQ", "Send proposal email"],
        },
        "cpq_catalog": {
            "list_seat_annual_usd": 1020,
            "cost_per_seat_annual_usd": 190,
            "min_seats": 120,
            "max_discount_pct": 15,
            "min_gross_margin_pct": 72,
            "soc2_package_annual_usd": 6000,
            "soc2_package_cost_usd": 1200,
            "implementation_fee_usd": 8000,
            "implementation_cost_usd": 3500,
        },
        "crm_pipeline": [
            {"id": "opp-apex-120", "account": "Apex FinTech", "stage": "Negotiation", "arr_potential_usd": 128400, "target_seats": 120}
        ],
        "files": {
            "cpq_quote.json": {
                "language": "json",
                "content": json.dumps(
                    {
                        "account": "Apex FinTech",
                        "seats": 60,
                        "term_months": 12,
                        "discount_pct": 30,
                        "include_soc2_package": False,
                        "include_implementation": False,
                        "payment_terms": "Net 90",
                        "close_plan_next_step": "",
                    }
                ),
            },
            "deal_strategy.json": {
                "language": "json",
                "content": json.dumps(
                    {
                        "stage": "Negotiation & Security Review",
                        "meddic_metrics": "",
                        "economic_buyer": "",
                        "decision_criteria": "",
                        "champion": "",
                        "identified_pain": "",
                        "discovery_notes": "",
                    }
                ),
            },
            "customer_email.txt": {
                "language": "markdown",
                "content": "Subject: Follow up\n\n[Draft email here]",
            },
        },
        "timeline_events": [],
    },
    "initial_logs": [
        {"id": "s-1", "timestamp": "2026-12-06T10:00:00Z", "level": "WARN", "service": "crm", "message": "30% discount asked"}
    ],
    "sla_seconds": 1800,
    "burn_rate_per_min": 150.0,
    "rubric_weights": {
        "Objection Handling": 25,
        "Prospecting & Discovery": 20,
        "Solution Presentation": 20,
        "Relationship Building": 20,
        "Closing Technique": 15,
    },
}

SALES_RESOURCES = [
    {
        "id": f"22222222-2222-4222-8222-22222222250{i}",
        "track": "sales",
        "dimension": dim,
        "topic": "Enterprise Sales",
        "title": f"{dim} Guide",
        "source_url": "https://www.gong.io/blog/objection-handling/",
        "difficulty": "intermediate",
        "estimated_reading_minutes": 10,
        "summary": "Summary",
        "snippet": "Snippet",
        "takeaways": ["Point 1"],
        "is_canonical": True,
    }
    for i, dim in enumerate(
        [
            "Objection Handling",
            "Prospecting & Discovery",
            "Solution Presentation",
            "Relationship Building",
            "Closing Technique",
        ],
        start=1,
    )
]


def _make_sales_fake_client() -> FakeSupabaseClient:
    client = FakeSupabaseClient()
    client.db["profiles"] = [
        {"id": "sales-u-1", "email": "ae@worksim.test", "full_name": "Enterprise AE", "selected_track": "sales"}
    ]
    client.db["scenarios"] = [deepcopy(SALES_SCENARIO)]
    client.db["learning_resources"] = deepcopy(SALES_RESOURCES)
    return client


def _valid_sales_files() -> dict[str, str]:
    return {
        "cpq_quote.json": json.dumps(
            {
                "account": "Apex FinTech",
                "seats": 120,
                "term_months": 24,
                "discount_pct": 15,
                "include_soc2_package": True,
                "include_implementation": True,
                "payment_terms": "Net 30",
                "close_plan_next_step": "Security CISO review Dec 10 and CFO signature Dec 15.",
            }
        ),
        "deal_strategy.json": json.dumps(
            {
                "stage": "Negotiation & Security Review",
                "meddic_metrics": "$240k/yr manual compliance savings (~4.2 month ROI payback).",
                "economic_buyer": "David Vance (CFO)",
                "decision_criteria": "SOC2 Type II + SAML SSO compliance and <6 month ROI payback.",
                "champion": "Maya Lin (VP Engineering)",
                "identified_pain": "Manual audit evidence slows releases and risks compliance findings.",
                "discovery_notes": "Multi-threaded CFO on Net 30 payback and CISO on SOC2 + SAML trust pack.",
            }
        ),
        "customer_email.txt": (
            "Subject: Apex FinTech 120-Seat Expansion — Commercial & SOC2 Proposal\n\n"
            "Hi Maya and David,\n\n"
            "Based on Maya's audit metrics ($240k annual savings, ~4.2 month payback), we structured a 120-seat 24-month expansion "
            "at 15% volume discount ($118,040 ACV with SOC2 Type II + SAML SSO Compliance and Implementation included) on Net 30 terms.\n"
            "Let's confirm your CISO security sign-off on Dec 10 and target signature on Dec 15."
        ),
    }


def test_sales_assistant_context_includes_cpq_and_pipeline() -> None:
    scenario = ScenarioDetail.model_validate(SALES_SCENARIO)
    msgs = ai_assistant.build_bounded_context(
        scenario,
        {"files": {"cpq_quote.json": "{}"}},
        "Should we accept 30% discount?",
    )
    assert "VP of Enterprise Sales" in msgs[0]["content"]
    assert "max_discount=15%" in msgs[1]["content"]
    assert "Apex FinTech" in msgs[1]["content"]


@pytest.mark.anyio
async def test_sales_verification_rejects_excessive_discount_and_margin_breach() -> None:
    scenario = ScenarioDetail.model_validate(SALES_SCENARIO)
    bad_files = _valid_sales_files()
    bad_quote = json.loads(bad_files["cpq_quote.json"])
    bad_quote["discount_pct"] = 30
    bad_files["cpq_quote.json"] = json.dumps(bad_quote)

    res = await sandbox_runner.verify_submission(scenario, bad_files)
    assert res.passed is False
    assert res.runner == "sales-deterministic"
    check_map = {c.name: c.passed for c in res.checks}
    assert check_map["check_cpq_pricing_and_margin"] is False


@pytest.mark.anyio
async def test_sales_full_evaluation_scorecard_and_learning_hub(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "")
    fake = _make_sales_fake_client()
    user = AuthenticatedUser(id="sales-u-1", email="ae@worksim.test")

    session = session_service.create_or_resume_session(fake, user, SALES_SCENARIO_ID)
    for surface, detail in (
        ("cpq_calculator", "120_seats_15pct"),
        ("crm_pipeline", "opp-apex-120"),
        ("email_composer", "customer_email.txt"),
    ):
        session_service.record_session_event(
            fake, user, session.id, RecordEventRequest(type="artifact_inspected", payload={"surface": surface, "detail": detail})
        )
    session_service.record_session_event(
        fake,
        user,
        session.id,
        RecordEventRequest(type="slack_message", payload={"text": "CISO Maya and CFO David aligned on 15% discount cap (>=78% margin) with SOC2 + SAML package."}),
    )
    session_service.record_session_event(
        fake,
        user,
        session.id,
        RecordEventRequest(type="slack_message", payload={"text": "Net 30 close plan set with CISO security sign-off Dec 10 and payback summary."}),
    )

    session_service.submit_session(fake, user, session.id, SubmitSessionRequest(files=_valid_sales_files()))
    scorecard = await session_service.evaluate_session(fake, user, session.id)

    assert scorecard.overall_score == 100.0
    assert scorecard.verification["runner"] == "sales-deterministic"
    assert scorecard.verification["passed_count"] == 5
    assert set(scorecard.dimension_scores.keys()) == set(SALES_SCENARIO["rubric_weights"].keys())

    hub = learning.get_learning_hub(fake, user, "sales")
    assert len(hub.resources) == 5
    assert hub.skill_scores["Objection Handling"] == 100.0
