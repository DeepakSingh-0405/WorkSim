-- Durable LangGraph PostgreSQL checkpoint storage (Chunk F2)
-- Server-side only: accessed exclusively via backend service_role.

create table if not exists public.workflow_checkpoints (
  thread_id text not null,
  checkpoint_ns text not null default '',
  checkpoint_id text not null,
  parent_checkpoint_id text,
  checkpoint_type text not null,
  checkpoint_b64 text not null,
  metadata_type text not null,
  metadata_b64 text not null,
  created_at timestamptz not null default now(),
  primary key (thread_id, checkpoint_ns, checkpoint_id)
);

create index if not exists idx_workflow_checkpoints_thread_ns_id
  on public.workflow_checkpoints (thread_id, checkpoint_ns, checkpoint_id desc);

create table if not exists public.workflow_checkpoint_blobs (
  thread_id text not null,
  checkpoint_ns text not null default '',
  channel text not null,
  version text not null,
  value_type text not null,
  value_b64 text not null,
  created_at timestamptz not null default now(),
  primary key (thread_id, checkpoint_ns, channel, version)
);

create table if not exists public.workflow_checkpoint_writes (
  thread_id text not null,
  checkpoint_ns text not null default '',
  checkpoint_id text not null,
  task_id text not null,
  write_idx integer not null,
  channel text not null,
  task_path text not null default '',
  value_type text not null,
  value_b64 text not null,
  created_at timestamptz not null default now(),
  primary key (thread_id, checkpoint_ns, checkpoint_id, task_id, write_idx)
);

create index if not exists idx_workflow_checkpoint_writes_lookup
  on public.workflow_checkpoint_writes (thread_id, checkpoint_ns, checkpoint_id);

alter table public.workflow_checkpoints enable row level security;
alter table public.workflow_checkpoint_blobs enable row level security;
alter table public.workflow_checkpoint_writes enable row level security;

revoke all on
  public.workflow_checkpoints,
  public.workflow_checkpoint_blobs,
  public.workflow_checkpoint_writes
from anon, authenticated;

grant select, insert, update, delete on
  public.workflow_checkpoints,
  public.workflow_checkpoint_blobs,
  public.workflow_checkpoint_writes
to service_role;
