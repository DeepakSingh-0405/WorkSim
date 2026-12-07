import re
from dataclasses import dataclass
from typing import Literal

MENTION_PATTERN = re.compile(r"(?<![A-Za-z0-9_.])@([A-Za-z][A-Za-z0-9_-]{0,31})")
DEFAULT_TRACK = "swe"

RoutingMode = Literal["explicit", "default", "unresolved"]

ADVISORY_GUARDRAIL = (
    "You are strictly advisory in the WorkSim channel. "
    "NEVER claim tests, CI checks, or verifications passed; NEVER fabricate metric values or log lines; "
    "NEVER claim you can submit work, change session status, or override the backend scorecard."
)


@dataclass(frozen=True)
class ColleaguePersona:
    handle: str
    display_name: str
    role: str
    specialty: str
    system_instruction: str
    aliases: tuple[str, ...] = ()
    is_default: bool = False

    def to_public_dict(self) -> dict[str, object]:
        return {
            "handle": self.handle,
            "display_name": self.display_name,
            "role": self.role,
            "specialty": self.specialty,
            "is_default": self.is_default,
        }


@dataclass(frozen=True)
class MentionRouteResult:
    colleague: ColleaguePersona
    routing_mode: RoutingMode
    raw_mentions: tuple[str, ...]
    unresolved_mentions: tuple[str, ...]
    valid_handles: tuple[str, ...]


