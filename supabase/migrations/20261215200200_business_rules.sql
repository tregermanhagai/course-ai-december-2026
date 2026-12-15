-- Business rules. SQLSTATE 'PTxyz' makes PostgREST answer with HTTP status xyz.

create function private.fail(p_status text, p_message text) returns void
language plpgsql set search_path = ''
as $$ begin raise exception using errcode = 'PT' || p_status, message = p_message; end $$;

-- ---------- Triggers ----------

create function private.guard_request() returns trigger
language plpgsql set search_path = ''
as $$
begin
  if current_user <> 'authenticated' then return new; end if;   -- our own functions
  if tg_op = 'INSERT' then
    new.status := 'new';
    return new;
  end if;
  if old.status = 'won' then
    perform private.fail('409', 'הבקשה כבר הפכה לעבודה ואי אפשר לשנות אותה');
  end if;
  if new.status = 'won' and old.status <> 'won' then
    perform private.fail('409', 'בקשה נסגרת בהצלחה רק בפתיחת פרויקט או הסכם');
  end if;
  if (new.type, new.customer_id) is distinct from (old.type, old.customer_id) and (
      exists (select 1 from public.garden_plans where request_id = old.id)
      or exists (select 1 from public.quotes where request_id = old.id)) then
    perform private.fail('409', 'אי אפשר לשנות לקוח או סוג אחרי שנוצרה תוכנית או הצעה');
  end if;
  return new;
end $$;
create trigger guard_request before insert or update on public.requests
  for each row execute function private.guard_request();

-- Draft -> sent -> approved / rejected. Content is locked once sent (BR-2, BR-4).
create function private.guard_document() returns trigger
language plpgsql set search_path = ''
as $$
declare
  workflow constant text[] := array['status', 'approved_at', 'approval_method', 'approval_recorded_by', 'updated_at'];
begin
  if old.status <> 'draft' and (to_jsonb(new) - workflow) <> (to_jsonb(old) - workflow) then
    perform private.fail('409', 'המסמך כבר נשלח ללקוח. יש ליצור גרסה חדשה');
  end if;
  if new.status <> old.status and not (
      (old.status = 'draft' and new.status = 'sent')
      or (old.status = 'sent' and new.status in ('approved', 'rejected'))) then
    perform private.fail('409', format('אי אפשר לעבור מסטטוס %s לסטטוס %s', old.status, new.status));
  end if;
  if new.status = 'approved' and old.status <> 'approved' then
    if new.approved_at is null or new.approval_method is null then
      perform private.fail('422', 'אישור לקוח דורש תאריך ואמצעי');
    end if;
    if new.approved_at > private.today() then
      perform private.fail('422', 'תאריך האישור לא יכול להיות בעתיד');
    end if;
    new.approval_recorded_by := auth.uid();
  elsif (new.approved_at, new.approval_method, new.approval_recorded_by)
        is distinct from (old.approved_at, old.approval_method, old.approval_recorded_by) then
    perform private.fail('409', 'אי אפשר לשנות אישור שכבר תועד');
  end if;
  return new;
end $$;
create trigger guard_document before update on public.garden_plans
  for each row execute function private.guard_document();
create trigger guard_document before update on public.quotes
  for each row execute function private.guard_document();

-- Locks the request, so two versions cannot be numbered at the same time.
create function private.open_request_for_edit(p_request_id uuid) returns public.requests
language plpgsql security definer set search_path = ''
as $$
declare r public.requests;
begin
  if not private.is_admin() then perform private.fail('403', 'הפעולה מותרת למנהל בלבד'); end if;
  select * into r from public.requests where id = p_request_id for update;
  if not found then perform private.fail('404', 'הבקשה לא נמצאה'); end if;
  if r.status in ('won', 'lost') then perform private.fail('409', 'הבקשה כבר סגורה'); end if;
  update public.requests set status = 'in_progress' where id = r.id and status = 'new';
  return r;
end $$;

create function private.number_plan() returns trigger
language plpgsql set search_path = ''
as $$
declare r public.requests;
begin
  r := private.open_request_for_edit(new.request_id);
  if r.type <> 'setup' then perform private.fail('409', 'תוכנית גינון שייכת רק לבקשת הקמה'); end if;
  select coalesce(max(version), 0) + 1 into new.version from public.garden_plans where request_id = new.request_id;
  return new;
