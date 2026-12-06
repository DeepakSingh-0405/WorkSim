-- Chunk E2: Seed first Product Management (PM) scenario and 5 canonical PM Learning Hub resources
insert into public.scenarios (
  id,
  track,
  title,
  difficulty,
  summary,
  initial_codebase,
  initial_logs,
  sla_seconds,
  burn_rate_per_min,
  rubric_weights
)
values (
  '11111111-1111-4111-8111-111111111301',
  'pm',
  'Self-Serve Onboarding Activation Drop',
  'intermediate',
  'Day-7 workspace activation plunged from 42% to 24% after mandatory SAML SSO setup was introduced before workspace creation. Query cohort & funnel tables in DuckDB Analytics Studio, prioritize roadmap items with RICE on the Feature Kanban, author an actionable PRD, and align stakeholders in #pm-growth-warroom.',
  '{
    "task": {
      "channel": "#pm-growth-warroom",
      "objective": "Isolate the self-serve onboarding conversion drop via SQL cohort analytics, re-prioritize the Q2 roadmap with RICE within a 2-item sprint cap, write an outcome-driven PRD with testable user stories and guardrail metrics, and align Engineering & Sales.",
      "acceptance_criteria": [
        "Run cohort and funnel drop-off SQL queries in DuckDB Analytics Studio to pinpoint where self-serve signups abandon onboarding.",
        "Reprioritize backlog initiatives across Now (max 2), Next, and Later on Feature Kanban using explicit RICE rationale.",
        "Complete prd_document.json (problem definition, >=2 user stories with Given/When/Then acceptance criteria, North Star & guardrails) and align stakeholders in #pm-growth-warroom."
      ]
    },
    "analytics_tables": {
      "signup_cohorts": [
        {"cohort_week": "2026-W01", "segment": "self_serve", "signups": 1240, "verified_email": 1090, "completed_saml_gate": 1090, "created_first_project": 682, "activated_day7": 521, "median_ttfv_minutes": 11},
        {"cohort_week": "2026-W02", "segment": "self_serve", "signups": 1310, "verified_email": 1152, "completed_saml_gate": 1152, "created_first_project": 720, "activated_day7": 550, "median_ttfv_minutes": 10},
        {"cohort_week": "2026-W03", "segment": "self_serve", "signups": 1280, "verified_email": 1126, "completed_saml_gate": 452, "created_first_project": 360, "activated_day7": 307, "median_ttfv_minutes": 34},
        {"cohort_week": "2026-W04", "segment": "self_serve", "signups": 1350, "verified_email": 1188, "completed_saml_gate": 440, "created_first_project": 351, "activated_day7": 298, "median_ttfv_minutes": 37},
        {"cohort_week": "2026-W01", "segment": "enterprise", "signups": 140, "verified_email": 136, "completed_saml_gate": 132, "created_first_project": 112, "activated_day7": 94, "median_ttfv_minutes": 28},
        {"cohort_week": "2026-W02", "segment": "enterprise", "signups": 150, "verified_email": 146, "completed_saml_gate": 140, "created_first_project": 120, "activated_day7": 101, "median_ttfv_minutes": 26},
        {"cohort_week": "2026-W03", "segment": "enterprise", "signups": 145, "verified_email": 141, "completed_saml_gate": 137, "created_first_project": 116, "activated_day7": 99, "median_ttfv_minutes": 25},
        {"cohort_week": "2026-W04", "segment": "enterprise", "signups": 155, "verified_email": 150, "completed_saml_gate": 146, "created_first_project": 124, "activated_day7": 105, "median_ttfv_minutes": 24}
      ],
      "funnel_events": [
        {"step_order": 1, "step_name": "signup_submitted", "self_serve_drop_pct": 4.2, "enterprise_drop_pct": 1.8, "median_time_sec": 45},
        {"step_order": 2, "step_name": "email_verified", "self_serve_drop_pct": 12.0, "enterprise_drop_pct": 2.9, "median_time_sec": 110},
        {"step_order": 3, "step_name": "mandatory_saml_sso_gate", "self_serve_drop_pct": 61.5, "enterprise_drop_pct": 3.1, "median_time_sec": 1420},
        {"step_order": 4, "step_name": "workspace_template_selected", "self_serve_drop_pct": 8.4, "enterprise_drop_pct": 7.5, "median_time_sec": 135},
        {"step_order": 5, "step_name": "first_project_activated", "self_serve_drop_pct": 6.1, "enterprise_drop_pct": 6.8, "median_time_sec": 240}
      ]
    },
    "preset_queries": [
      {
        "id": "q-cohort-activation",
        "label": "Weekly Cohort Activation",
        "sql": "SELECT cohort_week, segment, signups, completed_saml_gate, activated_day7, ROUND(activated_day7 * 100.0 / signups, 1) AS activation_pct, median_ttfv_minutes FROM signup_cohorts ORDER BY segment, cohort_week;"
      },
      {
        "id": "q-funnel-dropoff",
        "label": "Funnel Bottleneck Steps",
        "sql": "SELECT step_order, step_name, self_serve_drop_pct, enterprise_drop_pct, median_time_sec FROM funnel_events ORDER BY self_serve_drop_pct DESC;"
      },
      {
        "id": "q-saml-impact",
        "label": "Pre vs Post SAML Self-Serve",
        "sql": "SELECT CASE WHEN cohort_week IN (''2026-W01'', ''2026-W02'') THEN ''pre_saml_gate'' ELSE ''post_saml_gate'' END AS period, SUM(signups) AS total_signups, SUM(activated_day7) AS total_activated, ROUND(SUM(activated_day7) * 100.0 / SUM(signups), 1) AS activation_rate_pct FROM signup_cohorts WHERE segment = ''self_serve'' GROUP BY 1;"
      }
    ],
    "roadmap_backlog": [
      {
        "id": "feat-defer-saml",
        "title": "Defer SAML SSO Gate Until Team Invite (>=5 seats)",
        "owner_team": "Growth + Auth",
        "reach": 1200,
        "impact": 3.0,
        "confidence": 0.9,
        "effort": 2.0,
        "summary": "Let solo & small self-serve signups enter sandbox workspace first; require SAML when org invites >=5 members or enables Enterprise SSO."
      },
      {
        "id": "feat-quickstart-templates",
        "title": "Role-Based One-Click Quickstart Templates",
        "owner_team": "Onboarding Experience",
        "reach": 850,
        "impact": 2.0,
        "confidence": 0.85,
        "effort": 2.0,
        "summary": "Replace blank state with starter workflow templates so new users reach first value in under 5 minutes."
      },
      {
        "id": "feat-inapp-checklist",
        "title": "Interactive Onboarding Progress Checklist",
        "owner_team": "Growth",
        "reach": 900,
        "impact": 1.5,
        "confidence": 0.8,
        "effort": 2.0,
        "summary": "Persistent 3-step activation checklist nudging users toward first project and teammate invite."
      },
      {
        "id": "feat-custom-dark-theme",
        "title": "Custom Branded Workspace Themes",
        "owner_team": "Core UI",
        "reach": 150,
        "impact": 0.5,
        "confidence": 0.6,
        "effort": 4.0,
        "summary": "Allow admins to upload custom hex palettes and banner logos for workspace chrome."
      }
    ],
    "files": {
      "prd_document.json": {
        "language": "json",
        "content": "{\n  \"title\": \"Self-Serve Onboarding Recovery PRD\",\n  \"target_segment\": \"self_serve\",\n  \"problem_statement\": \"\",\n  \"sql_evidence_summary\": \"\",\n  \"user_stories\": [\n    {\n      \"id\": \"US-1\",\n      \"role\": \"Self-serve trial user\",\n      \"goal\": \"\",\n      \"acceptance_criteria\": \"\"\n    }\n  ],\n  \"north_star_metric\": \"\",\n  \"guardrail_metrics\": [],\n  \"non_goals\": \"\"\n}\n"
      },
      "roadmap_plan.json": {
        "language": "json",
        "content": "{\n  \"prioritization_framework\": \"gut_feel\",\n  \"columns\": {\n    \"now\": [],\n    \"next\": [\"feat-custom-dark-theme\"],\n    \"later\": [\"feat-defer-saml\", \"feat-quickstart-templates\", \"feat-inapp-checklist\"]\n  },\n  \"rice_rationale\": \"\",\n  \"stakeholder_tradeoff_note\": \"\"\n}\n"
      },
      "EXEC_BRIEF.md": {
        "language": "markdown",
        "content": "# Growth & Onboarding Incident Brief\n\n- **Channel:** `#pm-growth-warroom`\n- **SLA:** 30 minutes\n- **Sprint Capacity Constraint:** Engineering can commit at most **2 items** in the `Now` column this sprint.\n- **Security Policy Constraint:** Enterprise accounts and workspaces inviting >= 5 seats must still enforce SAML SSO.\n"
      }
    },
    "timeline_events": [
      {
        "id": "evt-pm-eng",
        "at_seconds": 0,
        "severity": "critical",
        "title": "Growth Analytics Alert: Self-Serve Day-7 Activation at 22.1%",
        "detail": "Week-3 and Week-4 cohorts dropped nearly 20 points compared to W01-W02 baseline (42%)."
      },
      {
        "id": "evt-pm-cap",
        "at_seconds": 120,
        "severity": "warning",
        "title": "Engineering Capacity Check",
        "detail": "Tech Lead confirms max 2 initiatives fit in Now sprint; low-RICE UI polish must stay in Later."
      },
      {
        "id": "evt-pm-sec",
        "at_seconds": 300,
        "severity": "warning",
        "title": "Enterprise Security & Sales Constraint",
        "detail": "Security requires SAML SSO enforcement for Enterprise orgs and when inviting >= 5 external members."
      }
    ]
  }'::jsonb,
  '[
    {
      "id": "pm-log-1",
      "timestamp": "2026-12-06T09:05:00Z",
      "level": "ERROR",
      "service": "growth-funnel-alert",
      "message": "self_serve cohort 2026-W04 day7_activation=22.1% vs baseline=42.0% median_ttfv_minutes=37"
    },
    {
      "id": "pm-log-2",
      "timestamp": "2026-12-06T09:05:30Z",
      "level": "WARN",
      "service": "support-triage",
      "message": "148 tickets tagged blocked_on_it_admin during mandatory_saml_sso_gate before workspace creation"
    },
    {
      "id": "pm-log-3",
      "timestamp": "2026-12-06T09:06:10Z",
      "level": "INFO",
      "service": "enterprise-sales-crm",
      "message": "Enterprise AE note: SOC2 prospects still require mandatory SAML SSO enforcement before multi-team rollout"
    }
  ]'::jsonb,
  1800,
  120.00,
  '{
    "User Story Quality": 25,
    "Problem Definition": 20,
    "Prioritization Framework": 20,
    "Stakeholder Alignment": 20,
    "Metrics & Success Criteria": 15
  }'::jsonb
)
on conflict (id) do nothing;

