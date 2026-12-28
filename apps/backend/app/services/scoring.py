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


def _score_channel_communication(
    messages: list[dict[str, Any]],
    comm_keywords: tuple[str, ...],
) -> float:
    candidate_msgs = [
        str(m.get("text", "")).strip()
        for m in messages
        if m.get("role") == "candidate" and str(m.get("text", "")).strip()
    ]
    score = 0.0
    if candidate_msgs:
        score += 40.0
        combined = " ".join(candidate_msgs).lower()
        if len(combined) >= 40:
            score += 25.0
        if any(kw in combined for kw in comm_keywords):
            score += 25.0
        if len(candidate_msgs) >= 2:
            score += 10.0
    return score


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
    stakeholder_comm = _score_channel_communication(messages, profile.comm_keywords)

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


def compute_ml_dimension_scores(
    scenario: ScenarioDetail,
    submitted_files: dict[str, str],
    verification: VerificationResult,
    events: list[dict[str, Any]],
    messages: list[dict[str, Any]],
    elapsed_seconds: int,
) -> dict[str, float]:
    check_map = {check.name: check.passed for check in verification.checks}
    event_types = {str(e.get("type", "")) for e in events}
    inspected_surfaces = {
        str((e.get("payload") or {}).get("surface", ""))
        for e in events
        if e.get("type") == "artifact_inspected"
    }

    # 1. Model Selection & Tuning (25%)
    model_selection = 0.0
    if check_map.get("check_valid_artifact_json"):
        model_selection += 20.0
    if check_map.get("check_model_selection_and_calibration"):
        model_selection += 60.0
    if "model_inspector" in inspected_surfaces or _has_code_change(submitted_files, scenario):
        model_selection += 20.0

    # 2. Data Analysis & Drift (20%)
    data_analysis = 0.0
    if "dataset_preview" in inspected_surfaces:
        data_analysis += 30.0
    if "drift_dashboard" in inspected_surfaces or "log_inspected" in event_types:
        data_analysis += 30.0
    if inspected_surfaces or "log_inspected" in event_types:
        data_analysis += 20.0
    exp_raw = str(submitted_files.get("experiment_plan.json") or "").lower()
    chat_raw = " ".join(str(m.get("text", "")).lower() for m in messages if m.get("role") == "candidate")
    if any(kw in (exp_raw + " " + chat_raw) for kw in ("psi", "drift", "shift", "device_age", "sentinel", "ece")):
        data_analysis += 20.0

    # 3. Experiment Design (20%)
    experiment_design = 0.0
    if check_map.get("check_experiment_split_and_metric"):
        experiment_design += 60.0
    if check_map.get("check_hypothesis_evidence"):
        experiment_design += 40.0

    # 4. Results Communication (20%)
    results_comm = _score_channel_communication(
        messages,
        ("drift", "psi", "calibrat", "pr-auc", "pr_auc", "canary", "xgb", "threshold", "root cause"),
    )

    # 5. Production Readiness (15%)
    prod_ready = 0.0
    if check_map.get("check_production_rollout_guardrails"):
        prod_ready += 70.0
    sla_seconds = max(1, int(scenario.sla_seconds))
    if verification.passed:
        prod_ready += 30.0 if elapsed_seconds <= sla_seconds else 15.0

    return {
        "Model Selection & Tuning": min(100.0, round(model_selection, 2)),
        "Data Analysis & Drift": min(100.0, round(data_analysis, 2)),
        "Experiment Design": min(100.0, round(experiment_design, 2)),
        "Results Communication": min(100.0, round(results_comm, 2)),
        "Production Readiness": min(100.0, round(prod_ready, 2)),
    }


