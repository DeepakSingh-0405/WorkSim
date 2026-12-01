-- Chunk C5: Seed canonical SWE Learning Hub resources mapped to the 5 SWE rubric dimensions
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
    '22222222-2222-4222-8222-222222222201',
    'swe',
    'Root Cause Debugging',
    'Distributed Tracing & Observability',
    'OpenTelemetry Observability Primer',
    'https://opentelemetry.io/docs/concepts/observability-primer/',
    'beginner',
    12,
    'Explains how logs, metrics, and distributed traces isolate production failures across retries and async workers.',
    'Correlating request IDs and idempotency keys across service boundaries turns noisy symptoms into deterministic root causes.',
    '["Correlate logs across gateway and worker boundaries using request/idempotency IDs.", "Distinguish upstream timeouts from downstream duplicate execution.", "Verify hypothesis against log timestamps before patching."]'::jsonb,
    true
  ),
  (
    '22222222-2222-4222-8222-222222222202',
    'swe',
    'Code Quality & Testing',
    'Deterministic Unit Testing & Fakes',
    'Python unittest Framework Documentation',
    'https://docs.python.org/3/library/unittest.html',
    'beginner',
    15,
    'Covers isolated unit tests, test doubles/fakes for external payment gateways, and repeatable regression assertions.',
    'Use lightweight fake gateways to verify call counts and idempotent return values without touching live payment networks.',
    '["Assert side-effect counts (e.g. gateway.calls == 1) on retry paths.", "Keep unit tests deterministic with in-memory fakes.", "Validate both normal and duplicate-key edge cases."]'::jsonb,
    true
  ),
  (
    '22222222-2222-4222-8222-222222222203',
    'swe',
    'System Design Thinking',
    'Idempotency & Safe Retries',
    'Stripe API: Idempotent Requests',
    'https://docs.stripe.com/api/idempotent_requests',
    'intermediate',
    10,
    'Details how idempotency keys prevent duplicate charges during network timeouts and client retries by returning cached outcomes.',
    'Checking and persisting the idempotency key before invoking an external charge guarantees at-most-once billing per key.',
    '["Check processed idempotency keys before calling external side-effecting APIs.", "Return the original ChargeResult when a duplicate key is replayed.", "Scope idempotency storage cleanly to avoid leaking across distinct keys."]'::jsonb,
    true
  ),
  (
    '22222222-2222-4222-8222-222222222204',
    'swe',
    'Stakeholder Communication',
    'Incident Status Updates',
    'Atlassian Incident Communication Handbook',
    'https://www.atlassian.com/incident-management/incident-communication',
    'beginner',
    10,
    'Practical structure for concise stakeholder updates covering impact, root cause, mitigation status, and next ETA.',
    'Effective incident updates state what broke, customer blast radius, current mitigation, and when the next update will arrive.',
    '["Share impact and root cause early without waiting for full resolution.", "Give concrete mitigation steps and replay safety guidance.", "Keep updates factual and concise in the incident channel."]'::jsonb,
    true
  ),
  (
    '22222222-2222-4222-8222-222222222205',
    'swe',
    'Incident Prioritization',
    'SLA Triage & Incident Command',
    'Google SRE Book: Managing Incidents',
    'https://sre.google/sre-book/managing-incidents/',
    'intermediate',
    14,
    'Covers prioritizing customer-facing revenue impact, limiting error-budget burn, and separating triage from long-term fixes.',
    'Prioritize stopping active customer harm and duplicate billing burn before refactoring unrelated components.',
    '["Triage highest-severity log errors first to cut burn rate quickly.", "Validate containment before closing the incident.", "Track SLA remaining as an explicit operational constraint."]'::jsonb,
    true
  )
on conflict (track, source_url) do nothing;
