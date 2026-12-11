create table public.dogs (
  dog_id bigint generated always as identity primary key,
  dog_name text not null,
  breed text,
  birth_date date check (birth_date <= current_date),
  owner_id bigint,
  dog_gender text check (dog_gender in ('male', 'female'))
);

comment on column public.dogs.owner_id is 'Owner identifier. No owners table yet, so no foreign key.';

-- Tables in the public schema are reachable through the Data API, so RLS must be on.
-- No policies yet: the API cannot read or write this table until policies are added.
alter table public.dogs enable row level security;

insert into public.dogs (dog_name, breed, birth_date, owner_id, dog_gender) values
  ('Rex',   'German Shepherd',  '2019-04-12', 1, 'male'),
  ('Luna',  'Labrador Retriever', '2021-08-03', 1, 'female'),
  ('Max',   'Golden Retriever', '2018-11-25', 2, 'male'),
  ('Bella', 'Border Collie',    '2022-02-14', 3, 'female'),
  ('Charlie', 'Beagle',         '2020-06-30', 3, 'male');
