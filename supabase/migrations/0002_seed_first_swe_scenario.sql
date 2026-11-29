-- Chunk B1: Seed the first SWE scenario (static, server-configured)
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
  '11111111-1111-4111-8111-111111111101',
  'swe',
  'Checkout Double-Charge Incident',
  'intermediate',
  'Customers report duplicate charges during payment gateway retries. Inspect the worker code and logs, fix the idempotency bug, and coordinate mitigation with stakeholders before the SLA expires.',
  '{
    "task": {
      "objective": "Eliminate duplicate charges when checkout retries occur after transient gateway timeouts.",
      "acceptance_criteria": [
        "Deduplicate charges using idempotency_key before calling the payment gateway.",
        "Preserve existing successful charge responses on retry without charging twice.",
        "Post a clear root-cause and mitigation update in #incident-checkout."
      ]
    },
    "files": {
      "src/payment_worker.py": {
        "language": "python",
        "content": "from dataclasses import dataclass\n\n\n@dataclass\nclass ChargeResult:\n    order_id: str\n    idempotency_key: str\n    charged: bool\n    amount_cents: int\n\n\nclass PaymentWorker:\n    def __init__(self, gateway):\n        self.gateway = gateway\n        self.processed_keys = {}\n\n    def process_checkout(self, order_id: str, amount_cents: int, idempotency_key: str) -> ChargeResult:\n        # BUG: Always calls gateway.charge without checking processed_keys first.\n        self.gateway.charge(order_id=order_id, amount_cents=amount_cents, key=idempotency_key)\n        result = ChargeResult(\n            order_id=order_id,\n            idempotency_key=idempotency_key,\n            charged=True,\n            amount_cents=amount_cents,\n        )\n        self.processed_keys[idempotency_key] = result\n        return result\n"
      },
      "tests/test_payment_worker.py": {
        "language": "python",
        "content": "from src.payment_worker import PaymentWorker\n\n\nclass FakeGateway:\n    def __init__(self):\n        self.calls = 0\n\n    def charge(self, order_id: str, amount_cents: int, key: str) -> None:\n        self.calls += 1\n\n\ndef test_retry_with_same_idempotency_key_charges_once():\n    gateway = FakeGateway()\n    worker = PaymentWorker(gateway)\n\n    first = worker.process_checkout(\"ord-101\", 4900, \"idem-101\")\n    second = worker.process_checkout(\"ord-101\", 4900, \"idem-101\")\n\n    assert gateway.calls == 1\n    assert first.order_id == second.order_id\n    assert first.amount_cents == second.amount_cents\n"
      },
      "README.md": {
        "language": "markdown",
        "content": "# Incident Brief: Checkout Double-Charge\n\n- **Service:** `checkout-worker`\n- **SLA:** 30 minutes\n- **Symptom:** Retried requests after gateway timeout create duplicate charges.\n- **Channel:** `#incident-checkout`\n"
      }
    },
    "timeline_events": [
      {
        "id": "evt-pager",
        "at_seconds": 0,
        "severity": "warning",
        "title": "PagerDuty Alert: Duplicate Charge Rate > 2%",
        "detail": "Error budget burn elevated on checkout-worker after gateway latency spike."
      },
      {
        "id": "evt-support",
        "at_seconds": 120,
        "severity": "critical",
        "title": "Support Escalation: 14 Affected Orders",
        "detail": "Customer Support confirms retry requests from mobile clients are creating second charges."
      },
      {
        "id": "evt-eng-lead",
        "at_seconds": 300,
        "severity": "warning",
        "title": "Engineering Lead Check-in",
        "detail": "Please share root cause and whether existing idempotency keys are safe to replay."
      }
    ]
  }'::jsonb,
  '[
    {
      "id": "log-1",
      "timestamp": "2026-11-29T10:01:12Z",
      "level": "WARN",
      "service": "checkout-gateway",
      "message": "Upstream timeout after 3000ms for order_id=ord-101 idempotency_key=idem-101"
    },
    {
      "id": "log-2",
      "timestamp": "2026-11-29T10:01:14Z",
      "level": "INFO",
      "service": "checkout-worker",
      "message": "Retrying job order_id=ord-101 attempt=2 idempotency_key=idem-101"
    },
    {
      "id": "log-3",
      "timestamp": "2026-11-29T10:01:15Z",
      "level": "ERROR",
      "service": "billing-audit",
      "message": "Duplicate charge detected for order_id=ord-101 idempotency_key=idem-101 (charge_count=2)"
    }
  ]'::jsonb,
  1800,
  120.00,
  '{
    "Root Cause Debugging": 25,
    "Code Quality & Testing": 25,
    "System Design Thinking": 20,
    "Stakeholder Communication": 20,
    "Incident Prioritization": 10
  }'::jsonb
)
on conflict (id) do nothing;
