"""Fill an empty database with demo data, through the real API. Run once: python -m scripts.seed

Creates three users and writes their generated passwords to backend/.env.demo-accounts (ignored by Git).
All people, phones and addresses are made up.
"""

import os
import secrets
from datetime import date
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from fastapi.testclient import TestClient

from app.main import app
from app.users import add_user

BACKEND = Path(__file__).resolve().parents[1]
load_dotenv(BACKEND / ".env")
TODAY = date.today().isoformat()
MONTH = TODAY[:7]

CUSTOMERS = [
    ("נועה לוי", "כפר סבא, רח' הדקל 4"), ("אורי כהן", "רעננה, רח' האלון 12"), ("מיכל ברק", "הוד השרון, רח' הגפן 7"),
    ("דוד מזרחי", "כפר סבא, רח' התאנה 21"), ("שירה גל", "הרצליה, רח' הרימון 3"), ("יעקב פרץ", "רעננה, רח' הזית 18"),
    ("תמר שגב", "כפר סבא, רח' הכלנית 9"), ("רון אשכנזי", "הוד השרון, רח' הנרקיס 15"), ("ליאת דהן", "רמת השרון, רח' האורן 6"),
    ("איתן רוזן", "כפר סבא, רח' הסביון 2"), ("הדס ביטון", "רעננה, רח' הברוש 30"), ("גיא נחום", "הרצליה, רח' השקד 11"),
    ("ענת פלד", "כפר סבא, רח' היסמין 8"), ("משה אדרי", "הוד השרון, רח' הערבה 14"), ("יעל סלע", "רמת השרון, רח' התמר 5"),
]
# (area, budget, outcome, work). Sizes cover small, medium and large.
SETUPS = [
    (60, 12000, "project", "ריצוף, שתילה ומערכת השקיה"), (18, 6000, "project", "גינת כניסה קטנה"),
    (35, 9000, "project", "פינת ישיבה וערוגות"), (45, 15000, "project", "דשא ושיחים"),
    (20, 5000, "project", "ערוגת פרחים ועציצים"), (80, 20000, "project", "גינה משפחתית עם מדשאה"),
    (30, 8000, "sent", "מסלעה וצמחייה חסכונית"), (55, 16000, "sent", "שביל אבן ועצים"),
    (25, 5000, "rejected", "גדר חיה ממטפסים"), (40, 10000, "draft", "דשא מלאכותי"), (15, 5500, "draft", "גינת מרפסת"),
    (50, 14000, "new", "גינה חדשה לבית פרטי"), (22, 7000, "new", "חידוש גינה ישנה"),
    (70, None, "new", "גינה מאחורי הבית"), (12, 5000, "new", "עציצים ואדניות"),
]
# (monthly price, visits, outcome)
MAINTENANCE = [(450, 2, "agreement"), (300, 1, "agreement"), (800, 4, "agreement"), (500, 2, "agreement"),
               (350, 1, "agreement"), (600, 3, "sent"), (400, 2, "draft"),
               (None, None, "new"), (None, None, "new"), (None, None, "new")]


