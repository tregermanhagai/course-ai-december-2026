"""The website in a real browser, against a real server and the Supabase project in .env.

The users and the customer are created and deleted by the fixtures of test_api.py.
"""

import os
import re
import socket
import subprocess
import sys
import threading
import time
from datetime import date, timedelta
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx
import pytest
from playwright.sync_api import expect, sync_playwright

from test_api import setup_job, world  # noqa: F401 (fixtures)

BACKEND = Path(__file__).resolve().parents[1]
PHONE, DESKTOP = {"width": 390, "height": 844}, {"width": 1280, "height": 800}


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@pytest.fixture(scope="module")
def site():
    """The frontend on one port and the API on another, as on Railway."""
    web = ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=BACKEND.parent / "frontend"))
    threading.Thread(target=web.serve_forever, daemon=True).start()
    origin = f"http://127.0.0.1:{web.server_port}"
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        api = f"http://127.0.0.1:{free.getsockname()[1]}"
    server = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", api.rsplit(":", 1)[1]],
                              cwd=BACKEND, env={**os.environ, "FRONTEND_ORIGINS": origin},
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(100):
            try:
                httpx.get(f"{api}/docs", timeout=1)
                break
            except httpx.TransportError:
                time.sleep(0.2)
        yield {"origin": origin, "api": api}
    finally:
        server.terminate()
        server.wait(10)
        web.shutdown()


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as playwright:
        chromium = playwright.chromium.launch()
        yield chromium
        chromium.close()


@pytest.fixture
def open_page(browser, site):
    contexts, problems = [], []

    def start(viewport):
        context = browser.new_context(viewport=viewport, locale="he-IL")
        contexts.append(context)
        page = context.new_page()
        page.set_default_timeout(15000)
        page.on("pageerror", lambda error: problems.append(str(error)))
        page.on("console", lambda m: problems.append(m.text) if "Content Security Policy" in m.text else None)
        page.route("**/config.js", lambda route: route.fulfill(
            content_type="text/javascript", body=f'window.API_URL = "{site["api"]}";'))
        page.goto(site["origin"])
        return page

    yield start
    for context in contexts:
        context.close()
    assert problems == []


def login(page, person, password=None):
    page.get_by_label("מייל").fill(person.email)
    page.get_by_label("סיסמה").fill(password or person.password)
    page.get_by_role("button", name="כניסה").click()


def fits(page):
    return page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")


def shot(page, name):
    """Set SCREENSHOTS to a folder to look at the screens."""
    if folder := os.environ.get("SCREENSHOTS"):
        page.screenshot(path=Path(folder) / f"{name}.png")


def test_only_the_frontend_may_call_the_api_from_a_browser(site):
    ask = {"Access-Control-Request-Method": "PATCH", "Access-Control-Request-Headers": "authorization,content-type"}
    allowed = httpx.options(f"{site['api']}/tasks", headers={"Origin": site["origin"], **ask})
    assert allowed.headers["access-control-allow-origin"] == site["origin"]
    other = httpx.options(f"{site['api']}/tasks", headers={"Origin": "https://example.com", **ask})
    assert "access-control-allow-origin" not in other.headers


def test_wrong_password_and_signed_out_visitor(world, open_page):
    page = open_page(PHONE)
    shot(page, "login")
    login(page, world["avi"], "wrong-password")
    expect(page.get_by_role("alert")).to_have_text("המייל או הסיסמה שגויים")
    page.reload()
    expect(page.get_by_role("button", name="כניסה")).to_be_visible()
    assert fits(page)


def test_employee_works_through_a_task(world, setup_job, open_page):
    avi, yossi, task = world["avi"], world["yossi"], setup_job["tasks"][1]
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    avi.call("PATCH", f"/tasks/{task['id']}", instructions="<b>לבדוק</b> לחץ מים", due_date=yesterday)
    page = open_page(PHONE)
    login(page, yossi)
    card = page.get_by_role("listitem").filter(has_text="השקיה")
    expect(card).to_contain_text("<b>לבדוק</b> לחץ מים")  # shown as text, not run as HTML
    expect(card).to_contain_text("באיחור")
    expect(page.get_by_role("button", name="לקוחות")).to_have_count(0)
    card.get_by_text("פרטי לקוח").click()
    expect(card.get_by_role("link", name="050-0000000")).to_have_attribute("href", "tel:0500000000")
    expect(card).to_contain_text("Kfar Saba")
    shot(page, "employee")
    assert fits(page)

    card.get_by_role("button", name="התחלת עבודה").click()
    expect(card).to_contain_text("בביצוע")
    card.get_by_role("button", name="סיום משימה").click()
    card.get_by_role("button", name="עוד לא").click()
    card.get_by_role("button", name="סיום משימה").click()
    shot(page, "employee-confirm")
    card.get_by_role("button", name="כן, הסתיימה").click()
    expect(page.get_by_text("אין לך משימות פתוחות.")).to_be_visible()
    assert avi.call("GET", f"/tasks/{task['id']}")["status"] == "done"

    page.get_by_role("button", name="הסתיימו").click()
    expect(card).to_contain_text("הושלמה")
    expect(card.get_by_text("פרטי לקוח")).to_have_count(0)
    page.reload()  # still signed in
    expect(page.get_by_text("אין לך משימות פתוחות.")).to_be_visible()
    page.get_by_role("button", name="יציאה").click()
    expect(page.get_by_role("button", name="כניסה")).to_be_visible()
    assert page.evaluate("sessionStorage.length") == 0


def test_admin_sees_customers_and_tasks(world, setup_job, open_page):
    page = open_page(DESKTOP)
    login(page, world["avi"])
    expect(page.get_by_role("heading", name="לקוחות")).to_be_visible()
    expect(page.locator("tbody tr").nth(1)).to_be_visible()
    shot(page, "admin-customers")
    page.get_by_label("חיפוש לפי שם או טלפון").fill('Test, "quoted" (')
    expect(page.locator("tbody tr")).to_have_count(1)
    expect(page.locator("tbody tr")).to_contain_text("050-0000000")
    page.get_by_label("חיפוש לפי שם או טלפון").fill("אין לקוח כזה")
    expect(page.get_by_text("לא נמצאו לקוחות.")).to_be_visible()

    page.get_by_role("button", name="משימות").click()
    expect(page.locator("tbody tr").first).to_be_visible()
    shot(page, "admin-tasks")
    page.get_by_label("מצב").select_option("cancelled")
    expect(page.locator(".badge").filter(has_text=re.compile("לביצוע|בביצוע|הושלמה"))).to_have_count(0)
    page.get_by_label("מצב").select_option("")
    expect(page.locator("tbody tr").filter(has_text="Test, \"quoted\"").first).to_be_visible()
    assert fits(page)
    page.set_viewport_size(PHONE)
    shot(page, "admin-tasks-phone")
    assert fits(page)


def test_expired_login_returns_to_the_login_screen(world, open_page):
    page = open_page(PHONE)
    login(page, world["dana"])
    expect(page.get_by_text("אין לך משימות פתוחות.")).to_be_visible()
    page.evaluate("""() => { const s = JSON.parse(sessionStorage.getItem('session'));
                     sessionStorage.setItem('session', JSON.stringify({ ...s, token: 'expired' })); }""")
    page.get_by_role("button", name="הסתיימו").click()
    expect(page.get_by_role("alert")).to_have_text("החיבור הסתיים. יש להתחבר מחדש.")
