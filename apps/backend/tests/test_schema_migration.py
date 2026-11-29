from pathlib import Path

MIGRATION_PATH = Path(__file__).resolve().parents[3] / "supabase" / "migrations" / "0001_initial_schema.sql"


def test_initial_migration_defines_all_core_tables_and_constraints() -> None:
    sql = MIGRATION_PATH.read_text(encoding="utf-8")

    for table in (
        "public.profiles",
        "public.scenarios",
        "public.simulation_sessions",
        "public.scorecards",
        "public.learning_resources",
        "public.user_skill_graph",
    ):
        assert f"create table if not exists {table}" in sql

    assert "vector(384)" in sql
    assert "unique (user_id, track)" in sql
    assert "session_id uuid not null unique" in sql
    assert "('ACTIVE', 'SUBMITTED', 'EVALUATED', 'FAILED')" in sql
    assert "('swe', 'ml', 'pm', 'sales', 'devops', 'fde')" in sql
