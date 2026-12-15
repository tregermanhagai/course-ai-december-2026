"""Checks on the database itself. Every test runs in a transaction that is rolled back."""

import os
from pathlib import Path

import psycopg
import pytest
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")
TABLES = {"profiles", "customers", "requests", "price_items", "garden_plans", "quotes", "quote_items", "projects",
          "maintenance_agreements", "tasks"}


@pytest.fixture(scope="module")
def connection():
    with psycopg.connect(os.environ["DATABASE_URL"]) as db:
        yield db


@pytest.fixture
def db(connection):
    with connection.transaction(force_rollback=True):
        yield connection


@pytest.fixture
def customer(db):
    return db.execute("insert into customers (full_name, phone, address) values ('בדיקה', '050', 'כפר סבא') "
                      "returning id").fetchone()[0]


def add_request(db, customer, type="setup", area=60):
    return db.execute("insert into requests (customer_id, type, source, description, area_sqm) "
                      "values (%s, %s, 'phone', 'בדיקה', %s) returning id, size_category",
                      (customer, type, area)).fetchone()


def test_all_tables_exist_with_rls(db):
    rows = db.execute("select relname, relrowsecurity from pg_class "
                      "where relnamespace = 'public'::regnamespace and relkind = 'r'").fetchall()
    enabled = {name for name, rls in rows if rls}
    assert TABLES <= enabled


def test_anonymous_has_no_access(db):
    for table in TABLES:
        assert not db.execute("select has_table_privilege('anon', %s, 'select, insert, update, delete')",
                              (f"public.{table}",)).fetchone()[0], table


def test_price_list_has_all_categories(db):
    rows = db.execute("select distinct category from price_items").fetchall()
    assert {r[0] for r in rows} == {"plants", "pots", "rockery", "paving", "irrigation", "lawn"}


@pytest.mark.parametrize("area, size", [(20, "small"), (20.01, "medium"), (50, "medium"), (50.01, "large")])
def test_garden_size(db, customer, area, size):
    assert add_request(db, customer, area=area)[1] == size


@pytest.mark.parametrize("type, area", [("setup", None), ("setup", -1), ("other", 10)])
def test_invalid_request_is_rejected(db, customer, type, area):
    with pytest.raises(psycopg.errors.CheckViolation):
        add_request(db, customer, type, area)


def test_request_needs_existing_customer(db):
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        add_request(db, "00000000-0000-0000-0000-000000000000")


def test_negative_price_is_rejected(db):
    with pytest.raises(psycopg.errors.CheckViolation):
        db.execute("insert into price_items (category, name, unit, unit_price) values ('lawn', 'בדיקה', 'sqm', -1)")


def test_duplicate_price_item_is_rejected(db):
    with pytest.raises(psycopg.errors.UniqueViolation):
        db.execute("insert into price_items (category, name, unit, unit_price) "
                   "select category, name, unit, unit_price from price_items limit 1")


def test_task_needs_a_project_or_agreement(db, customer):
    with pytest.raises(psycopg.Error) as error:
        db.execute("insert into tasks (customer_id, title) values (%s, 'בדיקה')", (customer,))
    assert error.value.sqlstate == "PT404"