def compute_pm_dimension_scores(
    scenario: ScenarioDetail,
    submitted_files: dict[str, str],
    verification: VerificationResult,
    events: list[dict[str, Any]],
    messages: list[dict[str, Any]],
    elapsed_seconds: int,
) -> dict[str, float]:
    check_map = {check.name: check.passed for check in verification.checks}
    event_types = {str(e.get("type", "")) for e in events}
    inspected_surfaces = {
        str((e.get("payload") or {}).get("surface", ""))
        for e in events
        if e.get("type") == "artifact_inspected"
    }

    # 1. User Story Quality (25%)
    story_quality = 0.0
    if check_map.get("check_valid_pm_artifact_json"):
        story_quality += 20.0
    if check_map.get("check_user_stories_and_acceptance_criteria"):
        story_quality += 60.0
    if "prd_editor" in inspected_surfaces or _has_code_change(submitted_files, scenario):
        story_quality += 20.0

    # 2. Problem Definition (20%)
    problem_def = 0.0
    if check_map.get("check_problem_definition_and_evidence"):
        problem_def += 50.0
    if "duckdb_studio" in inspected_surfaces:
        problem_def += 35.0
    if "log_inspected" in event_types or inspected_surfaces:
        problem_def += 15.0

    # 3. Prioritization Framework (20%)
    prioritization = 0.0
    if check_map.get("check_prioritization_framework_rice"):
        prioritization += 70.0
    if "feature_kanban" in inspected_surfaces:
        prioritization += 30.0

    # 4. Stakeholder Alignment (20%)
    comm_score = _score_channel_communication(
        messages,
        ("saml", "sso", "rice", "capacity", "sprint", "enterprise", "self-serve", "self_serve", "activation", "security"),
    )
    roadmap_raw = str(submitted_files.get("roadmap_plan.json") or "").lower()
    tradeoff_ok = len(roadmap_raw) > 20 and any(
        kw in roadmap_raw for kw in ("enterprise", "security", "sprint", "capacity", "saml", "sales")
    )
    stakeholder_alignment = comm_score * 0.8 + (20.0 if tradeoff_ok else 0.0)

    # 5. Metrics & Success Criteria (15%)
    metrics_score = 0.0
    if check_map.get("check_metrics_and_guardrails"):
        metrics_score += 70.0
    sla_seconds = max(1, int(scenario.sla_seconds))
    if verification.passed:
        metrics_score += 30.0 if elapsed_seconds <= sla_seconds else 15.0

    return {
        "User Story Quality": min(100.0, round(story_quality, 2)),
        "Problem Definition": min(100.0, round(problem_def, 2)),
        "Prioritization Framework": min(100.0, round(prioritization, 2)),
        "Stakeholder Alignment": min(100.0, round(stakeholder_alignment, 2)),
        "Metrics & Success Criteria": min(100.0, round(metrics_score, 2)),
    }


def compute_sales_dimension_scores(
    scenario: ScenarioDetail,
    submitted_files: dict[str, str],
    verification: VerificationResult,
    events: list[dict[str, Any]],
    messages: list[dict[str, Any]],
    elapsed_seconds: int,
) -> dict[str, float]:
    check_map = {check.name: check.passed for check in verification.checks}
    event_types = {str(e.get("type", "")) for e in events}
    inspected_surfaces = {
        str((e.get("payload") or {}).get("surface", ""))
        for e in events
        if e.get("type") == "artifact_inspected"
    }

    # 1. Objection Handling (25%)
    objection_score = 0.0
    if check_map.get("check_cpq_pricing_and_margin"):
        objection_score += 45.0
    if check_map.get("check_objection_and_value_email"):
        objection_score += 35.0
    if "cpq_calculator" in inspected_surfaces or _has_code_change(submitted_files, scenario):
        objection_score += 20.0

    # 2. Prospecting & Discovery (20%)
    discovery_score = 0.0
    if check_map.get("check_meddic_discovery_notes"):
        discovery_score += 65.0
    if "crm_pipeline" in inspected_surfaces or "log_inspected" in event_types:
        discovery_score += 35.0

    # 3. Solution Presentation (20%)
    presentation_score = 0.0
    if check_map.get("check_valid_sales_artifacts"):
        presentation_score += 30.0
    if check_map.get("check_objection_and_value_email"):
        presentation_score += 45.0
    if "email_composer" in inspected_surfaces:
        presentation_score += 25.0

    # 4. Relationship Building (20%)
    relationship_score = _score_channel_communication(
        messages,
        ("soc2", "saml", "ciso", "cfo", "champion", "maya", "david", "margin", "discount", "payback"),
    )

    # 5. Closing Technique (15%)
    closing_score = 0.0
    if check_map.get("check_closing_and_payment_terms"):
        closing_score += 70.0
    sla_seconds = max(1, int(scenario.sla_seconds))
    if verification.passed:
        closing_score += 30.0 if elapsed_seconds <= sla_seconds else 15.0

    return {
        "Objection Handling": min(100.0, round(objection_score, 2)),
        "Prospecting & Discovery": min(100.0, round(discovery_score, 2)),
        "Solution Presentation": min(100.0, round(presentation_score, 2)),
        "Relationship Building": min(100.0, round(relationship_score, 2)),
        "Closing Technique": min(100.0, round(closing_score, 2)),
    }