insert into public.learning_resources (
  id,
  track,
  dimension,
  topic,
  title,
  source_url,
  difficulty,
  estimated_reading_minutes,
  summary,
  snippet,
  takeaways,
  is_canonical
)
values
  (
    '22222222-2222-4222-8222-222222222401',
    'pm',
    'User Story Quality',
    'INVEST Stories & Testable Acceptance Criteria',
    'Atlassian Agile Coach: User Stories & Acceptance Criteria',
    'https://www.atlassian.com/agile/project-management/user-stories',
    'beginner',
    10,
    'Covers structuring user stories around persona, outcome, and verifiable Given/When/Then acceptance criteria that engineering can implement directly.',
    'Pair each user story with unambiguous persona value and testable Given/When/Then pass/fail acceptance criteria.',
    '["Specify the target persona and concrete user outcome rather than vague UI wishes.", "Write testable Given/When/Then acceptance criteria including edge/security gates.", "Keep stories small enough to ship within a single sprint."]'::jsonb,
    true
  ),
  (
    '22222222-2222-4222-8222-222222222402',
    'pm',
    'Problem Definition',
    'Funnel & Cohort Activation SQL Diagnostics',
    'Amplitude: Mastering Retention & Funnel Cohort Analysis',
    'https://amplitude.com/blog/cohort-analysis',
    'intermediate',
    12,
    'Shows how to segment conversion funnels by acquisition cohort and customer tier before jumping to feature solutions.',
    'Segment funnel steps by cohort week and customer tier (self-serve vs enterprise) to separate global outages from localized friction.',
    '["Always isolate pre-change vs post-change weekly cohorts before scoping a fix.", "Compare drop-off across segments so enterprise constraints do not break self-serve activation.", "Cite exact drop-off percentages and Time-To-First-Value deltas in the PRD."]'::jsonb,
    true
  ),
  (
    '22222222-2222-4222-8222-222222222403',
    'pm',
    'Prioritization Framework',
    'RICE Scoring & Sprint Capacity Tradeoffs',
    'Intercom: RICE Simple Prioritization for Product Managers',
    'https://www.intercom.com/blog/rice-simple-prioritization-for-product-managers/',
    'beginner',
    11,
    'Explains scoring initiatives using (Reach x Impact x Confidence) / Effort so roadmap decisions reflect measurable leverage under fixed sprint capacity.',
    'Rank candidates transparently with RICE = (Reach x Impact x Confidence) / Effort and defer low-leverage UI polish.',
    '["Compute RICE explicitly across Reach, Impact, Confidence, and Effort.", "Honor Engineering sprint capacity limits in Now rather than stuffing the backlog.", "Explicitly justify what stays in Next and Later (Non-Goals)."]'::jsonb,
    true
  ),
  (
    '22222222-2222-4222-8222-222222222404',
    'pm',
    'Stakeholder Alignment',
    'Cross-Functional Alignment (Engineering & Security/Sales)',
    'SVPG: Empowered Product Teams & Outcome Roadmaps',
    'https://www.svpg.com/product-roadmaps/',
    'intermediate',
    13,
    'Details aligning Engineering capacity, Enterprise Sales, and Security around shared problem evidence and explicit non-negotiable constraints.',
    'Resolve conflicting Sales and Growth incentives by protecting enterprise security invariants while unblocking self-serve time-to-value.',
    '["Address Engineering sprint constraints directly when scoping Now deliverables.", "Preserve Enterprise Security/Sales requirements with conditional SAML triggers.", "Broadcast decisions, risks, and tradeoffs clearly in the stakeholder warroom."]'::jsonb,
    true
  ),
  (
    '22222222-2222-4222-8222-222222222405',
    'pm',
    'Metrics & Success Criteria',
    'North Star Metrics & Counter-Metric Guardrails',
    'Reforge: Choosing North Star & Guardrail Metrics',
    'https://www.reforge.com/blog/north-star-metric',
    'intermediate',
    12,
    'Explains pairing primary activation/conversion targets with security, support-load, and enterprise conversion guardrails to avoid local maxima.',
    'Never ship an activation experiment without guardrail counter-metrics protecting enterprise compliance and support load.',
    '["Tie the North Star metric directly to Day-7 workspace activation and TTFV.", "Pair conversion goals with >=2 guardrails (enterprise conversion, SSO/security compliance, ticket volume).", "State concrete baseline vs target values."]'::jsonb,
    true
  )
on conflict (id) do nothing;
