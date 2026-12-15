-- Roles, grants and row level security (PRD section 3).

-- SECURITY DEFINER so the policies on profiles do not call themselves.
create function private.is_active_user() returns boolean
language sql stable security definer set search_path = ''
as $$ select exists (select 1 from public.profiles where id = auth.uid() and is_active) $$;

create function private.is_admin() returns boolean
language sql stable security definer set search_path = ''
as $$ select exists (select 1 from public.profiles where id = auth.uid() and is_active and role = 'admin') $$;

revoke all on all functions in schema private from public;
grant usage on schema private to authenticated, service_role;
grant execute on all functions in schema private to authenticated, service_role;

-- Start from nothing, then grant only what the API uses.
revoke all on public.profiles, public.customers, public.requests, public.price_items, public.garden_plans,
  public.quotes, public.quote_items, public.projects, public.maintenance_agreements, public.tasks
  from anon, authenticated;

grant select on public.profiles, public.customers, public.requests, public.price_items, public.garden_plans,
  public.quotes, public.quote_items, public.projects, public.maintenance_agreements, public.tasks
  to authenticated;
grant insert, update on public.customers, public.requests, public.price_items, public.tasks to authenticated;
grant insert (request_id, description, area_sqm) on public.garden_plans to authenticated;
grant update (description, area_sqm, status, approved_at, approval_method) on public.garden_plans to authenticated;
-- Quotes, projects and agreements are created only by the functions in the next migration.
grant update (status, approved_at, approval_method) on public.quotes to authenticated;
grant update (status, start_date, end_date) on public.projects to authenticated;
grant update (status, end_date) on public.maintenance_agreements to authenticated;
-- Profiles are written only by the backend's user management module.
grant select, insert, update on public.profiles to service_role;

alter table public.profiles enable row level security;
alter table public.customers enable row level security;
alter table public.requests enable row level security;
alter table public.price_items enable row level security;
alter table public.garden_plans enable row level security;
alter table public.quotes enable row level security;
alter table public.quote_items enable row level security;
alter table public.projects enable row level security;
alter table public.maintenance_agreements enable row level security;
alter table public.tasks enable row level security;

do $$
declare t text;
begin
  foreach t in array array['profiles', 'customers', 'requests', 'price_items', 'garden_plans', 'quotes',
                           'quote_items', 'projects', 'maintenance_agreements', 'tasks'] loop
    execute format('create policy admin_all on public.%I for all to authenticated
                    using ((select private.is_admin())) with check ((select private.is_admin()))', t);
  end loop;
end $$;

create policy own_profile on public.profiles for select to authenticated
  using (id = (select auth.uid()) and (select private.is_active_user()));

create policy assigned_read on public.tasks for select to authenticated
  using (assigned_to = (select auth.uid()) and (select private.is_active_user()));

-- Which columns an employee may change is enforced by the guard_task trigger.
create policy assigned_update on public.tasks for update to authenticated
  using (assigned_to = (select auth.uid()) and (select private.is_active_user()))
  with check (assigned_to = (select auth.uid()) and (select private.is_active_user()));

create policy assigned_read on public.customers for select to authenticated
  using ((select private.is_active_user()) and exists (
    select 1 from public.tasks t where t.customer_id = customers.id and t.assigned_to = (select auth.uid())));

create policy assigned_read on public.projects for select to authenticated
  using ((select private.is_active_user()) and exists (
    select 1 from public.tasks t where t.project_id = projects.id and t.assigned_to = (select auth.uid())));

create policy assigned_read on public.garden_plans for select to authenticated
  using ((select private.is_active_user()) and exists (
    select 1 from public.projects p join public.tasks t on t.project_id = p.id
    where p.garden_plan_id = garden_plans.id and t.assigned_to = (select auth.uid())));
