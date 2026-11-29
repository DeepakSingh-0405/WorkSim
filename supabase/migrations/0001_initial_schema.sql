-- WorkSim Initial Schema (Chunk A2)
-- Core axiom: AI proposes. The Simulation Engine validates. The application owns the truth.

create extension if not exists pgcrypto;
create extension if not exists vector;

-- 1. User profiles linked to Supabase Auth
create table if not exists public.profiles (
  id uuid primary key references auth.users(id) on delete cascade,
  email text not null,
  full_name text not null default '',
  selected_track text check (selected_track in ('swe', 'ml', 'pm', 'sales', 'devops', 'fde')),
  created_at timestamptz not null default timezone('utc', now()),
  updated_at timestamptz not null default timezone('utc', now())
);

-- 2. Track-specific scenario configurations
create table if not exists public.scenarios (
  id uuid primary key default gen_random_uuid(),
  track text not null check (track in ('swe', 'ml', 'pm', 'sales', 'devops', 'fde')),
  title text not null,
  difficulty text not null check (difficulty in ('beginner', 'intermediate', 'advanced')),
  summary text not null,
  initial_codebase jsonb not null default '{}'::jsonb,
  initial_logs jsonb not null default '[]'::jsonb,
  sla_seconds integer not null check (sla_seconds > 0),
  burn_rate_per_min numeric(10, 2) not null default 0 check (burn_rate_per_min >= 0),
  rubric_weights jsonb not null,
  created_at timestamptz not null default timezone('utc', now()),
  updated_at timestamptz not null default timezone('utc', now())
);

create index if not exists idx_scenarios_track on public.scenarios(track);

-- 3. Candidate simulation sessions (server-owned state machine)
create table if not exists public.simulation_sessions (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.profiles(id) on delete cascade,
  scenario_id uuid not null references public.scenarios(id) on delete restrict,
  status text not null default 'ACTIVE' check (status in ('ACTIVE', 'SUBMITTED', 'EVALUATED', 'FAILED')),
  current_state jsonb not null default '{}'::jsonb,
  started_at timestamptz not null default timezone('utc', now()),
  submitted_at timestamptz,
  evaluated_at timestamptz,
  flight_recorder_log jsonb not null default '[]'::jsonb,
  flight_recorder_hmac text,
  created_at timestamptz not null default timezone('utc', now()),
  updated_at timestamptz not null default timezone('utc', now())
);

create index if not exists idx_simulation_sessions_user_status
  on public.simulation_sessions(user_id, status);

-- 4. Evaluation scorecards (one per evaluated session)
create table if not exists public.scorecards (
  id uuid primary key default gen_random_uuid(),
  session_id uuid not null unique references public.simulation_sessions(id) on delete cascade,
  user_id uuid not null references public.profiles(id) on delete cascade,
  overall_score numeric(5, 2) not null check (overall_score >= 0 and overall_score <= 100),
  dimension_scores jsonb not null,
  qualitative_feedback text not null default '',
  remediation_resource_ids uuid[] not null default '{}'::uuid[],
  created_at timestamptz not null default timezone('utc', now())
);

create index if not exists idx_scorecards_user on public.scorecards(user_id);

-- 5. Curated and discovered Learning Hub resources (384-dim bge-small-en-v1.5 embeddings)
create table if not exists public.learning_resources (
  id uuid primary key default gen_random_uuid(),
  track text not null check (track in ('swe', 'ml', 'pm', 'sales', 'devops', 'fde')),
  dimension text not null,
  topic text not null,
  title text not null,
  source_url text not null,
  difficulty text not null default 'intermediate',
  estimated_reading_minutes integer not null default 10 check (estimated_reading_minutes > 0),
  summary text not null default '',
  snippet text not null default '',
  takeaways jsonb not null default '[]'::jsonb,
  embedding vector(384),
  is_canonical boolean not null default false,
  created_at timestamptz not null default timezone('utc', now()),
  unique (track, source_url)
);

create index if not exists idx_learning_resources_track_dimension
  on public.learning_resources(track, dimension);
-- Note: Add IVFFlat cosine index (vector_cosine_ops) after seeding resources and benchmarking list count.

-- 6. User skill graph per track
create table if not exists public.user_skill_graph (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.profiles(id) on delete cascade,
  track text not null check (track in ('swe', 'ml', 'pm', 'sales', 'devops', 'fde')),
  skill_scores jsonb not null default '{}'::jsonb,
  studied_resource_ids uuid[] not null default '{}'::uuid[],
  updated_at timestamptz not null default timezone('utc', now()),
  unique (user_id, track)
);

-- Shared updated_at trigger helper
create or replace function public.set_updated_at()
returns trigger
language plpgsql
as $$
begin
  new.updated_at = timezone('utc', now());
  return new;
end;
$$;

create or replace trigger trg_profiles_updated_at
  before update on public.profiles
  for each row execute function public.set_updated_at();

create or replace trigger trg_scenarios_updated_at
  before update on public.scenarios
  for each row execute function public.set_updated_at();

create or replace trigger trg_simulation_sessions_updated_at
  before update on public.simulation_sessions
  for each row execute function public.set_updated_at();

create or replace trigger trg_user_skill_graph_updated_at
  before update on public.user_skill_graph
  for each row execute function public.set_updated_at();

-- Auto-create profile row when a Supabase Auth user signs up
create or replace function public.handle_new_user()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
  insert into public.profiles (id, email, full_name)
  values (
    new.id,
    coalesce(new.email, ''),
    coalesce(new.raw_user_meta_data ->> 'full_name', '')
  )
  on conflict (id) do nothing;
  return new;
end;
$$;

create or replace trigger on_auth_user_created
  after insert on auth.users
  for each row execute function public.handle_new_user();

-- Row Level Security (RLS)
alter table public.profiles enable row level security;
alter table public.scenarios enable row level security;
alter table public.simulation_sessions enable row level security;
alter table public.scorecards enable row level security;
alter table public.learning_resources enable row level security;
alter table public.user_skill_graph enable row level security;

-- Profiles policies
create policy "profiles_select_own" on public.profiles
  for select using (auth.uid() = id);
create policy "profiles_insert_own" on public.profiles
  for insert with check (auth.uid() = id);
create policy "profiles_update_own" on public.profiles
  for update using (auth.uid() = id) with check (auth.uid() = id);

-- Scenarios policies (authenticated read)
create policy "scenarios_select_authenticated" on public.scenarios
  for select to authenticated using (true);

-- Simulation sessions policies
create policy "sessions_select_own" on public.simulation_sessions
  for select using (auth.uid() = user_id);
create policy "sessions_insert_own" on public.simulation_sessions
  for insert with check (auth.uid() = user_id);
create policy "sessions_update_own" on public.simulation_sessions
  for update using (auth.uid() = user_id) with check (auth.uid() = user_id);

-- Scorecards policies (server writes via service role; user reads own)
create policy "scorecards_select_own" on public.scorecards
  for select using (auth.uid() = user_id);

-- Learning resources policies (authenticated read)
create policy "learning_resources_select_authenticated" on public.learning_resources
  for select to authenticated using (true);

-- User skill graph policies
create policy "skill_graph_select_own" on public.user_skill_graph
  for select using (auth.uid() = user_id);
create policy "skill_graph_insert_own" on public.user_skill_graph
  for insert with check (auth.uid() = user_id);
create policy "skill_graph_update_own" on public.user_skill_graph
  for update using (auth.uid() = user_id) with check (auth.uid() = user_id);
