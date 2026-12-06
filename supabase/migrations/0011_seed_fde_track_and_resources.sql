-- Chunk E5: Seed Forward Deployed Engineering (FDE) scenario and 5 canonical FDE Learning Hub resources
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
  '11111111-1111-4111-8111-111111111601',
  'fde',
  'Meridian Bank Webhook Adapter & HMAC Rotation Migration',
  'intermediate',
  'Enterprise client Meridian Bank cannot receive signed v2 payment webhooks during their zero-downtime migration off a legacy unsigned webhook endpoint. Inspect the Client Briefing Panel, patch src/webhook_adapter.py in Hybrid Monaco to enforce constant-time HMAC-SHA256 verification with dual-secret rotation and legacy payload normalization, document the cutover architecture in client_proposal.json, and coordinate in #fde-meridian-bank.',
  '{
    "task": {
      "channel": "#fde-meridian-bank",
      "objective": "Ship a backward-compatible webhook adapter supporting constant-time SHA-256 HMAC verification, zero-downtime dual-secret rotation, and legacy payload normalization while documenting the rollout architecture for Meridian Bank CISO & Eng Lead.",
      "acceptance_criteria": [
        "Review Meridian Bank constraints in Client Briefing Panel and document zero-downtime rollout in client_proposal.json.",
        "Fix src/webhook_adapter.py in Hybrid Monaco to verify X-Signature-256 (primary + optional secondary secret via hmac.compare_digest) and normalize both legacy and v2 event payloads.",
        "Verify adapter behavior via Terminal/Logs, submit for isolated sandbox testing, and align Meridian Bank stakeholders in #fde-meridian-bank."
      ]
    },
    "client_brief": {
      "client_name": "Meridian Bank",
      "executive_sponsor": "Claire Novak (VP Payments)",
      "technical_contact": "Arjun Mehta (Staff Integration Eng)",
      "go_live_window": "Friday 22:00 UTC (Zero-Downtime Rolling Cutover)",
      "requirements": [
        "Enforce constant-time SHA-256 HMAC verification against X-Signature-256 (`sha256=<hex>`) using hmac.compare_digest.",
        "Support optional `secondary_secret` alongside `primary_secret` so Meridian can rotate keys without dropping in-flight webhooks.",
        "Normalize both v2 payloads (event_id, amount_cents, timestamp) and legacy payloads (txn_ref, amt_cents, ts) into canonical dict output.",
        "Reject tampered or missing signatures explicitly with ValueError."
      ]
    },
    "files": {
      "src/webhook_adapter.py": {
        "language": "python",
        "content": "import hashlib\nimport hmac\nfrom typing import Any\n\n\nclass WebhookAdapter:\n    def __init__(self, primary_secret: str, secondary_secret: str | None = None) -> None:\n        self.primary_secret = primary_secret\n        self.secondary_secret = secondary_secret\n\n    def verify_signature(self, payload_bytes: bytes, signature_header: str) -> bool:\n        # BUG: skips constant-time SHA-256 HMAC verification and ignores secondary rotation secret\n        return bool(signature_header)\n\n    def normalize_payload(self, body: dict[str, Any]) -> dict[str, Any]:\n        # BUG: crashes with KeyError on legacy Meridian Bank schema (txn_ref / amt_cents / ts)\n        return {\n            \"event_id\": body[\"event_id\"],\n            \"amount_cents\": int(body[\"amount_cents\"]),\n            \"timestamp\": body[\"timestamp\"],\n        }\n\n    def handle_webhook(self, payload_bytes: bytes, signature_header: str, body: dict[str, Any]) -> dict[str, Any]:\n        if not self.verify_signature(payload_bytes, signature_header):\n            raise ValueError(\"Invalid webhook signature\")\n        return self.normalize_payload(body)\n"
      },
      "client_proposal.json": {
        "language": "json",
        "content": "{\n  \"architecture_summary\": \"\",\n  \"cutover_strategy\": \"big_bang\",\n  \"dual_secret_rotation_plan\": \"\",\n  \"stakeholder_next_step\": \"\"\n}\n"
      },
      "tests/test_webhook_adapter.py": {
        "language": "python",
        "content": "import hashlib\nimport hmac\nimport unittest\n\nfrom src.webhook_adapter import WebhookAdapter\n\n\nclass ContractTests(unittest.TestCase):\n    def test_hmac_sha256_and_rotation_contract(self):\n        adapter = WebhookAdapter(\"sec-new\", \"sec-old\")\n        raw = b''{\"txn_ref\":\"tx-9\",\"amt_cents\":4500,\"ts\":\"2026-12-06T10:00:00Z\"}''\n        digest = hmac.new(b\"sec-old\", raw, hashlib.sha256).hexdigest()\n        out = adapter.handle_webhook(raw, f\"sha256={digest}\", {\"txn_ref\": \"tx-9\", \"amt_cents\": 4500, \"ts\": \"2026-12-06T10:00:00Z\"})\n        self.assertEqual(out[\"event_id\"], \"tx-9\")\n        self.assertEqual(out[\"amount_cents\"], 4500)\n"
      }
    },
    "timeline_events": [
      {
        "id": "evt-fde-sec",
        "at_seconds": 0,
        "severity": "critical",
        "title": "Meridian Bank Security Blocker: Unsigned Legacy Webhooks",
        "detail": "InfoSec refuses go-live without constant-time HMAC-SHA256 signature verification."
      },
      {
        "id": "evt-fde-rot",
        "at_seconds": 120,
        "severity": "warning",
        "title": "Key Rotation Constraint from Meridian Platform Team",
        "detail": "Cutover must accept both primary_secret and secondary_secret during the 24h migration window."
      },
      {
        "id": "evt-fde-exec",
        "at_seconds": 240,
        "severity": "warning",
        "title": "Executive Sponsor Check-In",
        "detail": "Claire Novak requests a clear Friday 22:00 UTC zero-downtime migration checklist in #fde-meridian-bank."
      }
    ]
  }'::jsonb,
  '[
    {
      "id": "fde-log-1",
      "timestamp": "2026-12-06T11:02:00Z",
      "level": "ERROR",
      "service": "meridian-webhook-bridge",
      "message": "KeyError: ''event_id'' processing legacy payload {''txn_ref'': ''tx-901'', ''amt_cents'': 4500, ''ts'': ''2026-12-06T11:01:55Z''}"
    },
    {
      "id": "fde-log-2",
      "timestamp": "2026-12-06T11:02:35Z",
      "level": "WARN",
      "service": "meridian-sec-audit",
      "message": "WebhookAdapter.verify_signature accepted forged signature header ''invalid-sig'' without HMAC-SHA256 verification"
    },
    {
      "id": "fde-log-3",
      "timestamp": "2026-12-06T11:03:10Z",
      "level": "INFO",
      "service": "client-slack-bridge",
      "message": "Arjun Mehta: Our old gateway rotates signing secret every 12h during Friday cutover — dual-secret verification required."
    }
  ]'::jsonb,
  1800,
  150.00,
  '{
    "Client Engineering": 25,
    "Rapid Prototyping": 20,
    "Technical Communication": 20,
    "Solution Architecture": 20,
    "Stakeholder Management": 15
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
    '22222222-2222-4222-8222-222222222701',
    'fde',
    'Client Engineering',
    'HMAC-SHA256 Webhook Verification & Constant-Time Comparison',
    'Stripe Docs: Verify Webhook Signatures with Constant-Time HMAC',
    'https://docs.stripe.com/webhooks/signature',
    'intermediate',
    12,
    'Explains computing HMAC-SHA256 signatures on raw request bytes and validating them with constant-time comparison to prevent timing attacks.',
    'Use hmac.new(..., hashlib.sha256).hexdigest() and hmac.compare_digest instead of plain equality or non-empty checks.',
    '["Always verify HMAC over raw payload bytes.", "Strip sha256= prefixes cleanly and compare using hmac.compare_digest.", "Raise explicit validation errors on missing or tampered signatures."]'::jsonb,
    true
  ),
  (
    '22222222-2222-4222-8222-222222222702',
    'fde',
    'Rapid Prototyping',
    'Anti-Corruption Adapters & Schema Normalization',
    'Microsoft Azure Architecture: Anti-Corruption Layer Pattern',
    'https://learn.microsoft.com/en-us/azure/architecture/patterns/anti-corruption-layer',
    'intermediate',
    10,
    'Details translating legacy client schemas cleanly into canonical internal contracts so downstream systems remain isolated from legacy quirks.',
    'Build a clean adapter normalizing legacy txn_ref/amt_cents/ts payloads alongside modern v2 schemas.',
    '["Normalize client field names into one canonical contract at the boundary.", "Keep adapter pure and deterministic so contract tests pass locally and in sandbox.", "Preserve backward compatibility during staged cutover."]'::jsonb,
    true
  ),
  (
    '22222222-2222-4222-8222-222222222703',
    'fde',
    'Technical Communication',
    'Clear Integration Runbooks & Client Engineering Briefs',
    'Twilio Security: Webhook Key Rotation Best Practices',
    'https://www.twilio.com/docs/usage/webhooks/webhooks-security',
    'beginner',
    9,
    'Covers explaining signature rotation windows, cutover steps, and verification commands concisely to enterprise integration engineers.',
    'State exact X-Signature-256 format, dual-secret window rules, and rollback criteria concisely in client updates.',
    '["Explain dual-secret acceptance clearly to client security & platform teams.", "Document verification status factually from observed test output.", "Keep executive sponsors informed of blockers resolved."]'::jsonb,
    true
  ),
  (
    '22222222-2222-4222-8222-222222222704',
    'fde',
    'Solution Architecture',
    'Zero-Downtime Migrations & Dual-Secret Key Rotation',
    'Martin Fowler: Strangler Fig & Zero-Downtime Adapter Migration',
    'https://martinfowler.com/bliki/StranglerFigApplication.html',
    'intermediate',
    13,
    'Explains zero-downtime dual-write/dual-read patterns, dual secret verification windows, and safe rollback without dropping client events.',
    'Accept both primary_secret and secondary_secret in memory during cutover so rolling secret rotations drop zero webhooks.',
    '["Avoid big-bang cutovers that drop in-flight webhooks.", "Support overlapping primary and secondary secrets cleanly.", "Document architectural invariants and DLQ/retry safety."]'::jsonb,
    true
  ),
  (
    '22222222-2222-4222-8222-222222222705',
    'fde',
    'Stakeholder Management',
    'Executive Sponsor & InfoSec Cutover Alignment',
    'SVPG / Enterprise Delivery: Managing Client Go-Live Milestones',
    'https://www.svpg.com/',
    'beginner',
    10,
    'Covers aligning executive sponsors, client InfoSec, and integration engineers around explicit go/no-go criteria before production cutover.',
    'Confirm InfoSec sign-off requirements and Friday cutover readiness checklist explicitly with executive sponsors.',
    '["Track executive go-live dates and InfoSec sign-off milestones.", "Communicate risks and rollback triggers transparently.", "Verify every stakeholder requirement in the Client Briefing Panel."]'::jsonb,
    true
  )
on conflict (id) do nothing;
