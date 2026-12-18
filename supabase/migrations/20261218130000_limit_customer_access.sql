-- An employee sees a customer's details (phone, address, access notes) only while they have
-- an open task for that customer. Before this, a finished task kept the access forever.
-- The employee still sees the finished task itself, with its project and garden plan.
alter policy assigned_read on public.customers
  using ((select private.is_active_user()) and exists (
    select 1 from public.tasks t
    where t.customer_id = customers.id
      and t.assigned_to = (select auth.uid())
      and t.status in ('todo', 'in_progress')));