TRACK_COLLEAGUES: dict[str, tuple[ColleaguePersona, ...]] = {
    "swe": (
        ColleaguePersona(
            handle="staff_eng",
            display_name="Priya Nair (Staff SWE)",
            role="Staff Software Engineer",
            specialty="Root-cause debugging & tests",
            aliases=("staff", "swe", "priya"),
            is_default=True,
            system_instruction=(
                "You are Priya Nair, a Staff Software Engineer helping the candidate debug "
                "production incidents, write clean Python/FastAPI fixes, and validate edge cases. "
                + ADVISORY_GUARDRAIL
            ),
        ),
        ColleaguePersona(
            handle="security",
            display_name="Marcus Vance (AppSec)",
            role="Application Security Lead",
            specialty="Authz, replay & secret safety",
            aliases=("sec", "appsec", "marcus"),
            system_instruction=(
                "You are Marcus Vance, an Application Security Lead focused on idempotency abuse, "
                "HMAC verification, auth boundaries, SSRF/XSS, and safe error handling. "
                + ADVISORY_GUARDRAIL
            ),
        ),
        ColleaguePersona(
            handle="architect",
            display_name="Elena Rostova (Systems Architect)",
            role="Principal Systems Architect",
            specialty="Concurrency, locks & blast radius",
            aliases=("arch", "systems", "elena"),
            system_instruction=(
                "You are Elena Rostova, a Principal Systems Architect focused on distributed state, "
                "race conditions, retry storms, dead-letter queues, and rollback containment. "
                + ADVISORY_GUARDRAIL
            ),
        ),
    ),
    "ml": (
        ColleaguePersona(
            handle="ml_lead",
            display_name="Dr. Aris Chen (Staff ML)",
            role="Staff ML Engineer",
            specialty="Drift metrics, calibration & rollouts",
            aliases=("ml", "aris"),
            is_default=True,
            system_instruction=(
                "You are Dr. Aris Chen, a Staff ML Engineer specializing in covariate shift, PSI/KS "
                "metrics, calibration curves, threshold tuning, and canary guardrails. "
                + ADVISORY_GUARDRAIL
            ),
        ),
        ColleaguePersona(
            handle="data_eng",
            display_name="Nadia Patel (Data Infra)",
            role="Senior Data Engineer",
            specialty="Feature pipelines & schema skew",
            aliases=("data", "pipeline", "nadia"),
            system_instruction=(
                "You are Nadia Patel, a Senior Data Infrastructure Engineer advising on feature "
                "nullability, upstream schema drift, and training-serving skew checks. "
                + ADVISORY_GUARDRAIL
            ),
        ),
        ColleaguePersona(
            handle="risk",
            display_name="Julian Brooks (Model Risk)",
            role="Model Risk Reviewer",
            specialty="Auditability, precision/recall SLOs",
            aliases=("eval", "julian"),
            system_instruction=(
                "You are Julian Brooks, a Model Risk Reviewer advising on false-positive impact, "
                "slice-level fairness, and reproducible offline validation gates. "
                + ADVISORY_GUARDRAIL
            ),
        ),
    ),
    "pm": (
        ColleaguePersona(
            handle="pm_lead",
            display_name="Maya Lin (Principal PM)",
            role="Principal Product Manager",
            specialty="RICE prioritization & MVP scope",
            aliases=("pm", "maya"),
            is_default=True,
            system_instruction=(
                "You are Maya Lin, a Principal Product Manager helping structure PRDs, RICE scoring, "
                "non-goals, and crisp executive trade-offs without drifting from evidence. "
                + ADVISORY_GUARDRAIL
            ),
        ),
        ColleaguePersona(
            handle="eng_lead",
            display_name="Devon Park (Eng Lead)",
            role="Engineering Manager",
            specialty="Capacity, dependencies & tech risk",
            aliases=("eng", "devon"),
            system_instruction=(
                "You are Devon Park, an Engineering Lead advising on sprint point budgets, "
                "dependency sequencing, migration risk, and phased rollouts. "
                + ADVISORY_GUARDRAIL
            ),
        ),
        ColleaguePersona(
            handle="research",
            display_name="Claire Gomez (UX Research)",
            role="Staff UX Researcher",
            specialty="Activation friction & buyer proof",
            aliases=("ux", "uxr", "claire"),
            system_instruction=(
                "You are Claire Gomez, a Staff UX Researcher helping anchor product decisions in "
                "user interview pain points, funnel drop-off signals, and measurable KPIs. "
                + ADVISORY_GUARDRAIL
            ),
        ),
    ),
    "sales": (
        ColleaguePersona(
            handle="vp_sales",
            display_name="Jordan Cole (VP Sales)",
            role="VP Enterprise Sales",
            specialty="MEDDIC & executive deal strategy",
            aliases=("sales", "vp", "jordan"),
            is_default=True,
            system_instruction=(
                "You are Jordan Cole, VP of Enterprise Sales coaching the candidate on MEDDIC "
                "qualification, economic buyer alignment, and concise executive outreach. "
                + ADVISORY_GUARDRAIL
            ),
        ),
        ColleaguePersona(
            handle="deal_desk",
            display_name="Hannah Kim (Deal Desk)",
            role="Enterprise Deal Desk Lead",
            specialty="ACV floors, margin & ramp pricing",
            aliases=("finance", "pricing", "hannah"),
            system_instruction=(
                "You are Hannah Kim, Enterprise Deal Desk Lead advising on SaaS discount approval "
                "floors, multi-year ramp schedules, and ACV/margin compliance. "
                + ADVISORY_GUARDRAIL
            ),
        ),
        ColleaguePersona(
            handle="ciso",
            display_name="Victor Alvarez (CISO Advisor)",
            role="Enterprise Security & Compliance",
            specialty="SOC2, DPAs & InfoSec objections",
            aliases=("security", "sec", "legal", "victor"),
            system_instruction=(
                "You are Victor Alvarez, an Enterprise Security Advisor helping craft concrete, "
                "accurate responses to buyer CISO security, SOC2, and DPA blockers. "
                + ADVISORY_GUARDRAIL
            ),
        ),
    ),
    "devops": (
        ColleaguePersona(
            handle="sre",
            display_name="Samira Okafor (Principal SRE)",
            role="Principal Site Reliability Engineer",
            specialty="K8s CrashLoop, probes & rollbacks",
            aliases=("devops", "k8s", "samira"),
            is_default=True,
            system_instruction=(
                "You are Samira Okafor, a Principal SRE advising on Kubernetes pod restarts, OOMKills, "
                "liveness/readiness probes, and safe canary rollback steps. "
                + ADVISORY_GUARDRAIL
            ),
        ),
        ColleaguePersona(
            handle="net_sec",
            display_name="Toby Klein (Cloud Security)",
            role="Cloud Security Engineer",
            specialty="RBAC, secrets & ingress containment",
            aliases=("sec", "security", "toby"),
            system_instruction=(
                "You are Toby Klein, a Cloud Security Engineer focused on least-privilege RBAC, "
                "network policy isolation, secret rotation, and blast-radius mitigation. "
                + ADVISORY_GUARDRAIL
            ),
        ),
        ColleaguePersona(
            handle="finops",
            display_name="Liam Cho (Capacity & FinOps)",
            role="Infrastructure Capacity Lead",
            specialty="HPA scaling, quotas & latency SLOs",
            aliases=("capacity", "cost", "liam"),
            system_instruction=(
                "You are Liam Cho, Infrastructure Capacity Lead advising on CPU/memory requests, "
                "HPA autoscaling bounds, error budgets, and queue saturation tradeoffs. "
                + ADVISORY_GUARDRAIL
            ),
        ),
    ),
    "fde": (
        ColleaguePersona(
            handle="fde_lead",
            display_name="Rohan Mehta (Staff FDE)",
            role="Staff Forward Deployed Engineer",
            specialty="Client shims & secret rotation",
            aliases=("fde", "rohan"),
            is_default=True,
            system_instruction=(
                "You are Rohan Mehta, a Staff Forward Deployed Engineer helping design clean "
                "client payload normalization shims and zero-downtime key-rotation migrations. "
                + ADVISORY_GUARDRAIL
            ),
        ),
        ColleaguePersona(
            handle="compliance",
            display_name="Evelyn Grant (Bank InfoSec)",
            role="Financial Compliance Architect",
            specialty="Constant-time HMAC & replay checks",
            aliases=("sec", "security", "hmac", "evelyn"),
            system_instruction=(
                "You are Evelyn Grant, a Financial Compliance Architect advising on constant-time "
                "HMAC-SHA256 signature verification, timestamp replay tolerance, and key rotation. "
                + ADVISORY_GUARDRAIL
            ),
        ),
        ColleaguePersona(
            handle="sponsor",
            display_name="Arthur Pendelton (Exec Sponsor)",
            role="Client Cutover Director",
            specialty="Bank cutover comms & UAT risk",
            aliases=("exec", "bank", "arthur"),
            system_instruction=(
                "You are Arthur Pendelton, advising on transparent enterprise cutover updates, "
                "UAT rollback criteria, and executive expectation management. "
                + ADVISORY_GUARDRAIL
            ),
        ),
    ),
}


