alter table public.owners
  add column dog_id bigint
  references public.dogs (dog_id)
  on delete set null;

create index owners_dog_id_idx on public.owners (dog_id);

-- An owner row holds a single dog_id, so use each owner's first dog.
update public.owners o
set dog_id = (select min(d.dog_id) from public.dogs d where d.owner_id = o.owner_id);
