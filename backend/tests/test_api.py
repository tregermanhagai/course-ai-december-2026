"""Acceptance test for milestone 2: the scenario in PRD section 11, plus permissions.

Runs against the Supabase project in .env. It creates its own users and customer and
deletes exactly those at the end. Demo data is not touched.
"""

import os
import secrets
from datetime import date, timedelta
from pathlib import Path

import httpx
import psycopg
import pytest
from dotenv import load_dotenv
from fastapi.testclient import TestClient

from app.core import PUBLIC_HEADERS, settings
from app.main import app
from app.users import add_user, secret_headers

load_dotenv(Path(__file__).resolve().parents[1] / ".env")
TODAY = date.today().isoformat()
APPROVAL = {"approved_at": TODAY, "approval_method": "phone"}
FAR_MONTH = "2099-01"  # demo data never has visits here


class Person:
    def __init__(self, client, name, role):
        self.client, self.password = client, secrets.token_urlsafe(16)
        self.email = f"test-{secrets.token_hex(6)}@example.com"
        self.id = client.portal.call(add_user, app.state.supabase, self.email, self.password, name, role)["id"]
        login = client.post("/auth/login", json={"email": self.email, "password": self.password})
        assert login.status_code == 200, login.text
        self.token = login.json()["access_token"]
        self.headers = {"Authorization": f"Bearer {self.token}"}

    def call(self, method, path, expect=None, **body):
        response = self.client.request(method, path, headers=self.headers, json=body or ({} if method == "POST" else None))
        assert response.status_code == (expect or (200, 201)[0]) or (expect is None and response.status_code == 201), \
            f"{method} {path}: {response.status_code} {response.text}"
        return response.json()


@pytest.fixture(scope="module")
def world():
    people, customers = {}, []
    with TestClient(app) as client:
        try:
            people["avi"] = Person(client, "Test admin", "admin")
            people["yossi"] = Person(client, "Test employee A", "employee")
            people["dana"] = Person(client, "Test employee B", "employee")
            people["client"], people["customers"] = client, customers
            yield people
        finally:
            ids = [p.id for p in people.values() if isinstance(p, Person)]
            with psycopg.connect(os.environ["DATABASE_URL"]) as db:
                db.execute("delete from tasks where period = %s", (f"{FAR_MONTH}-01",))
                for table in ("tasks", "projects", "maintenance_agreements"):
                    db.execute(f"delete from {table} where customer_id = any(%s::uuid[])", (customers,))
                for table in ("quotes", "garden_plans"):
                    db.execute(f"delete from {table} where request_id in "
                               "(select id from requests where customer_id = any(%s::uuid[]))", (customers,))
                db.execute("delete from requests where customer_id = any(%s::uuid[])", (customers,))
                db.execute("delete from customers where id = any(%s::uuid[])", (customers,))
                db.execute("delete from profiles where id = any(%s::uuid[])", (ids,))
            for user_id in ids:
                httpx.delete(f"{settings.supabase_url}/auth/v1/admin/users/{user_id}", headers=secret_headers())


