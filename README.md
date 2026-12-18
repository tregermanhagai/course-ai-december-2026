# Avi Ginun – Garden Business Management

Backend for a small gardening business in Kfar Saba that designs and builds gardens and maintains existing ones. One-time garden setup and recurring monthly maintenance are managed in the same system.

This is a learning project for the AI Developer program. The current scope ends at milestone 2: backend, database, login, permissions and a first cloud deployment. The first frontend screens, from milestone 3, are included: login, an employee's tasks, and the admin's customers and tasks. The backend runs on Railway.

- [Product requirements (English)](docs/PRD.en.md)
- [Product requirements (Hebrew)](docs/PRD.md)

## Stack

Python 3.13, FastAPI, Supabase (PostgreSQL, Auth, Row Level Security), HTML, CSS and JavaScript without a build step, pytest, Playwright. Hosted on Railway.

## Project structure

```
backend/
  app/
    main.py        App, logging, /health
    core.py        Settings, database access, signed-in user
    users.py       Login and user management
    business.py    Customers, requests, quotes, projects, tasks
    schemas.py     Input validation
  scripts/
    migrate.py     Applies new database migrations
    seed.py        Fills an empty database with demo data
  tests/
    test_api.py    API and permission tests
    test_db.py     Database table tests
    test_security.py  RLS, grants and functions
    test_frontend.py  The website, in a real browser
frontend/
  index.html, styles.css, app.js   The website
  config.js        API address for local development
  Dockerfile, Caddyfile            Web server on Railway
supabase/migrations/   Database structure, permissions and business rules
docs/                  Product requirements
```

## Setup

Run all commands from the `backend` folder. The examples use PowerShell.

1. Create a virtual environment and install the packages:

   ```powershell
   cd backend
   py -3.13 -m venv .venv
   .venv\Scripts\Activate.ps1
   pip install -r requirements-dev.txt
   ```

2. Copy `.env.example` to `.env` and fill in the values from your Supabase project:

   | Variable | Where to find it |
   |---|---|
   | `SUPABASE_URL` | Project Settings > API Keys / Data API |
   | `SUPABASE_PUBLISHABLE_KEY` | Project Settings > API Keys |
   | `SUPABASE_SECRET_KEY` | Project Settings > API Keys |
   | `DATABASE_URL` | Connect > Session pooler. The direct connection address usually needs IPv6 |

   Never commit `.env`. It is already listed in `.gitignore`.

3. Create the tables, then add demo data:

   ```powershell
   python scripts/migrate.py
   python -m scripts.seed
   ```

   The seed script runs only on an empty database. It creates one admin (`avi@example.com`) and two employees (`yossi@example.com`, `dana@example.com`), and writes their passwords to `backend/.env.demo-accounts`.

## Run the website and the server

From the project folder, `.\start.ps1` starts both and opens http://127.0.0.1:5500. To run only the server, from `backend`:

```powershell
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000/docs to try the API:

1. Run `POST /auth/login` with an email and password from `.env.demo-accounts`.
2. Copy the `access_token` from the response.
3. Click **Authorize**, paste the token, and call any other endpoint.

Log in as Avi and then as Yossi to see the difference in permissions.

## Run the tests

Before you start, complete the setup above: the tests need a filled `.env` file and the tables in place. The server does not have to be running.

```powershell
cd backend
.venv\Scripts\Activate.ps1

pytest                          # all tests
pytest tests/test_db.py         # database tables only
pytest tests/test_api.py        # API and permissions only
pytest -k quote_calculation     # tests whose name contains this text
pytest -v                       # show each test by name
```

If you see `ModuleNotFoundError: No module named 'psycopg'`, the virtual environment is not active and another Python is running. The prompt should start with `(.venv)` or `(backend)`. Activate it again, or run the tests without activating:

```powershell
.venv\Scripts\python.exe -m pytest tests/test_db.py
```

| File | What it checks |
|---|---|
| `test_db.py` | All tables exist and are protected, garden size categories, and that invalid data is rejected |
| `test_security.py` | Every table has RLS and a policy, and what anonymous, inactive and employee users can reach |
| `test_frontend.py` | Login, employee tasks and the admin lists in a browser. Install the browser once with `playwright install chromium` |
| `test_api.py` | Login, quote calculation, the two customer approvals, projects, maintenance visits, and what an employee can and cannot see or change |

**The tests use the real Supabase project in `.env`**, so use a development project only. Database tests are rolled back. API tests create their own users and customer and delete them at the end, so demo data stays as it was. If a run is stopped in the middle, users named `test-...@example.com` may remain and can be deleted in the Supabase dashboard.

## Deployment

Railway project `avi-ginun`, environment `dev`, deploys the `dev` branch.

| Service | Folder | Address | Variables |
|---|---|---|---|
| `backend` | `/backend` | https://backend-dev-1f22d333.up.railway.app | `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, `SUPABASE_SECRET_KEY`, `FRONTEND_ORIGINS` |
| `frontend` | `/frontend` | Set when the service is created | `API_URL` |

`FRONTEND_ORIGINS` is the frontend's address and `API_URL` is the backend's address, both with `https://` and without a slash at the end. The frontend holds no keys. Migrations are not run by the deployment: run `python scripts/migrate.py` yourself.

## View the data

In the Supabase dashboard, open **Table Editor** and select the `public` schema. The dashboard shows every row because it uses owner access. To check what an employee sees, use the API.

## Change the database

Add a new SQL file to `supabase/migrations` with a later timestamp in its name, then run `python scripts/migrate.py`. Do not edit a file that was already applied, and do not change the structure in the dashboard.

## Permissions

- **Admin** (Avi) manages everything.
- **Employee** sees only tasks assigned to them, with the related project and garden plan. They see the customer's details only while they have an open task for that customer. Employees never see prices, budgets or quotes.

The API checks the role, and Row Level Security enforces the same rules in the database.
