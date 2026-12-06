-- Chunk E3: Seed Sales & Business Development scenario and 5 canonical Sales Learning Hub resources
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
  '11111111-1111-4111-8111-111111111401',
  'sales',
  'Apex FinTech Renewal & SOC2 Security Objection',
  'intermediate',
  'Apex FinTech wants to expand from 60 to 120 seats ($1,020/seat/yr list), but Procurement demands a 30% discount and CISO blocked sign-off pending SOC2 Type II + SAML SSO assurances. Qualify via MEDDIC in CRM Pipeline, model a margin-safe quote in CPQ Deal Calculator, draft the buyer response in Email Composer, and coordinate closing steps.',
  '{
    "task": {
      "channel": "#deal-apex-enterprise",
      "objective": "Protect gross margin (>= 72%, max discount <= 15%) on the 120-seat Apex FinTech expansion, resolve the CISO SOC2/SSO objection, document complete MEDDIC discovery in CRM Notes, and send an executive email with a clear mutual close plan.",
      "acceptance_criteria": [
        "Review buyer objections in CRM Pipeline and complete MEDDIC discovery notes in deal_strategy.json.",
        "Configure cpq_quote.json in CPQ Deal Calculator with >= 120 seats, <= 15% discount, >= 72% gross margin, and SOC2 compliance package.",
        "Author customer_email.txt addressing both Procurement pricing and CISO SOC2/SSO concerns with a clear mutual close plan, and align deal desk in #deal-apex-enterprise."
      ]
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
      "implementation_cost_usd": 3500
    },
    "crm_pipeline": [
      {
        "id": "opp-apex-120",
        "account": "Apex FinTech",
        "stage": "Negotiation & Security Review",
        "arr_potential_usd": 128400,
        "target_seats": 120,
        "champion": "Maya Lin (VP Engineering)",
        "economic_buyer": "David Vance (CFO)",
        "blockers": ["Procurement asks for 30% discount", "CISO requests SOC2 Type II & SAML SSO attestation"],
        "is_primary": true
      },
      {
        "id": "opp-northstar-45",
        "account": "Northstar Logistics",
        "stage": "Discovery",
        "arr_potential_usd": 45900,
        "target_seats": 45,
        "champion": "Elena Park (IT Director)",
        "economic_buyer": "Unconfirmed",
        "blockers": ["Needs discovery call on workflow automation ROI"],
        "is_primary": false
      },
      {
        "id": "opp-beacon-80",
        "account": "Beacon Health",
        "stage": "Proposal Sent",
        "arr_potential_usd": 81600,
        "target_seats": 80,
        "champion": "Raj Patel (Head of Platform)",
        "economic_buyer": "Sarah Cole (COO)",
        "blockers": ["Waiting on HIPAA BAA redlines"],
        "is_primary": false
      }
    ],
    "files": {
      "cpq_quote.json": {
        "language": "json",
        "content": "{\n  \"account\": \"Apex FinTech\",\n  \"seats\": 60,\n  \"term_months\": 12,\n  \"discount_pct\": 30,\n  \"include_soc2_package\": false,\n  \"include_implementation\": false,\n  \"payment_terms\": \"Net 90\",\n  \"close_plan_next_step\": \"\"\n}\n"
      },
      "deal_strategy.json": {
        "language": "json",
        "content": "{\n  \"stage\": \"Negotiation & Security Review\",\n  \"meddic_metrics\": \"\",\n  \"economic_buyer\": \"\",\n  \"decision_criteria\": \"\",\n  \"champion\": \"\",\n  \"identified_pain\": \"\",\n  \"discovery_notes\": \"\"\n}\n"
      },
      "customer_email.txt": {
        "language": "markdown",
        "content": "Subject: Apex FinTech 120-Seat Expansion — Pricing & Security Follow-Up\n\nHi Maya and David,\n\n[Draft your value-based pricing response, SOC2/SSO assurance, and proposed Mutual Close Plan step here.]\n"
      }
    },
    "timeline_events": [
      {
        "id": "evt-sales-proc",
        "at_seconds": 0,
        "severity": "critical",
        "title": "Procurement Pushback: 30% Discount Requested",
        "detail": "Apex Procurement demands 30% off list price ($1,020/seat/yr); Deal Desk caps discount at 15% and requires >= 72% gross margin."
      },
      {
        "id": "evt-sales-ciso",
        "at_seconds": 120,
        "severity": "warning",
        "title": "CISO Security Hold: SOC2 Type II & SAML SSO",
        "detail": "Security review requires SOC2 Type II trust report + SAML SSO module before legal redlines finish."
      },
      {
        "id": "evt-sales-cfo",
        "at_seconds": 240,
        "severity": "warning",
        "title": "CFO ROI Deadline",
        "detail": "David Vance (CFO) approves Q4 spend only if payback is < 6 months with clear Mutual Close Plan date."
      }
    ]
  }'::jsonb,
  '[
    {
      "id": "sales-log-1",
      "timestamp": "2026-12-06T10:00:00Z",
      "level": "WARN",
      "service": "crm-activity",
      "message": "Apex FinTech procurement requested 30% discount; Deal Desk ceiling is 15% discount with >= 72% gross margin."
    },
    {
      "id": "sales-log-2",
      "timestamp": "2026-12-06T10:01:15Z",
      "level": "ERROR",
      "service": "security-review",
      "message": "CISO flagged open security blocker: require SOC2 Type II report, SAML SSO enforcement, and audit logs."
    },
    {
      "id": "sales-log-3",
      "timestamp": "2026-12-06T10:02:30Z",
      "level": "INFO",
      "service": "champion-call-notes",
      "message": "Champion Maya Lin (VP Eng) confirmed current manual compliance audits cost $240k/yr (~4.2 month payback at 15% discount)."
    }
  ]'::jsonb,
  1800,
  150.00,
  '{
    "Objection Handling": 25,
    "Prospecting & Discovery": 20,
    "Solution Presentation": 20,
    "Relationship Building": 20,
    "Closing Technique": 15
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
    '22222222-2222-4222-8222-222222222501',
    'sales',
    'Objection Handling',
    'Price Discount & Security Objection Reframing',
    'Gong Labs: Handling Pricing & Security Objections Without Margin Erosion',
    'https://www.gong.io/blog/objection-handling/',
    'intermediate',
    12,
    'Demonstrates reframing aggressive procurement discount demands around quantified ROI payback and unblocking security reviews cleanly.',
    'Trade concessions (e.g., Net 30 or 24-month commitment) rather than caving on >15% margin-destroying discounts.',
    '["Anchor value to quantified customer savings before discussing discount.", "Protect Deal Desk margin floors (>= 72%) and cap discounts at policy limits.", "Address CISO SOC2 Type II and SAML requirements directly with artifacts."]'::jsonb,
    true
  ),
  (
    '22222222-2222-4222-8222-222222222502',
    'sales',
    'Prospecting & Discovery',
    'MEDDIC Enterprise Deal Qualification',
    'MEDDIC Academy: Metrics, Economic Buyer & Decision Criteria',
    'https://meddic.academy/what-is-meddic/',
    'beginner',
    11,
    'Structured guide to qualifying complex enterprise expansions across Metrics, Economic Buyer, Decision Criteria, Decision Process, Pain, and Champion.',
    'Verify the Economic Buyer, quantified pain metrics, and Champion alignment before submitting commercial terms.',
    '["Quantify business pain in annual dollars or hours saved.", "Identify both Champion and Economic Buyer explicitly in CRM notes.", "Capture technical & security Decision Criteria upfront."]'::jsonb,
    true
  ),
  (
    '22222222-2222-4222-8222-222222222503',
    'sales',
    'Solution Presentation',
    'Executive Value & ROI Business Case Framing',
    'Gartner: Communicating Quantified Business Value to CFO Buyers',
    'https://www.gartner.com/en/sales',
    'intermediate',
    10,
    'Covers presenting tailored pricing, SOC2 compliance scope, and payback periods concisely in executive buyer communications.',
    'Connect product capabilities directly to CFO payback windows (<6 months) and CISO security posture.',
    '["Present a clear 120-seat commercial summary with SOC2/SSO scope included.", "Quantify net ROI and payback period in plain executive prose.", "Avoid generic feature dumps unrelated to buyer pain."]'::jsonb,
    true
  ),
  (
    '22222222-2222-4222-8222-222222222504',
    'sales',
    'Relationship Building',
    'Multi-Threading Across Champion, CISO & CFO',
    'Harvard Business Review: Multi-Threading Enterprise Stakeholder Consensus',
    'https://hbr.org/topic/subject/sales',
    'intermediate',
    12,
    'Explains coordinating technical champions, security teams, and finance buyers together so deals do not stall in single-threaded silos.',
    'Coordinate your Champion, CISO, and CFO together while keeping internal Deal Desk aligned.',
    '["Engage the Champion to co-sell the ROI narrative to Finance.", "Give the CISO concrete trust/SOC2 assurances directly.", "Keep Deal Desk informed of concessions and payment terms."]'::jsonb,
    true
  ),
  (
    '22222222-2222-4222-8222-222222222505',
    'sales',
    'Closing Technique',
    'Mutual Close Plans & Commercial Next Steps',
    'Clari: Building Actionable Mutual Action & Close Plans',
    'https://www.clari.com/blog/',
    'beginner',
    9,
    'Shows how time-bound mutual close plans align legal redlines, security sign-off, and executive signature dates cleanly.',
    'Every late-stage negotiation needs a dated, mutually agreed next step across security, legal, and signature.',
    '["End every proposal email with a concrete date/meeting next step.", "Pair discount/payment terms (e.g., Net 30) with Q4 close milestones.", "Confirm security sign-off owner and target signature date."]'::jsonb,
    true
  )
on conflict (id) do nothing;
