-- WorkSim Schema Grants (Fix PostgREST role privileges on core tables)
-- RLS policies in 0001_initial_schema.sql still restrict `authenticated` rows;
-- `service_role` is used strictly server-side by the FastAPI Simulation Engine.

grant usage on schema public to authenticated, service_role;

grant select, insert, update, delete on
  public.profiles,
  public.scenarios,
  public.simulation_sessions,
  public.scorecards,
  public.learning_resources,
  public.user_skill_graph
to service_role;

grant select, insert, update on public.profiles to authenticated;
grant select on public.scenarios to authenticated;
grant select, insert, update on public.simulation_sessions to authenticated;
grant select on public.scorecards to authenticated;
grant select on public.learning_resources to authenticated;
grant select, insert, update on public.user_skill_graph to authenticated;