@pytest.fixture(scope="module")
def setup_job(world):
    """Customer, request, plan and quote, taken to an open project."""
    avi = world["avi"]
    customer = avi.call("POST", "/customers", full_name='Test, "quoted" (customer)', phone="050-0000000", address="Kfar Saba")
    world["customers"].append(customer["id"])
    request = avi.call("POST", "/requests", customer_id=customer["id"], type="setup", source="phone",
                       description="גינה 60 מ״ר עם השקיה", area_sqm=60, budget_ils=10000)
    assert (request["size_category"], request["status"]) == ("large", "new")
    plan = avi.call("POST", "/garden-plans", request_id=request["id"], description="ריצוף ושתילה", area_sqm=60)
    # PRD prices are sent explicitly, so the test still passes after Avi edits the price list.
    catalog = {i["name"]: i["id"] for i in avi.call("GET", "/price-items")}
    lines = [("עצים", 2, 350), ("פרחים", 60, 12), ("שיחים", 24, 45), ("מטפסים", 4, 60), ("עציץ גדול", 2, 220),
             ("אדנית", 3, 80), ("סלע גדול", 4, 250), ("סלע קטן", 20, 40), ("ריצוף בלטות", 12, 220),
             ("טפטפות", 40, 25), ("ממטרה", 2, 90), ("צינור השקיה", 35, 12)]
    content = {"garden_plan_id": plan["id"], "discount_pct": 5,
               "items": [{"price_item_id": catalog[n], "quantity": q, "unit_price": p} for n, q, p in lines]}
    quote = avi.call("POST", "/quotes", request_id=request["id"], **content)
    job = {"customer": customer, "request": request, "plan": plan, "quote": quote, "content": content}

    # BR-1, BR-2, BR-4: approvals are required one by one, and a sent quote is locked.
    avi.call("POST", f"/quotes/{quote['id']}/approve", 409, **APPROVAL)  # not sent yet
    avi.call("POST", f"/garden-plans/{plan['id']}/send")
    avi.call("POST", f"/quotes/{quote['id']}/send")
    avi.call("PATCH", f"/quotes/{quote['id']}", 409, **content)
    avi.call("PATCH", f"/garden-plans/{plan['id']}", 409, description="changed")
    avi.call("POST", f"/garden-plans/{plan['id']}/approve", 422)  # no date or method
    tomorrow = (date.today() + timedelta(days=2)).isoformat()
    avi.call("POST", f"/garden-plans/{plan['id']}/approve", 422, approved_at=tomorrow, approval_method="phone")
    approved = avi.call("POST", f"/garden-plans/{plan['id']}/approve", **APPROVAL)
    assert approved["approval_recorded_by"] == avi.id
    avi.call("POST", f"/quotes/{quote['id']}/project", 409)  # budget not approved
    avi.call("POST", f"/quotes/{quote['id']}/approve", **APPROVAL)
    job["project"] = avi.call("POST", f"/quotes/{quote['id']}/project")
    avi.call("POST", f"/quotes/{quote['id']}/project", 409)  # BR-8
    job["tasks"] = avi.call("GET", f"/tasks?project_id={job['project']['id']}")
    avi.call("PATCH", f"/tasks/{job['tasks'][1]['id']}", assigned_to=world["yossi"].id)
    return job


def test_health_and_login(world):
    client = world["client"]
    assert client.get("/health").json() == {"status": "ok", "database": "ok"}
    assert client.get("/me").status_code == 401
    assert client.get("/me", headers={"Authorization": "Bearer bad"}).status_code == 401
    assert client.post("/auth/login", json={"email": world["avi"].email, "password": "wrong"}).status_code == 401


def test_quote_calculation(setup_job):
    quote = setup_job["quote"]
    assert [quote[k] for k in ("subtotal", "discount_amount", "vat_amount", "total")] == [9460, 473, 1617.66, 10604.66]
    assert len(quote["items"]) == 12
    assert "604.66" in quote["budget_warning"]


def test_project_gets_default_tasks(world, setup_job):
    assert [t["title"] for t in setup_job["tasks"]] == [
        "הכנת השטח", "השקיה", "מסלעות וריצוף", "שתילה ועציצים", "בדיקה ומסירה"]
    assert world["avi"].call("GET", f"/requests/{setup_job['request']['id']}")["status"] == "won"


def test_search_handles_special_characters(world, setup_job):
    found = world["client"].get("/customers", headers=world["avi"].headers, params={"search": 'Test, "quoted" ('})
    assert [c["id"] for c in found.json()] == [setup_job["customer"]["id"]]


def test_employee_sees_only_assigned_work(world, setup_job):
    yossi, dana, task = world["yossi"], world["dana"], setup_job["tasks"][1]
    assert [t["id"] for t in yossi.call("GET", "/tasks")] == [task["id"]]
    assert yossi.call("GET", f"/tasks/{task['id']}")["customer"]["address"] == "Kfar Saba"
    assert [p["id"] for p in yossi.call("GET", "/garden-plans")] == [setup_job["plan"]["id"]]
    for path in ("/tasks", "/customers", "/projects", "/garden-plans"):
        assert dana.call("GET", path) == []
    dana.call("GET", f"/tasks/{task['id']}", 404)
    dana.call("PATCH", f"/tasks/{task['id']}", 404, status="done")


def test_employee_cannot_reach_money(world, setup_job):
    yossi = world["yossi"]
    for path in ("/requests", "/price-items", "/quotes", "/agreements", "/users"):
        yossi.call("GET", path, 403)
    # The same, going around the API straight to the database.
    headers = {**PUBLIC_HEADERS, **yossi.headers}
    rest = f"{settings.supabase_url}/rest/v1"
    for table in ("requests", "price_items", "quotes", "quote_items", "maintenance_agreements"):
        assert httpx.get(f"{rest}/{table}", headers=headers).json() == []
    promote = httpx.patch(f"{rest}/profiles?id=eq.{yossi.id}", headers=headers, json={"role": "admin"})
    assert promote.status_code == 403
    assert httpx.get(f"{rest}/customers", headers=PUBLIC_HEADERS).status_code == 401


