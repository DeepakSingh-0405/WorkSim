from dataclasses import dataclass
from typing import Any

from app.config import get_settings
from app.schemas.scenario import ScenarioDetail
from app.schemas.session import VerificationResult


@dataclass(frozen=True)
class SweScoringProfile:
    test_file_path: str
    design_check_weights: tuple[tuple[str, float], ...]
    design_keywords: tuple[str, ...]
    comm_keywords: tuple[str, ...]


DEFAULT_SWE_SCORING_PROFILE = SweScoringProfile(
    test_file_path="",
    design_check_weights=(),
    design_keywords=("root cause", "design", "edge case", "fix"),
    comm_keywords=("root cause", "fix", "mitigat", "impact"),
)

SWE_SCORING_PROFILES: dict[str, SweScoringProfile] = {
    "11111111-1111-4111-8111-111111111101": SweScoringProfile(
        test_file_path="tests/test_payment_worker.py",
        design_check_weights=(
            ("test_retry_same_idempotency_key_charges_once", 35.0),
            ("test_returns_original_result_on_duplicate", 35.0),
            ("test_different_idempotency_keys_charge_separately", 20.0),
        ),
        design_keywords=("idempoten", "retry", "cache", "duplicate"),
        comm_keywords=("root cause", "idempoten", "duplicate", "charge", "fix", "mitigat"),
    ),
    "11111111-1111-4111-8111-111111111102": SweScoringProfile(
        test_file_path="tests/test_rate_limiter.py",
        design_check_weights=(
            ("test_blocks_request_over_limit", 30.0),
            ("test_evicts_expired_timestamps_at_window_boundary", 35.0),
            ("test_isolates_limits_per_client_key", 25.0),
        ),
        design_keywords=("sliding", "window", "evict", "expire", "boundary", "limit", "quota"),
        comm_keywords=("root cause", "rate limit", "window", "boundary", "evict", "fix", "mitigat"),
    ),
    "11111111-1111-4111-8111-111111111103": SweScoringProfile(
        test_file_path="tests/test_inventory_service.py",
        design_check_weights=(
            ("test_concurrent_reservations_never_oversell", 45.0),
            ("test_rejects_reservation_when_insufficient_stock", 25.0),
            ("test_release_restores_stock_safely", 20.0),
        ),
        design_keywords=("lock", "atomic", "race", "concurren", "thread", "mutex", "oversell"),
        comm_keywords=("root cause", "race", "lock", "concurren", "oversell", "stock", "fix", "mitigat"),
    ),
}


def _has_code_change(submitted_files: dict[str, str], scenario: ScenarioDetail) -> bool:
    raw_initial = scenario.initial_codebase.get("files", {})
    for path, content in submitted_files.items():
        initial_meta = raw_initial.get(path) if isinstance(raw_initial, dict) else None
        initial_content = initial_meta.get("content", "") if isinstance(initial_meta, dict) else ""
        if content != initial_content:
            return True
    return False


def _deterministic_feedback(
    dimension_scores: dict[str, float],
    verification: VerificationResult,
    messages: list[dict[str, Any]],
    events: list[dict[str, Any]],
    elapsed_seconds: int,
    sla_seconds: int,
) -> str:
    candidate_msgs = [m for m in messages if m.get("role") == "candidate"]
    lowest_dim = min(dimension_scores, key=lambda k: dimension_scores[k])
    lines = [
        f"Verification status: {verification.status} ({verification.passed_count}/{verification.total_count} deterministic checks passed).",
        f"Observed session activity: {len(events)} recorded events, {len(candidate_msgs)} channel update(s), {elapsed_seconds}s / {sla_seconds}s SLA.",
        f"Strongest focus area vs. growth area: lowest score was {lowest_dim} ({dimension_scores[lowest_dim]}/100).",
    ]
    return " ".join(lines)


