from dataclasses import dataclass
from typing import Any

import litellm

from app.config import get_settings
from app.schemas.scenario import ScenarioDetail

MAX_RECENT_MESSAGES = 8
MAX_LOG_LINES = 6
MAX_FILE_EXCERPT_CHARS = 3000
FALLBACK_GEMINI_MODELS = (
    "gemini/gemini-3.5-flash-lite",
    "gemini/gemini-3.1-flash-lite",
)


@dataclass
class AssistantReply:
    text: str
    model: str
    degraded: bool = False


async def complete_with_fallback(
    messages: list[dict[str, str]],
    *,
    max_tokens: int,
    temperature: float,
) -> tuple[str, str]:
    """Call LiteLLM primary Gemini model and fall back cleanly on transient demand errors."""
    settings = get_settings()
    candidates = [settings.litellm_gemini_model] + [
        m for m in FALLBACK_GEMINI_MODELS if m != settings.litellm_gemini_model
    ]
    last_error: Exception | None = None

    for model_id in candidates:
        try:
            response = await litellm.acompletion(
                model=model_id,
                messages=messages,
                api_key=settings.gemini_api_key.strip(),
                timeout=settings.ai_timeout_seconds,
                max_tokens=max_tokens,
                temperature=temperature,
            )
            choices = getattr(response, "choices", None) or []
            content = ""
            if choices:
                message_obj = getattr(choices[0], "message", None)
                content = str(getattr(message_obj, "content", "") or "").strip()
            if content:
                return content, model_id
        except Exception as exc:
            last_error = exc
            continue

    if last_error is not None:
        raise last_error
    return "", settings.litellm_gemini_model


