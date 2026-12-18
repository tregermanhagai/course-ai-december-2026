-- Only an admin may reopen a finished task. Access to customer details depends on having an open
-- task, so an employee who could reopen their own task could give that access back to themselves.
-- The rest of the function is unchanged from 20261215200200_business_rules.sql.
create or replace function private.guard_task() returns trigger
language plpgsql set search_path = ''
as $$
declare
  editable constant text[] := array['status', 'employee_note', 'updated_at'];
begin
  if current_user = 'authenticated' and not private.is_admin() then
    if (to_jsonb(new) - editable) <> (to_jsonb(old) - editable) then
      perform private.fail('403', 'עובד רשאי לעדכן רק סטטוס והערת ביצוע');
    end if;
    if new.status <> old.status and (new.status = 'cancelled' or old.status in ('done', 'cancelled')) then
      perform private.fail('403', 'רק מנהל רשאי לבטל משימה או לפתוח מחדש משימה שהסתיימה או בוטלה');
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
