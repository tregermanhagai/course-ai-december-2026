"""Apply new files from supabase/migrations, all in one transaction. Uses DATABASE_URL from .env."""

import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / "backend" / ".env")

with psycopg.connect(os.environ["DATABASE_URL"]) as db:
    db.execute("create schema if not exists supabase_migrations")
    db.execute("create table if not exists supabase_migrations.schema_migrations "
               "(version text primary key, statements text[], name text)")
    done = {row[0] for row in db.execute("select version from supabase_migrations.schema_migrations")}
    for file in sorted((ROOT / "supabase" / "migrations").glob("*.sql")):
        version, name = file.stem.split("_", 1)
        if version in done:
            continue
        sql = file.read_text(encoding="utf-8")
        db.execute(sql)
        db.execute("insert into supabase_migrations.schema_migrations (version, name, statements) values (%s, %s, %s)",
                   (version, name, [sql]))
        print("applied", file.name)
    db.execute("notify pgrst, 'reload schema'")