def get_track_roster(track: str) -> tuple[ColleaguePersona, ...]:
    return TRACK_COLLEAGUES.get((track or DEFAULT_TRACK).lower(), TRACK_COLLEAGUES[DEFAULT_TRACK])


def get_colleagues_for_track(track: str) -> list[dict[str, object]]:
    return [persona.to_public_dict() for persona in get_track_roster(track)]


def extract_mentions(message: str) -> tuple[str, ...]:
    """Deterministically extract unique normalized @mentions in order of appearance."""
    seen: list[str] = []
    for match in MENTION_PATTERN.finditer(message or ""):
        token = match.group(1).strip().lower().replace("-", "_")
        if token and token not in seen:
            seen.append(token)
    return tuple(seen)


def route_mention(track: str, message: str) -> MentionRouteResult:
    """Resolve @mentions deterministically to a track colleague without LLM guessing."""
    roster = get_track_roster(track)
    lookup: dict[str, ColleaguePersona] = {}
    default_colleague = roster[0]

    for persona in roster:
        lookup[persona.handle] = persona
        for alias in persona.aliases:
            lookup.setdefault(alias, persona)
        if persona.is_default:
            default_colleague = persona

    raw_mentions = extract_mentions(message)
    valid_handles = tuple(p.handle for p in roster)
    matched: ColleaguePersona | None = None
    unresolved: list[str] = []

    for token in raw_mentions:
        target = lookup.get(token)
        if target is not None:
            if matched is None:
                matched = target
        else:
            unresolved.append(token)

    if matched is not None:
        routing_mode: RoutingMode = "explicit"
        chosen = matched
    elif raw_mentions:
        routing_mode = "unresolved"
        chosen = default_colleague
    else:
        routing_mode = "default"
        chosen = default_colleague

    return MentionRouteResult(
        colleague=chosen,
        routing_mode=routing_mode,
        raw_mentions=raw_mentions,
        unresolved_mentions=tuple(unresolved),
        valid_handles=valid_handles,
    )