def compute_swe_dimension_scores(
    scenario: ScenarioDetail,
    submitted_files: dict[str, str],
    verification: VerificationResult,
    events: list[dict[str, Any]],
    messages: list[dict[str, Any]],
    elapsed_seconds: int,
) -> dict[str, float]:
    profile = SWE_SCORING_PROFILES.get(scenario.id, DEFAULT_SWE_SCORING_PROFILE)
    check_map = {check.name: check.passed for check in verification.checks}
    pass_rate = (
        verification.passed_count / verification.total_count
        if verification.total_count > 0
        else 0.0
    )
    code_changed = _has_code_change(submitted_files, scenario)
    event_types = {str(e.get("type", "")) for e in events}
    investigated_logs_or_cli = bool(
        {"log_inspected", "terminal_command_run"} & event_types
    )

    # 1. Root Cause Debugging (25%)
    root_cause = 0.0
    if verification.passed:
        root_cause += 60.0
    elif verification.passed_count > 0:
        root_cause += round(40.0 * pass_rate, 2)
    if code_changed:
        root_cause += 20.0
    if investigated_logs_or_cli:
        root_cause += 20.0

    # 2. Code Quality & Testing (25%)
    code_quality = round(70.0 * pass_rate, 2)
    has_test_file = bool(
        (profile.test_file_path and str(submitted_files.get(profile.test_file_path, "")).strip())
        or any(path.startswith("tests/") and str(content).strip() for path, content in submitted_files.items())
    )
    if has_test_file:
        code_quality += 15.0
    if verification.status != "INFRA_ERROR" and "SyntaxError" not in verification.stderr:
        code_quality += 15.0 if verification.passed else 0.0

    # 3. System Design Thinking (20%)
    if profile.design_check_weights:
        system_design = sum(
            weight
            for check_name, weight in profile.design_check_weights
            if check_map.get(check_name)
        )
    else:
        system_design = round(90.0 * pass_rate, 2)
    candidate_text = " ".join(
        str(m.get("text", "")).lower() for m in messages if m.get("role") == "candidate"
    )
    if any(kw in candidate_text for kw in profile.design_keywords):
        system_design += 10.0

    # 4. Stakeholder Communication (20%)
    candidate_msgs = [
        str(m.get("text", "")).strip()
        for m in messages
        if m.get("role") == "candidate" and str(m.get("text", "")).strip()
    ]
    stakeholder_comm = 0.0
    if candidate_msgs:
        stakeholder_comm += 40.0
        combined = " ".join(candidate_msgs).lower()
        if len(combined) >= 40:
            stakeholder_comm += 25.0
        if any(kw in combined for kw in profile.comm_keywords):
            stakeholder_comm += 25.0
        if len(candidate_msgs) >= 2:
            stakeholder_comm += 10.0

    # 5. Incident Prioritization (10%)
    sla_seconds = max(1, int(scenario.sla_seconds))
    if not verification.passed:
        prioritization = 25.0 if investigated_logs_or_cli else 0.0
    elif elapsed_seconds <= sla_seconds * 0.5:
        prioritization = 100.0
    elif elapsed_seconds <= sla_seconds:
        prioritization = 85.0
    else:
        prioritization = 50.0

    return {
        "Root Cause Debugging": min(100.0, round(root_cause, 2)),
        "Code Quality & Testing": min(100.0, round(code_quality, 2)),
        "System Design Thinking": min(100.0, round(system_design, 2)),
        "Stakeholder Communication": min(100.0, round(stakeholder_comm, 2)),
        "Incident Prioritization": min(100.0, round(prioritization, 2)),
    }


def compute_weighted_overall_score(
    dimension_scores: dict[str, float],
    rubric_weights: dict[str, int | float],
) -> float:
    total = 0.0
    for dim, weight in rubric_weights.items():
        score = float(dimension_scores.get(dim, 0.0))
        total += score * (float(weight) / 100.0)
    return round(total, 2)


async def generate_evidence_feedback(
    scenario: ScenarioDetail,
    dimension_scores: dict[str, float],
    overall_score: float,
    verification: VerificationResult,
    events: list[dict[str, Any]],
    messages: list[dict[str, Any]],
    elapsed_seconds: int,
) -> str:
    fallback = _deterministic_feedback(
        dimension_scores,
        verification,
        messages,
        events,
        elapsed_seconds,
        scenario.sla_seconds,
    )
    settings = get_settings()
    if not settings.ai_configured:
        return fallback

    candidate_msgs = [
        str(m.get("text", ""))[:200]
        for m in messages
        if m.get("role") == "candidate"
    ][-5:]
    checks_summary = [
        f"{c.name}: {'PASS' if c.passed else 'FAIL'}" for c in verification.checks
    ]
    prompt = (
        f"Scenario: {scenario.title}\n"
        f"Overall score: {overall_score}/100\n"
        f"Dimension scores: {dimension_scores}\n"
        f"Authoritative checks: {checks_summary}\n"
        f"Elapsed SLA: {elapsed_seconds}s / {scenario.sla_seconds}s\n"
        f"Recorded event count: {len(events)}\n"
        f"Candidate channel messages: {candidate_msgs or ['(none)']}\n\n"
        "Write 3 concise, factual sentences explaining the scorecard strictly citing ONLY the observed evidence above. "
        "Do not invent scores, conversations, or test results."
    )

    try:
        from app.services.ai_assistant import complete_with_fallback

        content, _ = await complete_with_fallback(
            [
                {
                    "role": "system",
                    "content": "You summarize WorkSim evaluation evidence accurately and concisely without inventing facts.",
                },
                {"role": "user", "content": prompt},
            ],
            max_tokens=260,
            temperature=0.2,
        )
        return content or fallback
    except Exception:
        return fallback