end $$;
create trigger number_plan before insert on public.garden_plans
  for each row execute function private.number_plan();

create function private.guard_project() returns trigger
language plpgsql set search_path = ''
as $$
begin
  if new.status <> old.status and (old.status in ('completed', 'cancelled')
      or (old.status = 'active' and new.status = 'planned')
      or (old.status = 'planned' and new.status = 'completed')) then
    perform private.fail('409', format('אי אפשר לעבור מסטטוס %s לסטטוס %s', old.status, new.status));
  end if;
  return new;
end $$;
create trigger guard_project before update on public.projects
  for each row execute function private.guard_project();

create function private.guard_agreement() returns trigger
language plpgsql set search_path = ''
as $$
begin
  if old.status = 'ended' then perform private.fail('409', 'ההסכם הסתיים ואי אפשר לשנות אותו'); end if;
  if new.status = 'ended' and new.end_date is null then
    new.end_date := greatest(private.today(), new.start_date);
  end if;
  return new;
end $$;
create trigger guard_agreement before update on public.maintenance_agreements
  for each row execute function private.guard_agreement();

create function private.guard_task() returns trigger
language plpgsql set search_path = ''
as $$
declare
  editable constant text[] := array['status', 'employee_note', 'updated_at'];
begin
  if current_user = 'authenticated' and not private.is_admin() then
    if (to_jsonb(new) - editable) <> (to_jsonb(old) - editable) then
      perform private.fail('403', 'עובד רשאי לעדכן רק סטטוס והערת ביצוע');
    end if;
    if new.status <> old.status and 'cancelled' in (new.status, old.status) then
      perform private.fail('403', 'רק מנהל רשאי לבטל משימה או להחזיר משימה שבוטלה');
    end if;
    return new;
  end if;

  if tg_op = 'UPDATE' and (new.project_id, new.agreement_id, new.period, new.visit_no)
      is distinct from (old.project_id, old.agreement_id, old.period, old.visit_no) then
    perform private.fail('409', 'אי אפשר להעביר משימה לעבודה אחרת');
  end if;
  -- The customer always comes from the parent, never from the caller.
  new.customer_id := coalesce(
    (select customer_id from public.projects where id = new.project_id),
    (select customer_id from public.maintenance_agreements where id = new.agreement_id));
  if new.customer_id is null then
    perform private.fail('404', 'הפרויקט או ההסכם לא נמצאו');
  end if;
  if new.assigned_to is not null and (tg_op = 'INSERT' or new.assigned_to is distinct from old.assigned_to)
      and not exists (select 1 from public.profiles where id = new.assigned_to and is_active) then
    perform private.fail('409', 'אפשר לשבץ רק משתמש פעיל');
  end if;
  return new;
end $$;
create trigger guard_task before insert or update on public.tasks
  for each row execute function private.guard_task();

-- ---------- Functions called by the API ----------

create function public.health() returns boolean
language sql stable set search_path = '' as $$ select true $$;

create function public.me() returns setof public.profiles
language sql stable set search_path = ''
as $$ select * from public.profiles where id = auth.uid() $$;

-- Creates a quote version (p_quote_id null) or rewrites a draft. Calculation: PRD 5.3.
create function public.save_quote(p_quote_id uuid, p_request_id uuid, p_data jsonb) returns uuid
language plpgsql security definer set search_path = ''
as $$
declare
  q public.quotes;
  r public.requests;
  item record;
  catalog public.price_items;
  v_price numeric(10, 2);
  v_net numeric(10, 2);