def test_employee_updates_only_status_and_note(world, setup_job):
    path = f"/tasks/{setup_job['tasks'][1]['id']}"
    assert world["yossi"].call("PATCH", path, status="done", employee_note="בוצע")["status"] == "done"
    world["yossi"].call("PATCH", path, 403, title="changed")
    world["yossi"].call("PATCH", path, 403, status="cancelled")


def test_employee_sees_customer_only_while_a_task_is_open(world, setup_job):
    avi, yossi, customer = world["avi"], world["yossi"], setup_job["customer"]
    first, second = (f"/tasks/{setup_job['tasks'][i]['id']}" for i in (1, 2))
    headers = {**PUBLIC_HEADERS, **yossi.headers}

    def assert_access(allowed):
        expected = [customer["id"]] if allowed else []
        assert [c["id"] for c in yossi.call("GET", "/customers")] == expected
        yossi.call("GET", f"/customers/{customer['id']}", 200 if allowed else 404)
        assert bool(yossi.call("GET", first)["customer"]) == allowed  # the task itself stays visible
        # The same, going around the API straight to the database.
        rows = httpx.get(f"{settings.supabase_url}/rest/v1/customers?select=id", headers=headers).json()
        assert [r["id"] for r in rows] == expected

    avi.call("PATCH", first, status="todo")
    avi.call("PATCH", second, assigned_to=yossi.id)
    assert_access(True)
    yossi.call("PATCH", first, status="in_progress")
    yossi.call("PATCH", second, status="done")
    assert_access(True)  # one task is still open
    yossi.call("PATCH", first, status="done")
    assert_access(False)
    # An employee cannot reopen a finished task to get the access back.
    for status in ("todo", "in_progress"):
        yossi.call("PATCH", first, 403, status=status)
        direct = httpx.patch(f"{settings.supabase_url}/rest/v1/tasks?id=eq.{first.split('/')[-1]}",
                             headers=headers, json={"status": status})
        assert direct.status_code == 403
    assert_access(False)
    yossi.call("PATCH", first, employee_note="הערה אחרי סיום")  # the note can still be edited
    avi.call("PATCH", first, status="cancelled")
    assert_access(False)
    avi.call("PATCH", first, status="todo")
    assert_access(True)
    avi.call("GET", f"/customers/{customer['id']}")  # the admin is not limited


def test_maintenance_visits(world, setup_job):
    avi = world["avi"]
    request = avi.call("POST", "/requests", customer_id=setup_job["customer"]["id"], type="maintenance",
                       source="email", description="תחזוקה")
    quote = avi.call("POST", "/quotes", request_id=request["id"], monthly_price=450, visits_per_month=2)
    assert quote["total"] == 531
    avi.call("POST", f"/quotes/{quote['id']}/agreement", 409, start_date="2098-12-01")
    avi.call("POST", f"/quotes/{quote['id']}/send")
    avi.call("POST", f"/quotes/{quote['id']}/approve", **APPROVAL)
    agreement = avi.call("POST", f"/quotes/{quote['id']}/agreement", start_date="2098-12-01")
    tasks = f"/tasks?agreement_id={agreement['id']}"
    avi.call("PATCH", f"/agreements/{agreement['id']}", status="paused")
    avi.call("POST", "/agreements/generate-visits", month=FAR_MONTH)
    assert avi.call("GET", tasks) == []
    avi.call("PATCH", f"/agreements/{agreement['id']}", status="active")
    assert avi.call("POST", "/agreements/generate-visits", month=FAR_MONTH)["created"] == 2
    assert avi.call("POST", "/agreements/generate-visits", month=FAR_MONTH)["created"] == 0
    assert [t["due_date"] for t in avi.call("GET", tasks)] == ["2099-01-01", "2099-01-16"]


def test_deactivated_user_loses_access_at_once(world, setup_job):
    world["avi"].call("PATCH", f"/users/{world['yossi'].id}", is_active=False)
    world["yossi"].call("GET", "/tasks", 403)
    world["avi"].call("PATCH", f"/users/{world['avi'].id}", 409, is_active=False)
    rows = httpx.get(f"{settings.supabase_url}/rest/v1/tasks", headers={**PUBLIC_HEADERS, **world["yossi"].headers})
    assert rows.json() == []
