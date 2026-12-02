-- Chunk D2: Seed second SWE scenario (API Rate Limiter Sliding-Window Bug) + SWE Learning Hub resource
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
  '11111111-1111-4111-8111-111111111102',
  'swe',
  'API Rate Limiter Sliding-Window Bug',
  'beginner',
  'Public API clients are both slipping past burst limits and hitting false 429s on window boundaries. Fix the sliding-window rate limiter eviction and threshold logic before error burn escalates.',
  '{
    "task": {
      "channel": "#incident-ratelimit",
      "objective": "Enforce exact per-client max_requests within sliding window_seconds and evict timestamps expired at window boundaries.",
      "acceptance_criteria": [
        "Block requests once active in-window timestamps reach max_requests.",
        "Evict timestamps where now - ts >= window_seconds cleanly without retaining expired calls.",
        "Isolate counters per client_id and post root-cause + mitigation in #incident-ratelimit."
      ]
    },
    "files": {
      "src/rate_limiter.py": {
        "language": "python",
        "content": "class SlidingWindowLimiter:\n    def __init__(self, max_requests: int, window_seconds: float):\n        self.max_requests = max_requests\n        self.window_seconds = window_seconds\n        self.requests = {}\n\n    def allow(self, client_id: str, now: float) -> bool:\n        cutoff = now - self.window_seconds\n        timestamps = self.requests.get(client_id, [])\n        # BUG 1: Uses >= cutoff, retaining timestamps that already expired at exact boundary.\n        active = [ts for ts in timestamps if ts >= cutoff]\n        # BUG 2: Uses > max_requests, allowing an extra burst request over the limit.\n        if len(active) > self.max_requests:\n            self.requests[client_id] = active\n            return False\n        active.append(now)\n        self.requests[client_id] = active\n        return True\n"
      },
      "tests/test_rate_limiter.py": {
        "language": "python",
        "content": "from src.rate_limiter import SlidingWindowLimiter\n\n\ndef test_limiter_enforces_exact_cap():\n    limiter = SlidingWindowLimiter(max_requests=3, window_seconds=10.0)\n    assert limiter.allow(\"client-a\", 1.0) is True\n    assert limiter.allow(\"client-a\", 2.0) is True\n    assert limiter.allow(\"client-a\", 3.0) is True\n    assert limiter.allow(\"client-a\", 4.0) is False\n"
      },
      "README.md": {
        "language": "markdown",
        "content": "# Incident Brief: API Rate Limiter Sliding-Window Bug\n\n- **Service:** `edge-rate-limiter`\n- **SLA:** 20 minutes\n- **Symptom:** Clients get `max_requests + 1` bursts and spurious `429` rejections at exact `window_seconds` reset boundaries.\n- **Channel:** `#incident-ratelimit`\n"
      }
    },
    "timeline_events": [
      {
        "id": "evt-rl-pager",
        "at_seconds": 0,
        "severity": "warning",
        "title": "API Gateway Alert: Quota Enforcement Drift",
        "detail": "Synthetic probe recorded 4 allowed requests on a 3 req/10s client limit."
      },
      {
        "id": "evt-rl-partner",
        "at_seconds": 120,
        "severity": "critical",
        "title": "Partner Integration Escalation",
        "detail": "Scheduled 10.0s polling job receives 429 Too Many Requests right after window boundary."
      },
      {
        "id": "evt-rl-lead",
        "at_seconds": 300,
        "severity": "warning",
        "title": "Platform Lead Check-in",
        "detail": "Confirm boundary eviction (>= vs >) and confirm blocked calls are not appended to active timestamps."
      }
    ]
  }'::jsonb,
  '[
    {
      "id": "rl-log-1",
      "timestamp": "2026-12-01T09:10:01Z",
      "level": "WARN",
      "service": "edge-rate-limiter",
      "message": "Quota overshoot client_id=client-a active_count=4 max_requests=3 window_seconds=10.0"
    },
    {
      "id": "rl-log-2",
      "timestamp": "2026-12-01T09:10:10Z",
      "level": "ERROR",
      "service": "api-gateway",
      "message": "Unexpected 429 client_id=client-a now=10.0 retained_expired_ts=0.0 cutoff=0.0"
    },
    {
      "id": "rl-log-3",
      "timestamp": "2026-12-01T09:10:12Z",
      "level": "INFO",
      "service": "client-isolation",
      "message": "Verified client_id=client-b unaffected while client_id=client-a throttled"
    }
  ]'::jsonb,
  1200,
  80.00,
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
  '22222222-2222-4222-8222-222222222206',
  'swe',
  'System Design Thinking',
  'Sliding-Window Rate Limiting',
  'Redis Glossary: Rate Limiting Patterns',
  'https://redis.io/glossary/rate-limiting/',
  'beginner',
  10,
  'Explains fixed-window vs sliding-window log rate limiting, boundary eviction, and per-client isolation.',
  'Prune timestamps where ts <= now - window_seconds before checking len(active) >= max_requests so limits never overshoot or leak across window edges.',
  '["Use strict > (now - window_seconds) when retaining active timestamps.", "Reject once len(active) >= max_requests without mutating quota history on denied calls.", "Partition windows cleanly by client key."]'::jsonb,
  true
)
on conflict (id) do nothing;
