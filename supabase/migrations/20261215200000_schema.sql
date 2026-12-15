-- Core schema. Requirement ids (BR-x, FR-x) refer to docs/PRD.md.
-- Every amount of money lives in requests, price_items, quotes, quote_items or
-- maintenance_agreements: tables that employees cannot read at all.

create schema private;

create function private.today() returns date
language sql stable set search_path = ''
as $$ select (now() at time zone 'Asia/Jerusalem')::date $$;

create function private.set_updated_at() returns trigger
language plpgsql set search_path = ''
as $$ begin new.updated_at := now(); return new; end $$;

create table public.profiles (
  id uuid primary key references auth.users (id),
  full_name text not null check (btrim(full_name) <> ''),
  role text not null default 'employee' check (role in ('admin', 'employee')),
  is_active boolean not null default true,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table public.customers (
  id uuid primary key default gen_random_uuid(),
  full_name text not null check (btrim(full_name) <> ''),
  phone text not null check (btrim(phone) <> ''),
  email text,
  address text not null check (btrim(address) <> ''),
  access_notes text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
comment on column public.customers.access_notes is 'Visible to employees. Never write amounts here (BR-10).';

create table public.requests (
  id uuid primary key default gen_random_uuid(),
  customer_id uuid not null references public.customers (id),
  type text not null check (type in ('setup', 'maintenance')),
  source text not null check (source in ('phone', 'telegram', 'email', 'other')),
  description text not null check (btrim(description) <> ''),
  area_sqm numeric(10, 2) check (area_sqm > 0),
  size_category text generated always as (
    case when area_sqm <= 20 then 'small'
         when area_sqm <= 50 then 'medium'
         when area_sqm > 50 then 'large' end
  ) stored,
  budget_ils numeric(10, 2) check (budget_ils >= 0),
  status text not null default 'new' check (status in ('new', 'in_progress', 'won', 'lost')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint setup_requires_area check (type <> 'setup' or area_sqm is not null)
);
create index on public.requests (customer_id);
create index on public.requests (status, created_at);

create table public.price_items (
  id uuid primary key default gen_random_uuid(),
  category text not null check (category in ('plants', 'pots', 'rockery', 'paving', 'irrigation', 'lawn')),
  name text not null check (btrim(name) <> ''),
  unit text not null check (unit in ('unit', 'sqm', 'meter')),
  unit_price numeric(10, 2) not null check (unit_price >= 0),
  is_active boolean not null default true,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (category, name)
);

create table public.garden_plans (
  id uuid primary key default gen_random_uuid(),
  request_id uuid not null references public.requests (id),
  version integer not null,
  description text not null check (btrim(description) <> ''),
  area_sqm numeric(10, 2) not null check (area_sqm > 0),
  status text not null default 'draft' check (status in ('draft', 'sent', 'approved', 'rejected')),
  approved_at date,
  approval_method text check (approval_method in ('phone', 'message', 'email', 'meeting')),
  approval_recorded_by uuid references public.profiles (id),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (request_id, version),
  constraint plan_approval_documented check (
    num_nonnulls(approved_at, approval_method, approval_recorded_by)
      = case when status = 'approved' then 3 else 0 end)
);
comment on column public.garden_plans.description is 'Visible to employees. Never write amounts here (BR-10).';

create table public.quotes (
  id uuid primary key default gen_random_uuid(),
  request_id uuid not null references public.requests (id),
  garden_plan_id uuid references public.garden_plans (id),
  type text not null check (type in ('setup', 'maintenance')),
  version integer not null,
  status text not null default 'draft' check (status in ('draft', 'sent', 'approved', 'rejected')),
  monthly_price numeric(10, 2) check (monthly_price >= 0),
  visits_per_month integer check (visits_per_month between 1 and 31),
  subtotal numeric(10, 2) not null check (subtotal >= 0),
  discount_pct numeric(5, 2) not null default 0 check (discount_pct between 0 and 100),
  discount_amount numeric(10, 2) not null,
  vat_rate numeric(5, 2) not null default 18 check (vat_rate between 0 and 100),
  vat_amount numeric(10, 2) not null,
  total numeric(10, 2) not null,
  approved_at date,
  approval_method text check (approval_method in ('phone', 'message', 'email', 'meeting')),
  approval_recorded_by uuid references public.profiles (id),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (request_id, version),
  constraint quote_shape check (
    (type = 'setup' and garden_plan_id is not null and monthly_price is null and visits_per_month is null)
    or (type = 'maintenance' and garden_plan_id is null and monthly_price is not null and visits_per_month is not null)),
  constraint quote_approval_documented check (
    num_nonnulls(approved_at, approval_method, approval_recorded_by)
      = case when status = 'approved' then 3 else 0 end)
);
create index on public.quotes (garden_plan_id);

create table public.quote_items (
  id uuid primary key default gen_random_uuid(),
  quote_id uuid not null references public.quotes (id) on delete cascade,
  price_item_id uuid not null references public.price_items (id),
  position integer not null,
  name text not null,
  unit text not null,
  quantity numeric(10, 2) not null check (quantity > 0),
  unit_price numeric(10, 2) not null check (unit_price >= 0),
  line_total numeric(10, 2) not null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (quote_id, position)
);
create index on public.quote_items (price_item_id);

create table public.projects (
  id uuid primary key default gen_random_uuid(),
  customer_id uuid not null references public.customers (id),
  quote_id uuid not null unique references public.quotes (id),            -- BR-8
  garden_plan_id uuid not null unique references public.garden_plans (id),
  status text not null default 'planned' check (status in ('planned', 'active', 'completed', 'cancelled')),
  start_date date,
  end_date date,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint project_dates check (end_date >= start_date)
);
create index on public.projects (customer_id);

create table public.maintenance_agreements (
  id uuid primary key default gen_random_uuid(),
  customer_id uuid not null references public.customers (id),
  quote_id uuid not null unique references public.quotes (id),            -- BR-8
  monthly_price numeric(10, 2) not null check (monthly_price >= 0),
  visits_per_month integer not null check (visits_per_month between 1 and 31),
  start_date date not null,
  end_date date,
  status text not null default 'active' check (status in ('active', 'paused', 'ended')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint agreement_dates check (end_date >= start_date),
  constraint ended_has_date check (status <> 'ended' or end_date is not null)
);
comment on column public.maintenance_agreements.monthly_price is 'After discount, before VAT.';
create index on public.maintenance_agreements (customer_id);

create table public.tasks (
  id uuid primary key default gen_random_uuid(),
  customer_id uuid not null references public.customers (id),
  project_id uuid references public.projects (id),
  agreement_id uuid references public.maintenance_agreements (id),
  title text not null check (btrim(title) <> ''),
  instructions text,
  assigned_to uuid references public.profiles (id),
  due_date date,
  status text not null default 'todo' check (status in ('todo', 'in_progress', 'done', 'cancelled')),
  employee_note text,
  sort_order integer not null default 0,
  period date check (period = date_trunc('month', period)::date),
  visit_no integer check (visit_no >= 1),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint one_parent check (num_nonnulls(project_id, agreement_id) = 1),
  constraint visit_fields check (num_nonnulls(period, visit_no) in (0, 2)),
  constraint visits_belong_to_agreement check (period is null or agreement_id is not null),
  unique (agreement_id, period, visit_no)                                 -- BR-9
);
comment on column public.tasks.instructions is 'Visible to employees. Never write amounts here (BR-10).';
create index on public.tasks (assigned_to, due_date);
create index on public.tasks (project_id);
create index on public.tasks (customer_id);

do $$
declare t text;
begin
  foreach t in array array['profiles', 'customers', 'requests', 'price_items', 'garden_plans', 'quotes',
                           'quote_items', 'projects', 'maintenance_agreements', 'tasks'] loop
    execute format('create trigger set_updated_at before update on public.%I
                    for each row execute function private.set_updated_at()', t);
  end loop;
end $$;
