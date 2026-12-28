-- Chunk F2b: Dynamic Scenario Studio lifecycle, provenance, and mandatory audit gating

alter table public.scenarios
  add column if not exists status text not null default 'PUBLISHED'
    check (status in ('DRAFT', 'AUDITING', 'READY', 'PUBLISHED', 'REJECTED')),
  add column if not exists source text not null default 'curated'
    check (source in ('curated', 'ai_generated')),
  add column if not exists created_by uuid references public.profiles(id) on delete set null,
  add column if not exists tech_stack text not null default '',
  add column if not exists topic text not null default '',
  add column if not exists audit_report jsonb not null default '{}'::jsonb,
  add column if not exists verification_config jsonb not null default '{}'::jsonb;

create index if not exists idx_scenarios_status_track_created
  on public.scenarios (status, track, created_at);

create index if not exists idx_scenarios_created_by
  on public.scenarios (created_by, created_at desc);

drop policy if exists "scenarios_select_authenticated" on public.scenarios;
create policy "scenarios_select_published_or_own"
on public.scenarios
for select
to authenticated
using (status = 'PUBLISHED' or created_by = auth.uid());
