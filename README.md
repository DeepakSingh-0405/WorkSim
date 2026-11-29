# WorkSim

Workplace-readiness and career-simulation platform ("Practice work, not courses").

> **Core axiom:** AI proposes. The Simulation Engine validates. The application owns the truth.

## Repository Layout

- `apps/web` — Next.js 16 (App Router, React, **JavaScript only**, Tailwind CSS)
- `apps/backend` — Python 3.12 + FastAPI + Uvicorn + Pydantic + Supabase
- `supabase/migrations` — PostgreSQL + `pgvector` schema migrations
- `architecture.md`, `implementation.md`, `rules.md`, `memory.md` — Project specs and living state

## Local Development

### 1. Database (`supabase/migrations`)

Apply `supabase/migrations/0001_initial_schema.sql` to a dedicated Supabase project (via Supabase SQL Editor or Supabase CLI `supabase db push`), then copy your project URL and keys into `apps/backend/.env` and `apps/web/.env.local`.

### 2. Backend (`apps/backend`)

```bash
cd apps/backend
cp .env.example .env
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

Run backend tests:

```bash
cd apps/backend
.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider -v tests/
```

### 3. Frontend (`apps/web`)

```bash
cd apps/web
cp .env.example .env.local
npm install
npm run dev
```

Frontend runs at `http://localhost:3000` and connects to FastAPI via `NEXT_PUBLIC_API_URL` (default `http://localhost:8000`).
