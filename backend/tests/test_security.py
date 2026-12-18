"""Security checks on the live database: RLS, policies, grants and functions.

They look at everything that exists, not at a fixed list, so a new table or function that
was left open fails here. Every test runs in a transaction that is rolled back.
"""

import json
import os
import uuid
from pathlib import Path

import httpx
import psycopg
import pytest
from dotenv import load_dotenv

from app.core import PUBLIC_HEADERS, settings

load_dotenv(Path(__file__).resolve().parents[1] / ".env")
MONEY_TABLES = {"requests", "price_items", "quotes", "quote_items", "maintenance_agreements"}


@pytest.fixture(scope="module")
def connection():
    with psycopg.connect(os.environ["DATABASE_URL"]) as db:
        yield db


@pytest.fixture
def db(connection):
    with connection.transaction(force_rollback=True):
        yield connection


def public_tables(db):
    return [r[0] for r in db.execute("select relname from pg_class where relnamespace = 'public'::regnamespace "
                                     "and relkind in ('r', 'p') order by 1")]


def sign_in(db, user_id):
    """Continue as the role and user id that the Supabase API would use."""
    db.execute("select set_config('request.jwt.claims', %s, true)",
               (json.dumps({"sub": str(user_id), "role": "authenticated"}),))
    db.execute("set local role authenticated")


def add_employee(db, active=True):
    user_id = uuid.uuid4()
    db.execute("insert into auth.users (id) values (%s)", (user_id,))
    db.execute("insert into profiles (id, full_name, role, is_active) values (%s, 'בדיקה', 'employee', %s)",
               (user_id, active))
    return user_id


def visible_rows(db, table):
    return db.execute(f'select count(*) from public."{table}"').fetchone()[0]


def test_every_table_has_rls_and_a_policy(db):
    rows = db.execute("select c.relname, c.relrowsecurity, exists (select 1 from pg_policy p where p.polrelid = c.oid) "
                      "from pg_class c where c.relnamespace = 'public'::regnamespace and c.relkind in ('r', 'p')")
    assert [r for r in rows if not (r[1] and r[2])] == []


def test_policies_are_only_for_signed_in_users_and_never_open(db):
    rows = db.execute("select tablename, policyname, roles::text[], qual, with_check from pg_policies "
                      "where schemaname = 'public'").fetchall()
    assert rows
    assert [r for r in rows if r[2] != ["authenticated"] or "true" in (r[3], r[4])] == []


def test_anonymous_has_no_privilege_on_any_table(db):
    for table in public_tables(db):
        for privilege in ("select", "insert", "update", "delete", "truncate"):
            allowed = db.execute("select has_table_privilege('anon', %s, %s)",
                                 (f'public."{table}"', privilege)).fetchone()[0]
            assert not allowed, (table, privilege)


def test_signed_in_users_cannot_delete_or_truncate(db):
    for table in public_tables(db):
        assert not db.execute("select has_table_privilege('authenticated', %s, 'delete, truncate')",
                              (f'public."{table}"',)).fetchone()[0], table


def test_views_do_not_bypass_rls(db):
    rows = db.execute("select relname, relkind::text, coalesce(reloptions::text, '') from pg_class "
                      "where relnamespace = 'public'::regnamespace and relkind in ('v', 'm')").fetchall()
    assert [r for r in rows if r[1] == "m" or "security_invoker=true" not in r[2]] == []


def test_anonymous_can_call_only_health(db):
    rows = db.execute("select proname from pg_proc where pronamespace = 'public'::regnamespace "
                      "and prorettype not in ('trigger'::regtype, 'event_trigger'::regtype) "
                      "and has_function_privilege('anon', oid, 'execute')").fetchall()
    assert {r[0] for r in rows} == {"health"}


def test_privileged_functions_have_a_fixed_search_path(db):
    rows = db.execute("select proname, coalesce(proconfig::text, '') from pg_proc where prosecdef "
                      "and pronamespace in ('public'::regnamespace, 'private'::regnamespace)").fetchall()
    assert rows
    assert [r for r in rows if "search_path=" not in r[1]] == []


def test_user_without_a_profile_sees_nothing(db):
    tables = public_tables(db)
    sign_in(db, uuid.uuid4())
    assert {t: visible_rows(db, t) for t in tables} == {t: 0 for t in tables}


def test_inactive_employee_sees_nothing(db):
    tables, employee = public_tables(db), add_employee(db, active=False)
    sign_in(db, employee)
    assert {t: visible_rows(db, t) for t in tables} == {t: 0 for t in tables}


def test_employee_without_tasks_sees_only_own_profile(db):
    tables, employee = public_tables(db), add_employee(db)
    assert MONEY_TABLES <= set(tables)
    assert visible_rows(db, "price_items") > 0  # otherwise seeing 0 rows below proves nothing
    sign_in(db, employee)
    assert {t: visible_rows(db, t) for t in tables} == {t: int(t == "profiles") for t in tables}


@pytest.mark.parametrize("sql", [
    "insert into customers (full_name, phone, address) values ('x', '1', 'x')",
    "insert into price_items (category, name, unit, unit_price) values ('lawn', 'x', 'sqm', 1)",
    "insert into quotes (version) values (1)",
    "update profiles set role = 'admin'",
    "delete from customers",
    "select save_quote(null, gen_random_uuid(), '{}')",
    "select open_project(gen_random_uuid())",
    "select open_agreement(gen_random_uuid(), '2099-01-01')",
    "select generate_visits('2099-01-01')",
])
def test_employee_cannot_write_or_run_admin_functions(db, sql):
    sign_in(db, add_employee(db))
    with pytest.raises(psycopg.Error) as error, db.transaction():
        db.execute(sql)
    assert error.value.sqlstate in ("42501", "PT403")


def test_public_signup_is_disabled():
    """Accounts are created only by the admin. Dashboard > Authentication > Sign In / Providers."""
    response = httpx.get(f"{settings.supabase_url}/auth/v1/settings", headers=PUBLIC_HEADERS)
    assert response.status_code == 200
    assert response.json()["disable_signup"] is True