def build_bounded_context(
    scenario: ScenarioDetail,
    current_state: dict[str, Any],
    question: str,
) -> list[dict[str, str]]:
    task = scenario.initial_codebase.get("task", {})
    objective = str(task.get("objective") or scenario.summary)
    criteria = task.get("acceptance_criteria") or []
    criteria_text = "\n".join(f"- {item}" for item in criteria[:5])

    recent_logs = scenario.initial_logs[:MAX_LOG_LINES]
    logs_text = "\n".join(
        f"[{log.get('level', 'INFO')}] {log.get('service', 'svc')}: {log.get('message', '')}"
        for log in recent_logs
    )

    files = current_state.get("files") if isinstance(current_state.get("files"), dict) else {}
    active_file = current_state.get("active_file")
    if not active_file or active_file not in files:
        active_file = next(iter(files.keys()), None)
    file_excerpt = ""
    if active_file and isinstance(files.get(active_file), str):
        file_excerpt = files[active_file][:MAX_FILE_EXCERPT_CHARS]

    messages = current_state.get("messages") if isinstance(current_state.get("messages"), list) else []
    recent_chat = "\n".join(
        f"{m.get('sender', 'User')}: {str(m.get('text', ''))[:300]}"
        for m in messages[-MAX_RECENT_MESSAGES:]
    )

    if scenario.track == "ml":
        system_prompt = (
            "You are a helpful Staff ML Engineer colleague in the WorkSim incident channel. "
            "Help the candidate reason through covariate shift, PSI/KS drift, calibration, validation splits, "
            "and canary guardrails concisely. You are strictly advisory: NEVER claim checks have passed, "
            "NEVER invent metric results, and NEVER claim authority over final scorecard grading."
        )
        drift = scenario.initial_codebase.get("drift_metrics") or {}
        candidates = scenario.initial_codebase.get("candidate_models") or []
        drift_summary = ", ".join(
            f"{f.get('feature')}: PSI={f.get('psi')} ({f.get('status')})"
            for f in (drift.get("features") or [])[:6]
        )
        models_summary = "\n".join(
            f"- {m.get('id')}: PR-AUC={m.get('pr_auc')}, Brier={m.get('brier_score')}, p99={m.get('p99_latency_ms')}ms"
            for m in candidates[:5]
        )
        extra_context = (
            f"\nDrift summary: {drift_summary or '(none)'}\n"
            f"Candidate models:\n{models_summary or '(none)'}\n"
        )
    elif scenario.track == "pm":
        system_prompt = (
            "You are a helpful Principal Product Manager colleague in the WorkSim warroom channel. "
            "Help the candidate reason through cohort/funnel SQL findings, RICE prioritization tradeoffs, "
            "sprint capacity limits, testable user stories, and North Star vs guardrail metrics concisely. "
            "You are strictly advisory: NEVER claim checks have passed, NEVER invent cohort numbers, "
            "and NEVER claim authority over final scorecard grading."
        )
        tables = scenario.initial_codebase.get("analytics_tables") or {}
        backlog = scenario.initial_codebase.get("roadmap_backlog") or []
        tables_summary = ", ".join(
            f"{name} ({len(rows)} rows)" for name, rows in tables.items() if isinstance(rows, list)
        )
        backlog_summary = "\n".join(
            f"- {item.get('id')}: {item.get('title')} (R={item.get('reach')}, I={item.get('impact')}, C={item.get('confidence')}, E={item.get('effort')})"
            for item in backlog[:6]
            if isinstance(item, dict)
        )
        extra_context = (
            f"\nAnalytics tables: {tables_summary or '(none)'}\n"
            f"Roadmap backlog:\n{backlog_summary or '(none)'}\n"
        )
    elif scenario.track == "sales":
        system_prompt = (
            "You are a helpful VP of Enterprise Sales / Deal Desk colleague in the WorkSim deal room. "
            "Help the candidate navigate procurement discount pushback, CISO SOC2/SSO objections, "
            "CPQ margin floors, MEDDIC qualification, and closing plans concisely. "
            "You are strictly advisory: NEVER claim deal checks passed or alter commercial policy authority."
        )
        cpq = scenario.initial_codebase.get("cpq_catalog") or {}
        crm = scenario.initial_codebase.get("crm_pipeline") or []
        crm_summary = "\n".join(
            f"- {opp.get('account')} ({opp.get('stage')}): ARR=${opp.get('arr_potential_usd')}, seats={opp.get('target_seats')}"
            for opp in crm[:5]
            if isinstance(opp, dict)
        )
        extra_context = (
            f"\nCPQ policy: max_discount={cpq.get('max_discount_pct')}%, min_margin={cpq.get('min_gross_margin_pct')}%\n"
            f"CRM pipeline:\n{crm_summary or '(none)'}\n"
        )
    elif scenario.track == "devops":
        system_prompt = (
            "You are a helpful Principal Site Reliability Engineer colleague in the WorkSim SEV-1 channel. "
            "Help the candidate triage simulated OOMKills (exit 137), stale Terraform locks, PromQL saturation alerts, "
            "and blameless post-mortems concisely. You are strictly advisory and operating ONLY on a simulated cluster."
        )
        topology = scenario.initial_codebase.get("topology") or []
        grafana = scenario.initial_codebase.get("grafana_metrics") or []
        topo_summary = ", ".join(
            f"{n.get('name')}={n.get('status')}" for n in topology[:5] if isinstance(n, dict)
        )
        metrics_summary = ", ".join(
            f"{m.get('panel')}: {m.get('current')}" for m in grafana[:4] if isinstance(m, dict)
        )
        extra_context = (
            f"\nSimulated topology: {topo_summary or '(none)'}\n"
            f"Grafana metrics: {metrics_summary or '(none)'}\n"
        )
    elif scenario.track == "fde":
        system_prompt = (
            "You are a helpful Staff Forward Deployed Engineer colleague helping integrate Meridian Bank. "
            "Assist concisely with constant-time HMAC-SHA256 verification, dual-secret key rotation, "
            "legacy payload normalization, and executive cutover communication. "
            "You are strictly advisory: NEVER claim sandbox tests passed or alter verification outcomes."
        )
        brief = scenario.initial_codebase.get("client_brief") or {}
        reqs = "; ".join(brief.get("requirements") or [])
        extra_context = (
            f"\nClient: {brief.get('client_name', 'Enterprise Client')} · Window: {brief.get('go_live_window', '')}\n"
            f"Requirements: {reqs or '(none)'}\n"
        )
    else:
        system_prompt = (
            "You are a helpful Senior Software Engineer colleague in the WorkSim incident channel. "
            "Help the candidate reason through debugging, architecture, and incident communication concisely. "
            "You are strictly advisory: NEVER claim tests have passed, NEVER invent execution results, "
            "and NEVER claim authority over final submission grading."
        )
        extra_context = ""

    user_context = (
        f"Track: {scenario.track}\n"
        f"Scenario: {scenario.title} ({scenario.difficulty})\n"
        f"Objective: {objective}\n"
        f"Acceptance criteria:\n{criteria_text}\n"
        f"{extra_context}\n"
        f"Recent logs:\n{logs_text or '(none)'}\n\n"
        f"Active file ({active_file or 'none'}):\n{file_excerpt or '(empty)'}\n\n"
        f"Recent channel messages:\n{recent_chat or '(none)'}\n\n"
        f"Candidate question: {question}"
    )

    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_context},
    ]


async def generate_assistant_reply(
    scenario: ScenarioDetail,
    current_state: dict[str, Any],
    question: str,
) -> AssistantReply:
    settings = get_settings()
    if not settings.ai_configured:
        return AssistantReply(
            text=(
                "AI colleague is currently unavailable (GEMINI_API_KEY is not set on the backend). "
                "You can continue inspecting logs, editing code, and submitting your work normally."
            ),
            model=settings.litellm_gemini_model,
            degraded=True,
        )

    prompt_messages = build_bounded_context(scenario, current_state, question)

    try:
        content, used_model = await complete_with_fallback(
            prompt_messages,
            max_tokens=450,
            temperature=0.3,
        )

        if not content:
            return AssistantReply(
                text=(
                    "AI colleague returned an empty response. Please rephrase your question "
                    "or continue debugging using the logs and workspace files."
                ),
                model=used_model,
                degraded=True,
            )

        return AssistantReply(
            text=content,
            model=used_model,
            degraded=False,
        )
    except Exception:
        # Provider timeouts, rate limits, or auth errors must never break the simulation.
        return AssistantReply(
            text=(
                "AI colleague could not respond right now due to a model provider timeout or error. "
                "Your simulation state is unaffected—continue working or try again shortly."
            ),
            model=settings.litellm_gemini_model,
            degraded=True,
        )
