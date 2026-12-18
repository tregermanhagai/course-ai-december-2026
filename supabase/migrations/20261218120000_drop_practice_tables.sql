-- Remove the practice tables from the first three migrations. Nothing in the app uses them.
-- dogs.owner_id references owners and owners.dog_id references dogs, so neither table can be
-- dropped on its own. Dropping both in one statement removes the two foreign keys with them,
-- without CASCADE: if anything else depends on these tables, the migration fails instead of
-- silently dropping it. Their indexes and identity sequences are dropped with the tables.
drop table if exists public.owners, public.dogs;
