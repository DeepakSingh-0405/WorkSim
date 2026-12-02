-- Chunk D3: Seed third SWE scenario (Inventory Oversell Race Condition) + SWE Learning Hub resource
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
  '11111111-1111-4111-8111-111111111103',
  'swe',
  'Inventory Oversell Race Condition',
  'advanced',
  'Flash-sale checkout bursts are overselling limited SKUs because concurrent worker threads perform unsynchronized read-check-write stock updates. Eliminate the race condition and protect reservation invariants.',
  '{
    "task": {
      "channel": "#incident-inventory",
      "objective": "Make SKU stock check-and-decrement atomic under concurrent threads so available inventory can never be oversold.",
      "acceptance_criteria": [
        "Synchronize reserve and release operations so concurrent threads cannot oversell limited stock.",
        "Reject invalid non-positive quantities and preserve exact remaining inventory on failure.",
        "Post root-cause and concurrency mitigation summary in #incident-inventory."
      ]
    },
    "files": {
      "src/inventory_service.py": {
        "language": "python",
        "content": "import threading\nimport time\n\n\nclass InventoryService:\n    def __init__(self, initial_stock: dict[str, int]):\n        self.stock = dict(initial_stock)\n        self._lock = threading.Lock()\n\n    def available(self, sku: str) -> int:\n        return int(self.stock.get(sku, 0))\n\n    def reserve(self, sku: str, quantity: int) -> bool:\n        if quantity <= 0:\n            return False\n        # BUG: Check-then-act occurs without holding self._lock, allowing concurrent oversells.\n        current = self.stock.get(sku, 0)\n        time.sleep(0.01)\n        if current < quantity:\n            return False\n        self.stock[sku] = current - quantity\n        return True\n\n    def release(self, sku: str, quantity: int) -> None:\n        if quantity <= 0:\n            return\n        self.stock[sku] = self.stock.get(sku, 0) + quantity\n"
      },
      "tests/test_inventory_service.py": {
        "language": "python",
        "content": "import threading\nfrom concurrent.futures import ThreadPoolExecutor\n\nfrom src.inventory_service import InventoryService\n\n\ndef test_concurrent_reservations_do_not_oversell():\n    svc = InventoryService({\"sku-hot\": 1})\n    barrier = threading.Barrier(4)\n\n    def worker(_):\n        barrier.wait(timeout=5)\n        return svc.reserve(\"sku-hot\", 1)\n\n    with ThreadPoolExecutor(max_workers=4) as pool:\n        results = list(pool.map(worker, range(4)))\n\n    assert sum(1 for r in results if r) == 1\n    assert svc.available(\"sku-hot\") == 0\n"
      },
      "README.md": {
        "language": "markdown",
        "content": "# Incident Brief: Inventory Oversell Race Condition\n\n- **Service:** `inventory-reservation-svc`\n- **SLA:** 35 minutes\n- **Symptom:** Flash sale SKU with `stock=1` produced `8` confirmed reservations under parallel checkout load.\n- **Channel:** `#incident-inventory`\n"
      }
    },
    "timeline_events": [
      {
        "id": "evt-inv-pager",
        "at_seconds": 0,
        "severity": "critical",
        "title": "Fulfillment Alert: Flash-Sale Oversell Detected",
        "detail": "sku-hot started with stock=1 but 8 orders succeeded concurrently."
      },
      {
        "id": "evt-inv-ops",
        "at_seconds": 150,
        "severity": "warning",
        "title": "Warehouse Ops Escalation",
        "detail": "Backorder cancellations rising; confirm atomic reservation guard before re-enabling flash queue."
      },
      {
        "id": "evt-inv-staff",
        "at_seconds": 360,
        "severity": "warning",
        "title": "Staff Engineer Review",
        "detail": "Verify both reserve() and release() acquire the synchronization lock around stock mutations."
      }
    ]
  }'::jsonb,
  '[
    {
      "id": "inv-log-1",
      "timestamp": "2026-12-01T10:05:00Z",
      "level": "INFO",
      "service": "inventory-reservation-svc",
      "message": "Thread-1 read sku=sku-hot available=1 before decrement"
    },
    {
      "id": "inv-log-2",
      "timestamp": "2026-12-01T10:05:00Z",
      "level": "WARN",
      "service": "inventory-reservation-svc",
      "message": "Thread-2 read sku=sku-hot available=1 concurrently (unprotected read-modify-write)"
    },
    {
      "id": "inv-log-3",
      "timestamp": "2026-12-01T10:05:01Z",
      "level": "ERROR",
      "service": "fulfillment-audit",
      "message": "Oversell invariant violated sku=sku-hot reservations=8 initial_stock=1"
    }
  ]'::jsonb,
  2100,
  180.00,
  '{
    "Root Cause Debugging": 25,
    "Code Quality & Testing": 25,
    "System Design Thinking": 20,
    "Stakeholder Communication": 20,
    "Incident Prioritization": 10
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
values (
  '22222222-2222-4222-8222-222222222207',
  'swe',
  'Root Cause Debugging',
  'Concurrency & Mutual Exclusion',
  'Python threading.Lock Synchronization Reference',
  'https://docs.python.org/3/library/threading.html#lock-objects',
  'intermediate',
  12,
  'Covers preventing check-then-act race conditions on shared state using mutual exclusion locks and barrier tests.',
  'Wrap the entire read-check-write critical section in with self._lock: so concurrent worker threads serialize stock decrements safely.',
  '["Identify check-then-act windows between state read and state mutation.", "Protect both reserve and release mutations under the same lock.", "Verify thread safety deterministically with a Barrier concurrency test."]'::jsonb,
  true
)
on conflict (id) do nothing;