def main() -> None:
    with psycopg.connect(os.environ["DATABASE_URL"]) as db:
        if db.execute("select exists (select 1 from profiles) or exists (select 1 from customers)").fetchone()[0]:
            raise SystemExit("The database already has data. Nothing was changed.")

    with TestClient(app) as client:
        accounts, ids = {}, {}
        for key, name, role in (("avi", "אבי", "admin"), ("yossi", "יוסי", "employee"), ("dana", "דנה", "employee")):
            accounts[f"{key}@example.com"] = password = secrets.token_urlsafe(12)
            ids[key] = client.portal.call(add_user, app.state.supabase, f"{key}@example.com", password, name, role)["id"]
        (BACKEND / ".env.demo-accounts").write_text(
            "".join(f"{email}={password}\n" for email, password in accounts.items()), encoding="utf-8")

        token = client.post("/auth/login", json={"email": "avi@example.com",
                                                 "password": accounts["avi@example.com"]}).json()["access_token"]
        client.headers["Authorization"] = f"Bearer {token}"

        def call(method: str, path: str, **body):
            response = client.request(method, path, json=body if method != "GET" else None)
            if not response.is_success:
                raise SystemExit(f"{method} {path}: {response.status_code} {response.text}")
            return response.json()

        def finish(kind: str, document_id: str, outcome: str) -> None:
            if outcome == "draft":
                return
            call("POST", f"/{kind}/{document_id}/send")
            if outcome == "rejected":
                call("POST", f"/{kind}/{document_id}/reject")
            elif outcome != "sent":
                call("POST", f"/{kind}/{document_id}/approve", approved_at=TODAY, approval_method="phone")

        prices = {item["name"]: item["id"] for item in call("GET", "/price-items")}
        sources = ["phone", "telegram", "email"]
        customers = [call("POST", "/customers", full_name=name, phone=f"050-00000{n:02}", address=address)["id"]
                     for n, (name, address) in enumerate(CUSTOMERS, 1)]
        call("PATCH", f"/customers/{customers[0]}", access_notes="הכניסה לגינה מהשער הצדדי")

        requests, projects = [], []
        for n, (area, budget, outcome, work) in enumerate(SETUPS):
            request = call("POST", "/requests", customer_id=customers[n], type="setup", source=sources[n % 3],
                           description=work, area_sqm=area, budget_ils=budget)["id"]
            requests.append(request)
            if outcome == "new":
                continue
            plan = call("POST", "/garden-plans", request_id=request, area_sqm=area,
                        description=f"{work}. שטח {area} מ״ר, עם צמחייה שמתאימה לאקלים השרון.")["id"]
            lines = [("עצים", 1 + area // 40), ("שיחים", area // 4), ("פרחים", area // 2), ("אדנית", 2),
                     ("סלע קטן", 6), ("טפטפות", area // 2), ("צינור השקיה", area // 2),
                     ("דשא מלאכותי" if "מלאכותי" in work else "דשא טבעי" if "דשא" in work else "ריצוף בלטות", area // 5)]
            quote = call("POST", "/quotes", request_id=request, garden_plan_id=plan, discount_pct=5 if n % 2 else 0,
                         items=[{"price_item_id": prices[name], "quantity": amount} for name, amount in lines])["id"]
            finish("garden-plans", plan, outcome)
            finish("quotes", quote, outcome)
            if outcome == "rejected":
                call("PATCH", f"/requests/{request}", status="lost")
            if outcome == "project":
                projects.append(call("POST", f"/quotes/{quote}/project", start_date=TODAY)["id"])

        for n, (price, visits, outcome) in enumerate(MAINTENANCE):
            request = call("POST", "/requests", customer_id=customers[-1 - n], type="maintenance", source=sources[n % 3],
                           description="תחזוקה חודשית לגינה קיימת", budget_ils=price and price * 1.5)["id"]
            requests.append(request)
            if outcome == "new":
                continue
            quote = call("POST", "/quotes", request_id=request, monthly_price=price, visits_per_month=visits)["id"]
            finish("quotes", quote, outcome)
            if outcome == "agreement":
                call("POST", f"/quotes/{quote}/agreement", start_date=f"{MONTH}-01")
        call("POST", "/agreements/generate-visits", month=MONTH)

        for n, task in enumerate(call("GET", "/tasks?limit=200")):
            call("PATCH", f"/tasks/{task['id']}", assigned_to=ids["yossi" if n % 2 else "dana"],
                 due_date=task["due_date"] or TODAY)
        for project in projects[:2]:
            call("PATCH", f"/projects/{project}", status="active")
            for task in call("GET", f"/tasks?project_id={project}")[:2]:
                call("PATCH", f"/tasks/{task['id']}", status="done", employee_note="בוצע לפי התוכנית")

    with psycopg.connect(os.environ["DATABASE_URL"]) as db:
        # Spread the requests over the last weeks, so "oldest first" has a meaning.
        for n, request in enumerate(requests):
            db.execute("update requests set created_at = now() - make_interval(days => %s) where id = %s",
                       (len(requests) - n, request))
        for table in ("profiles", "customers", "requests", "price_items", "garden_plans", "quotes", "quote_items",
                      "projects", "maintenance_agreements", "tasks"):
            print(f"{table:24}", db.execute(f"select count(*) from {table}").fetchone()[0])


if __name__ == "__main__":
    main()