begin
  if not private.is_admin() then perform private.fail('403', 'הפעולה מותרת למנהל בלבד'); end if;

  if p_quote_id is not null then
    select * into q from public.quotes where id = p_quote_id;
    if not found then perform private.fail('404', 'ההצעה לא נמצאה'); end if;
    r := private.open_request_for_edit(q.request_id);
    select * into q from public.quotes where id = p_quote_id for update;
    if q.status <> 'draft' then
      perform private.fail('409', 'ההצעה כבר נשלחה ללקוח. יש ליצור גרסה חדשה');
    end if;
    delete from public.quote_items where quote_id = q.id;
  else
    r := private.open_request_for_edit(p_request_id);
    q.id := gen_random_uuid();
    q.request_id := r.id;
    q.type := r.type;
    select coalesce(max(version), 0) + 1 into q.version from public.quotes where request_id = r.id;
  end if;

  q.discount_pct := coalesce((p_data ->> 'discount_pct')::numeric, 0);
  q.vat_rate := coalesce((p_data ->> 'vat_rate')::numeric, 18);

  if r.type = 'setup' then
    q.garden_plan_id := (p_data ->> 'garden_plan_id')::uuid;
    if not exists (
        select 1 from public.garden_plans p
        where p.id = q.garden_plan_id and p.request_id = r.id and p.status <> 'rejected'
          and p.version = (select max(version) from public.garden_plans where request_id = r.id)) then
      perform private.fail('409', 'הצעת הקמה דורשת את הגרסה האחרונה של תוכנית הגינון, שלא נדחתה');
    end if;
    if coalesce(jsonb_array_length(p_data -> 'items'), 0) = 0 then
      perform private.fail('422', 'הצעת הקמה דורשת לפחות סעיף אחד');
    end if;
    select sum(round(round((i ->> 'quantity')::numeric, 2)
               * round(coalesce((i ->> 'unit_price')::numeric, c.unit_price), 2), 2))
      into q.subtotal
      from jsonb_array_elements(p_data -> 'items') i
      left join public.price_items c on c.id = (i ->> 'price_item_id')::uuid;
  else
    q.monthly_price := (p_data ->> 'monthly_price')::numeric;
    q.visits_per_month := (p_data ->> 'visits_per_month')::integer;
    if q.monthly_price is null or q.visits_per_month is null then
      perform private.fail('422', 'הצעת תחזוקה דורשת מחיר חודשי ומספר ביקורים');
    end if;
    q.subtotal := q.monthly_price;
  end if;

  q.discount_amount := round(coalesce(q.subtotal, 0) * q.discount_pct / 100, 2);
  v_net := coalesce(q.subtotal, 0) - q.discount_amount;
  q.vat_amount := round(v_net * q.vat_rate / 100, 2);
  q.total := v_net + q.vat_amount;

  insert into public.quotes (id, request_id, garden_plan_id, type, version, monthly_price, visits_per_month,
                             subtotal, discount_pct, discount_amount, vat_rate, vat_amount, total)
  values (q.id, q.request_id, q.garden_plan_id, q.type, q.version, q.monthly_price, q.visits_per_month,
          coalesce(q.subtotal, 0), q.discount_pct, q.discount_amount, q.vat_rate, q.vat_amount, q.total)
  on conflict (id) do update set
    garden_plan_id = excluded.garden_plan_id, monthly_price = excluded.monthly_price,
    visits_per_month = excluded.visits_per_month, subtotal = excluded.subtotal,
    discount_pct = excluded.discount_pct, discount_amount = excluded.discount_amount,
    vat_rate = excluded.vat_rate, vat_amount = excluded.vat_amount, total = excluded.total;

  if r.type = 'setup' then
    for item in select value as v, ordinality as n
                from jsonb_array_elements(p_data -> 'items') with ordinality loop
      select * into catalog from public.price_items where id = (item.v ->> 'price_item_id')::uuid and is_active;
      if not found then perform private.fail('409', 'סעיף המחירון לא קיים או לא פעיל'); end if;
      v_price := coalesce((item.v ->> 'unit_price')::numeric, catalog.unit_price);
      insert into public.quote_items (quote_id, price_item_id, position, name, unit, quantity, unit_price, line_total)
      values (q.id, catalog.id, item.n, catalog.name, catalog.unit, (item.v ->> 'quantity')::numeric, v_price,
              round(round((item.v ->> 'quantity')::numeric, 2) * v_price, 2));
    end loop;
  end if;
  return q.id;
end $$;

-- Shared checks before a quote becomes work. Locks request, then quote.
create function private.approved_quote(p_quote_id uuid, p_type text) returns public.quotes
language plpgsql security definer set search_path = ''
as $$
declare q public.quotes;
begin
  if not private.is_admin() then perform private.fail('403', 'הפעולה מותרת למנהל בלבד'); end if;
  select * into q from public.quotes where id = p_quote_id;
  if not found then perform private.fail('404', 'ההצעה לא נמצאה'); end if;
  perform private.open_request_for_edit(q.request_id);
  select * into q from public.quotes where id = p_quote_id for update;
  if q.type <> p_type then perform private.fail('409', 'סוג ההצעה לא מתאים לפעולה'); end if;
  if q.status <> 'approved' then perform private.fail('409', 'הלקוח עוד לא אישר את התקציב'); end if;
  if q.version <> (select max(version) from public.quotes where request_id = q.request_id) then
    perform private.fail('409', 'קיימת גרסה חדשה יותר של ההצעה');
  end if;
  return q;