def compute_devops_dimension_scores(
    scenario: ScenarioDetail,
    submitted_files: dict[str, str],
    verification: VerificationResult,
    events: list[dict[str, Any]],
    messages: list[dict[str, Any]],
    elapsed_seconds: int,
) -> dict[str, float]:
    check_map = {check.name: check.passed for check in verification.checks}
    event_types = {str(e.get("type", "")) for e in events}
    inspected_surfaces = {
        str((e.get("payload") or {}).get("surface", ""))
        for e in events
        if e.get("type") == "artifact_inspected"
    }

    # 1. Infrastructure Diagnosis (25%)
    diag_score = 0.0
    if check_map.get("check_infra_oom_and_replica_sizing"):
        diag_score += 55.0
    if "terminal_command_run" in event_types:
        diag_score += 25.0
    if "topology_telemetry" in inspected_surfaces or "log_inspected" in event_types:
        diag_score += 20.0

    # 2. Incident Response (25%)
    comm_score = _score_channel_communication(
        messages,
        ("oom", "137", "512mi", "1024mi", "terraform", "tf-lock", "runbook", "mitigat", "rollback"),
    )
    sla_seconds = max(1, int(scenario.sla_seconds))
    runbook_bonus = 20.0 if "runbooks" in inspected_surfaces else 0.0
    sla_bonus = (20.0 if elapsed_seconds <= sla_seconds else 10.0) if verification.passed else 0.0
    incident_response = comm_score * 0.6 + runbook_bonus + sla_bonus

    # 3. Automation & Tooling (20%)
    automation_score = 0.0
    if check_map.get("check_terraform_lock_and_automation"):
        automation_score += 75.0
    if "terminal_command_run" in event_types or _has_code_change(submitted_files, scenario):
        automation_score += 25.0

    # 4. Monitoring & Alerting (15%)
    monitoring_score = 0.0
    if check_map.get("check_promql_monitoring_alert"):
        monitoring_score += 65.0
    if "grafana_dashboard" in inspected_surfaces:
        monitoring_score += 35.0

    # 5. Post-Mortem Documentation (15%)
    postmortem_score = 0.0
    if check_map.get("check_valid_devops_artifacts"):
        postmortem_score += 25.0
    if check_map.get("check_blameless_postmortem"):
        postmortem_score += 75.0

    return {
        "Infrastructure Diagnosis": min(100.0, round(diag_score, 2)),
        "Incident Response": min(100.0, round(incident_response, 2)),
        "Automation & Tooling": min(100.0, round(automation_score, 2)),
        "Monitoring & Alerting": min(100.0, round(monitoring_score, 2)),
        "Post-Mortem Documentation": min(100.0, round(postmortem_score, 2)),
    }