end $$;

create function public.open_project(p_quote_id uuid, p_start_date date default null) returns uuid
language plpgsql security definer set search_path = ''
as $$
declare
  q public.quotes;
  p public.garden_plans;
  v_customer uuid;
  v_project uuid;
begin
  q := private.approved_quote(p_quote_id, 'setup');
  select * into p from public.garden_plans where id = q.garden_plan_id for update;
  if p.status <> 'approved' then perform private.fail('409', 'הלקוח עוד לא אישר את תוכנית הגינון'); end if;
  if p.version <> (select max(version) from public.garden_plans where request_id = q.request_id) then
    perform private.fail('409', 'קיימת גרסה חדשה יותר של תוכנית הגינון');
  end if;
  update public.requests set status = 'won' where id = q.request_id returning customer_id into v_customer;
  insert into public.projects (customer_id, quote_id, garden_plan_id, start_date)
    values (v_customer, q.id, p.id, p_start_date) returning id into v_project;
  insert into public.tasks (customer_id, project_id, title, sort_order)
    select v_customer, v_project, t.title, t.n
    from unnest(array['הכנת השטח', 'השקיה', 'מסלעות וריצוף', 'שתילה ועציצים', 'בדיקה ומסירה'])
         with ordinality as t (title, n);
  return v_project;
end $$;

create function public.open_agreement(p_quote_id uuid, p_start_date date) returns uuid
language plpgsql security definer set search_path = ''
as $$
declare
  q public.quotes;
  v_customer uuid;
  v_agreement uuid;
begin
  q := private.approved_quote(p_quote_id, 'maintenance');
  update public.requests set status = 'won' where id = q.request_id returning customer_id into v_customer;
  insert into public.maintenance_agreements (customer_id, quote_id, monthly_price, visits_per_month, start_date)
    values (v_customer, q.id, q.subtotal - q.discount_amount, q.visits_per_month, p_start_date)
    returning id into v_agreement;
  return v_agreement;
end $$;

-- Visits are spread evenly over the month. Running again adds nothing (BR-9).
create function public.generate_visits(p_month date) returns integer
language plpgsql security definer set search_path = ''
as $$
declare
  v_from date := date_trunc('month', p_month)::date;
  v_to date := (date_trunc('month', p_month) + interval '1 month - 1 day')::date;
  v_count integer;
begin
  if not private.is_admin() then perform private.fail('403', 'הפעולה מותרת למנהל בלבד'); end if;
  insert into public.tasks (customer_id, agreement_id, title, instructions, due_date, period, visit_no, sort_order)
    select a.customer_id, a.id, format('ביקור תחזוקה %s מתוך %s', n, a.visits_per_month),
           'גיזום, ניכוש, דישון ובדיקת השקיה',
           least(greatest(v_from + (n - 1) * (v_to - v_from + 1) / a.visits_per_month, a.start_date),
                 coalesce(a.end_date, v_to)),
           v_from, n, n
    from public.maintenance_agreements a
    cross join lateral generate_series(1, a.visits_per_month) n
    where a.status = 'active' and a.start_date <= v_to and (a.end_date is null or a.end_date >= v_from)
  on conflict (agreement_id, period, visit_no) do nothing;
  get diagnostics v_count = row_count;
  return v_count;
end $$;

revoke all on function public.health(), public.me(), public.save_quote(uuid, uuid, jsonb),
  public.open_project(uuid, date), public.open_agreement(uuid, date), public.generate_visits(date)
  from public, anon, authenticated;
grant execute on function public.health() to anon, authenticated;
grant execute on function public.me(), public.save_quote(uuid, uuid, jsonb), public.open_project(uuid, date),
  public.open_agreement(uuid, date), public.generate_visits(date) to authenticated;

revoke all on all functions in schema private from public;
grant execute on all functions in schema private to authenticated, service_role;