def compute_fde_dimension_scores(
    scenario: ScenarioDetail,
    submitted_files: dict[str, str],
    verification: VerificationResult,
    events: list[dict[str, Any]],
    messages: list[dict[str, Any]],
    elapsed_seconds: int,
) -> dict[str, float]:
    check_map = {check.name: check.passed for check in verification.checks}
    event_types = {str(e.get("type", "")) for e in events}
    inspected_surfaces = {
        str((e.get("payload") or {}).get("surface", ""))
        for e in events
        if e.get("type") == "artifact_inspected"
    }

    # 1. Client Engineering (25%)
    client_eng = 0.0
    for check_name, pts in (
        ("test_verifies_valid_sha256_hmac_signature", 30.0),
        ("test_supports_dual_secret_rotation", 30.0),
        ("test_rejects_tampered_or_missing_signature", 25.0),
    ):
        if check_map.get(check_name):
            client_eng += pts
    if _has_code_change(submitted_files, scenario):
        client_eng += 15.0

    # 2. Rapid Prototyping (20%)
    rapid_proto = 0.0
    if check_map.get("test_normalizes_legacy_and_v2_payloads"):
        rapid_proto += 70.0
    if "terminal_command_run" in event_types or "log_inspected" in event_types:
        rapid_proto += 30.0

    # 3. Technical Communication (20%)
    tech_comm = _score_channel_communication(
        messages,
        ("hmac", "sha256", "rotation", "secondary", "meridian", "legacy", "zero-downtime", "webhook", "cutover"),
    )

    # 4. Solution Architecture (20%)
    sol_arch = 0.0
    if check_map.get("test_client_proposal_architecture_plan"):
        sol_arch += 75.0
    if "client_brief" in inspected_surfaces:
        sol_arch += 25.0

    # 5. Stakeholder Management (15%)
    stakeholder_mgmt = 0.0
    proposal_raw = str(submitted_files.get("client_proposal.json") or "").lower()
    if any(kw in proposal_raw for kw in ("claire", "arjun", "infosec", "friday", "cutover", "window", "sign")):
        stakeholder_mgmt += 60.0
    sla_seconds = max(1, int(scenario.sla_seconds))
    if verification.passed:
        stakeholder_mgmt += 40.0 if elapsed_seconds <= sla_seconds else 20.0

    return {
        "Client Engineering": min(100.0, round(client_eng, 2)),
        "Rapid Prototyping": min(100.0, round(rapid_proto, 2)),
        "Technical Communication": min(100.0, round(tech_comm, 2)),
        "Solution Architecture": min(100.0, round(sol_arch, 2)),
        "Stakeholder Management": min(100.0, round(stakeholder_mgmt, 2)),
    }


def compute_dynamic_dimension_scores(
    scenario: ScenarioDetail,
    submitted_files: dict[str, str],
    verification: VerificationResult,
    events: list[dict[str, Any]],
    messages: list[dict[str, Any]],
    elapsed_seconds: int,
) -> dict[str, float]:
    """Deterministically score dynamically audited Scenario Studio simulations across any track."""
    vcfg = getattr(scenario, "verification_config", None) or {}
    dims = list((scenario.rubric_weights or {}).keys())
    event_types = {str(e.get("type", "")) for e in events}
    total_checks = max(1, int(verification.total_count or len(verification.checks) or 1))
    pass_ratio = float(verification.passed_count) / float(total_checks)
    code_changed = _has_code_change(submitted_files, scenario)

    comm_keywords = tuple(str(k) for k in (vcfg.get("comm_keywords") or ())) or DEFAULT_SWE_SCORING_PROFILE.comm_keywords
    design_keywords = tuple(str(k) for k in (vcfg.get("design_keywords") or ())) or DEFAULT_SWE_SCORING_PROFILE.design_keywords
    comm_score = _score_channel_communication(messages, comm_keywords)

    candidate_text = " ".join(
        str(m.get("text", "")).lower() for m in messages if m.get("role") == "candidate"
    ) + " " + " ".join(str(v).lower() for v in submitted_files.values())
    kw_hits = sum(1 for kw in design_keywords if kw in candidate_text)

    sla_seconds = max(1, int(scenario.sla_seconds))
    if verification.passed:
        pacing_score = 100.0 if elapsed_seconds <= sla_seconds else 65.0
    elif pass_ratio > 0:
        pacing_score = round(45.0 * pass_ratio, 2)
    else:
        pacing_score = 0.0

    activity_bonus = 20.0 if ("log_inspected" in event_types or "artifact_inspected" in event_types or "terminal_command_run" in event_types) else 0.0

    scores: dict[str, float] = {}
    for idx, dim in enumerate(dims):
        lower_dim = dim.lower()
        if any(k in lower_dim for k in ("communication", "alignment", "relationship")):
            scores[dim] = min(100.0, round(comm_score, 2))
        elif any(k in lower_dim for k in ("priorit", "post-mortem", "closing", "readiness", "management")):
            val = pacing_score * 0.6 + pass_ratio * 25.0 + activity_bonus
            scores[dim] = min(100.0, round(val, 2))
        elif idx == 0:
            val = pass_ratio * 85.0 + (15.0 if code_changed else 0.0)
            scores[dim] = min(100.0, round(val, 2))
        elif idx == 1:
            val = pass_ratio * 75.0 + (15.0 if code_changed else 0.0) + (10.0 if "terminal_command_run" in event_types or "artifact_inspected" in event_types else 0.0)
            scores[dim] = min(100.0, round(val, 2))
        else:
            val = pass_ratio * 60.0 + min(25.0, kw_hits * 8.0) + activity_bonus
            scores[dim] = min(100.0, round(val, 2))
    return scores


def compute_track_dimension_scores(
    scenario: ScenarioDetail,
    submitted_files: dict[str, str],
    verification: VerificationResult,
    events: list[dict[str, Any]],
    messages: list[dict[str, Any]],
    elapsed_seconds: int,
) -> dict[str, float]:
    vcfg = getattr(scenario, "verification_config", None) or {}
    if isinstance(vcfg, dict) and vcfg.get("kind"):
        return compute_dynamic_dimension_scores(
            scenario=scenario,
            submitted_files=submitted_files,
            verification=verification,
            events=events,
            messages=messages,
            elapsed_seconds=elapsed_seconds,
        )
    if scenario.track == "ml":
        return compute_ml_dimension_scores(
            scenario=scenario,
            submitted_files=submitted_files,
            verification=verification,
            events=events,
            messages=messages,
            elapsed_seconds=elapsed_seconds,
        )
    if scenario.track == "pm":
        return compute_pm_dimension_scores(
            scenario=scenario,
            submitted_files=submitted_files,
            verification=verification,
            events=events,
            messages=messages,
            elapsed_seconds=elapsed_seconds,
        )
    if scenario.track == "sales":
        return compute_sales_dimension_scores(
            scenario=scenario,
            submitted_files=submitted_files,
            verification=verification,
            events=events,
            messages=messages,
            elapsed_seconds=elapsed_seconds,
        )
    if scenario.track == "devops":
        return compute_devops_dimension_scores(
            scenario=scenario,
            submitted_files=submitted_files,
            verification=verification,
            events=events,
            messages=messages,
            elapsed_seconds=elapsed_seconds,
        )
    if scenario.track == "fde":
        return compute_fde_dimension_scores(
            scenario=scenario,
            submitted_files=submitted_files,
            verification=verification,
            events=events,
            messages=messages,
            elapsed_seconds=elapsed_seconds,
        )
    return compute_swe_dimension_scores(
        scenario=scenario,
        submitted_files=submitted_files,
        verification=verification,
        events=events,
        messages=messages,
        elapsed_seconds=elapsed_seconds,
    )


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
