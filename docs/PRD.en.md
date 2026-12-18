# PRD: Management System for "Avi Ginun"

| | |
|---|---|
| **Business** | Avi Ginun – gardening and garden setup, 10 Tchernichovsky St., Kfar Saba |
| **Version** | 1.1 |
| **Date** | 15 December 2026 |
| **Current build scope** | Up to milestone 2: backend, database, login, permissions and first cloud deployment |
| **Approval** | Approved by the student. The instructor's approval of the MVP scope is still required |

This is the English version of [PRD.md](PRD.md).

## 1. Summary

Avi Ginun is a small business that designs and builds gardens and maintains existing ones. It specializes in small gardens on a limited budget. Avi works with two field employees.

The system keeps customers, requests, garden plans, quotes, projects and tasks in one place. It handles two kinds of work together: one-time garden setup and recurring monthly maintenance.

**What this document is based on.** The transcript of the conversation with the business owner (`businesses/gardening/client-conversation.md`) was not available. The document relies on the course guidelines and on decisions made by the student. Anything that was not provided is marked **[Assumption]** and listed in section 14. If the transcript becomes available, compare this document with it.

## 2. Problem and goals

According to the course background story, requests arrive by Telegram, phone and email, quotes are copied from old Word files, and tasks are written on a whiteboard. Customers wait for quotes that were never sent, and employees start work with outdated details.

| Goal | How we know it was met |
|---|---|
| No request gets lost | Every request has a status, and open requests can be listed by age |
| Consistent, accurate quotes | Totals are calculated by the system from the price list |
| No work starts without approval | A project cannot be opened without two documented customer approvals |
| Every employee knows what to do | Employees see their tasks with the address, contact and current plan |
| Monthly maintenance is not forgotten | One action creates the month's visits for all active agreements |

## 3. Users and permissions

- **Admin:** Avi. Sees and manages everything.
- **Employee:** two field employees. Each sees and performs only the work assigned to them.
- **Customer:** a record in the system, with no login. Avi documents customer approvals.

| Data | Admin | Employee |
|---|---|---|
| Users | Create, update, deactivate | Own profile, read only |
| Customers | Full | Read, only customers where they have an open task |
| Requests, including budget | Full | No access |
| Price list | Full | No access |
| Quotes and quote lines | Full | No access |
| Garden plans | Full | Read, only for projects where they have a task |
| Projects | Full | Read, only projects where they have a task |
| Maintenance agreements | Full | No access; they see the visits assigned to them |
| Tasks | Full | Read own tasks; update status and work note only |

## 4. Business process

### 4.1 Two tracks

```mermaid
flowchart TD
    C[Customer] --> R[Request]
    R --> T{Request type}
    T -->|Setup| P[Garden plan]
    P --> Q1[Itemized quote]
    Q1 --> A{"Plan and budget both approved?"}
    A -->|Yes| PR[Project]
    A -->|No| V[New version or close]
    V --> P
    PR --> TS[Setup tasks]
    T -->|Maintenance| Q2[Monthly quote]
    Q2 --> B{"Budget approved?"}
    B -->|Yes| M[Maintenance agreement]
    M --> MT[Visit tasks every month]
    PR -.->|Customer also wants maintenance| R
```

### 4.2 Statuses

| Entity | Statuses |
|---|---|
| Request | `new` → `in_progress` → `won` / `lost` |
| Garden plan | `draft` → `sent` → `approved` / `rejected` |
| Quote | `draft` → `sent` → `approved` / `rejected` |
| Project | `planned` → `active` → `completed` / `cancelled` |
| Maintenance agreement | `active` ⇄ `paused`, and either → `ended` |
| Task | `todo`, `in_progress`, `done`; only an admin can set `cancelled` |

`sent` means that Avi sent the document to the customer outside the system. The system does not send messages.

## 5. Pricing

### 5.1 Price list

The student provided the categories and items. **Prices and units are estimates set at the student's request, without market research [Assumption].** They serve as the opening price list, and Avi can change them. Prices are in ILS, before VAT, and include supply and installation.

| Category | Item | Unit | Price (ILS) |
|---|---|---|---:|
| Plants | Trees | unit | 350 |
| Plants | Flowers | unit | 12 |
| Plants | Shrubs | unit | 45 |
| Plants | Climbers | unit | 60 |
| Pots | Plastic pot | unit | 25 |
| Pots | Large pot | unit | 220 |
| Pots | Medium pot | unit | 120 |
| Pots | Small pot | unit | 60 |
| Pots | Planter box | unit | 80 |
| Rockery | Large rock | unit | 250 |
| Rockery | Small rock | unit | 40 |
| Paving | Stone paving | m² | 280 |
| Paving | Tile paving | m² | 220 |
| Irrigation | Drip irrigation | m² | 25 |
| Irrigation | Sprinkler | unit | 90 |
| Irrigation | Irrigation pipe | meter | 12 |
| Lawn | Natural grass | m² | 45 |
| Lawn | Artificial grass | m² | 120 |

### 5.2 Garden size

| Size | Area |
|---|---|
| `small` | Up to and including 20 m² |
| `medium` | Over 20 and up to and including 50 m² |
| `large` | Over 50 m² |

The system sets the size from the area. It is used for filtering and reporting and **does not change the price [Assumption]**. By this definition, the 60 m² yard in the sample request is a **large** garden, although the business specializes in small ones. Requests of any size are accepted.

### 5.3 Setup quote calculation

1. Line total = quantity × unit price.
2. Subtotal = sum of all lines.
3. Discount = percentage of the subtotal.
4. VAT = 18% of the amount after the discount **[Assumption]**. The rate is stored in each quote.
5. Total = amount after the discount plus VAT.

Every amount is rounded to two decimals and calculated in the database.

### 5.4 Maintenance quote

A fixed monthly price and a number of visits per month, set by Avi for each customer. Discount and VAT are calculated in the same way.

## 6. Business rules

| ID | Rule |
|---|---|
| BR-1 | A project opens only when the customer approved both the garden plan and the quote linked to it. |
| BR-2 | Every approval has a date, a method (phone, message, email or meeting) and the admin who recorded it. |
| BR-3 | A maintenance agreement needs budget approval only, because it has no garden plan **[Assumption]**. |
| BR-4 | A document that was sent is locked. Changes need a new version and a new approval. A new plan version also needs a new quote. |
| BR-5 | Item name, unit and price are copied into the quote. Changing the price list does not change existing quotes. |
| BR-6 | Avi may change the price of a line in a quote and give a discount of 0–100%. |
| BR-7 | If the total including VAT is over the customer's budget, a warning shows the difference. The quote is not blocked. |
| BR-8 | An approved quote creates one project or one agreement only. |
| BR-9 | Maintenance visits are created for a month Avi chooses, for active agreements only. Running it again creates no duplicates. |
| BR-10 | Employees do not see prices, budgets or totals. Do not write amounts in plans, tasks or customer notes. |
| BR-11 | A deactivated user loses access to data immediately. Their tasks are kept. |

## 7. Functional requirements

### 7.1 Milestone 2: current build

There are no screens at this stage. The system is used and tested through the API and its `/docs` page.

| ID | Requirement | Acceptance criterion |
|---|---|---|
| FR-1 | Login with email and password | Correct details return an access token. A request without a valid token returns 401. |
| FR-2 | User management by the admin | The admin creates and deactivates employees. The API has no self-registration. |
| FR-3 | Customers | Name, phone and address are required. Search by name or phone. |
| FR-4 | Requests | Each has a customer, type, source, description and status. Area is required for setup; budget is optional. Open requests are listed oldest first. |
| FR-5 | Price list | Items can be added, updated and deactivated. A deactivated item cannot be used in a new quote. |
| FR-6 | Garden plan | Description, area and version. Can be marked as sent, approved or rejected. |
| FR-7 | Setup quote | Totals match section 5.3, and going over budget returns a warning. |
| FR-8 | Maintenance quote | Includes a monthly price and at least one visit per month. |
| FR-9 | Customer approvals | Approval is refused without a date and method, or if the document was not sent. |
| FR-10 | Open a project | Without both approvals: 409 and nothing is created. With both: the project and its default tasks are created together. |
| FR-11 | Open a maintenance agreement | Only from an approved maintenance quote. Can be paused, resumed and ended. |
| FR-12 | Create monthly visits | An agreement with 2 visits creates 2 tasks. A second run creates 0. |
| FR-13 | Tasks | The admin creates, assigns, schedules and cancels tasks. |
| FR-14 | Employee work | Employees see only their own tasks and update only the status and work note. Only the admin reopens a finished task. |

**Default setup tasks [Assumption]:** site preparation, irrigation, rockery and paving, planting and pots, inspection and handover. Avi can change them.

### 7.2 Milestones 3–5: later

| Milestone | Content |
|---|---|
| 3 | HTML, CSS and JavaScript screens; dashboard; CI/CD; production environment; E2E scenario; threat model |
| 4 | LLM quote drafts; answers from business documents (RAG) that respect permissions; an agent that acts only with user approval; an MCP server with at least two tools; separate ML and YOLO exercises |
| 5 | Live product, documentation, demo data, video and presentation |

### 7.3 Out of scope

Payments and invoices, mobile app, ERP, multi-tenancy, external integrations, customer portal, inventory and automatic messages.

## 8. Data model

```mermaid
erDiagram
    PROFILES ||--o{ TASKS : "assigned"
    CUSTOMERS ||--o{ REQUESTS : "submits"
    CUSTOMERS ||--o{ TASKS : "site"
    REQUESTS ||--o{ GARDEN_PLANS : "versions"
    REQUESTS ||--o{ QUOTES : "versions"
    GARDEN_PLANS ||--o{ QUOTES : "priced by"
    QUOTES ||--o{ QUOTE_ITEMS : "contains"
    PRICE_ITEMS ||--o{ QUOTE_ITEMS : "copied to"
    QUOTES ||--o| PROJECTS : "becomes"
    QUOTES ||--o| MAINTENANCE_AGREEMENTS : "becomes"
    GARDEN_PLANS ||--o| PROJECTS : "guides"
    PROJECTS ||--o{ TASKS : "setup work"
    MAINTENANCE_AGREEMENTS ||--o{ TASKS : "monthly visits"
```

Every table also has `id` (UUID), `created_at` and `updated_at`.

| Table | Main fields | Amounts? |
|---|---|---|
| `profiles` | `id` (same as `auth.users.id`), `full_name`, `role`, `is_active` | No |
| `customers` | `full_name`, `phone`, `email`, `address`, `access_notes` | No |
| `requests` | `customer_id`, `type`, `source`, `description`, `area_sqm`, `size_category` (calculated), `budget_ils`, `status` | **Yes** |
| `price_items` | `category`, `name`, `unit`, `unit_price`, `is_active` | **Yes** |
| `garden_plans` | `request_id`, `version`, `description`, `area_sqm`, `status`, `approved_at`, `approval_method`, `approval_recorded_by` | No |
| `quotes` | `request_id`, `garden_plan_id` (setup only), `type`, `version`, `status`, `subtotal`, `discount_pct`, `discount_amount`, `vat_rate`, `vat_amount`, `total`, `monthly_price`, `visits_per_month`, approval fields as in plans | **Yes** |
| `quote_items` | `quote_id`, `price_item_id`, `position`, `name`, `unit`, `quantity`, `unit_price`, `line_total` | **Yes** |
| `projects` | `customer_id`, `quote_id` (unique), `garden_plan_id`, `status`, `start_date`, `end_date` | No |
| `maintenance_agreements` | `customer_id`, `quote_id` (unique), `monthly_price`, `visits_per_month`, `start_date`, `end_date`, `status` | **Yes** |
| `tasks` | `customer_id`, `project_id` or `agreement_id`, `title`, `instructions`, `assigned_to`, `due_date`, `status`, `employee_note`, `sort_order`, `period`, `visit_no` | No |

**Main constraints**

- A task belongs to a project or to an agreement, never both.
- `agreement_id`, `period` and `visit_no` are unique together, which enforces BR-9.
- `quote_id` is unique in projects and agreements, which enforces BR-8.
- Amounts are stored as `numeric(10,2)`. Quantities, areas and prices cannot be negative.

**Why amounts are in separate tables:** Row Level Security (RLS) filters rows, not columns. Every amount is therefore in a table that employees cannot read at all.

## 9. Architecture up to milestone 2

```mermaid
flowchart LR
    U["Admin or employee via /docs"] -->|HTTPS| API["FastAPI on Railway, dev environment"]
    API -->|Login| AUTH[Supabase Auth]
    API -->|"Queries with the user's token"| DB[("PostgreSQL with RLS")]
    GH["GitHub, dev branch"] -->|Deploy| API
    GH -->|Migrations| DB
```

- **One repository:** `backend/`, `frontend/` (from milestone 3), `supabase/migrations/` and `docs/`, with `dev` and `main` branches.
- **Two permission layers:** FastAPI checks the role and returns a clear error, and RLS enforces the rule in the database.
- **User token:** the backend reads data with the signed-in user's token, so RLS applies to every query. The secret key bypasses RLS and is used only to create, update and deactivate users, after checking that the caller is an admin.
- **Multi-step actions:** saving a quote, opening a project or agreement, and creating visits run as PostgreSQL functions. Each one fully succeeds or fully fails.
- **Employee task updates:** a database trigger blocks changes to any field except `status` and `employee_note`.

### Direct access to Supabase

The Supabase project belongs to the student's account. **Table Editor**, **SQL Editor** and **Authentication** show the data at every stage. The dashboard uses owner access and ignores RLS, so employee permissions are tested through the API. Structure changes are made only through migrations.

Connection details are stored in `backend/.env` and in Railway variables, never in Git. `DATABASE_URL` is used only for migrations, demo data and tests, not by the server.

### Endpoints

| Path | Methods | Access | Requirement |
|---|---|---|---|
| `/health` | GET | Public | Section 10 |
| `/auth/login` | POST | Public | FR-1 |
| `/me` | GET | Any user | FR-1 |
| `/users`, `/users/{id}` | GET list, POST, PATCH | Admin | FR-2 |
| `/customers`, `/customers/{id}` | GET, POST, PATCH | Admin; employee reads by assignment | FR-3 |
| `/requests`, `/requests/{id}` | GET, POST, PATCH | Admin | FR-4 |
| `/price-items`, `/price-items/{id}` | GET list, POST, PATCH | Admin | FR-5 |
| `/garden-plans`, `/garden-plans/{id}` | GET, POST, PATCH | Admin; employee reads by assignment | FR-6 |
| `/garden-plans/{id}/send`, `/approve`, `/reject` | POST | Admin | FR-6, FR-9 |
| `/quotes`, `/quotes/{id}` | GET, POST, PATCH | Admin | FR-7, FR-8 |
| `/quotes/{id}/send`, `/approve`, `/reject` | POST | Admin | FR-9 |
| `/quotes/{id}/project` | POST | Admin | FR-10 |
| `/quotes/{id}/agreement` | POST | Admin | FR-11 |
| `/projects`, `/projects/{id}` | GET, PATCH | Admin; employee reads by assignment | FR-10 |
| `/agreements`, `/agreements/{id}` | GET, PATCH | Admin | FR-11 |
| `/agreements/generate-visits` | POST | Admin | FR-12 |
| `/tasks`, `/tasks/{id}` | GET, POST, PATCH | Admin; employee has limited access | FR-13, FR-14 |

## 10. Non-functional requirements

| Area | Requirement |
|---|---|
| Security | RLS is on for all tables. Secrets are kept in environment variables only, never in Git. |
| Privacy | Demo data only. Logs do not include passwords, tokens or customer details. |
| Observability | `/health` checks the server and the database. JSON logs include request ID, path, status and duration. |
| Tests | `pytest` covers calculations, business rules, the API, permissions and database constraints. |
| Permission tests | The same data is requested as an admin, two employees and a deactivated user, including directly against the database. |
| Database | Every structure change is a migration. |
| Language | Data and business error messages are in Hebrew. Code is in English. |

## 11. Sample scenario

**Request:** a customer in Kfar Saba wants a garden in a 60 m² yard with an irrigation system. Her budget is ILS 12,000 including VAT. The system classifies the garden as large.

**Plan:** 12 m² of paving, 40 m² of planting with drip irrigation and an 8 m² flower bed with sprinklers.

| Item | Quantity | Unit price | Total (ILS) |
|---|---:|---:|---:|
| Trees | 2 | 350 | 700 |
| Flowers | 60 | 12 | 720 |
| Shrubs | 24 | 45 | 1,080 |
| Climbers | 4 | 60 | 240 |
| Large pot | 2 | 220 | 440 |
| Planter box | 3 | 80 | 240 |
| Large rock | 4 | 250 | 1,000 |
| Small rock | 20 | 40 | 800 |
| Tile paving | 12 m² | 220 | 2,640 |
| Drip irrigation | 40 m² | 25 | 1,000 |
| Sprinkler | 2 | 90 | 180 |
| Irrigation pipe | 35 m | 12 | 420 |
| **Subtotal** | | | **9,460.00** |
| Discount 5% | | | -473.00 |
| **Before VAT** | | | **8,987.00** |
| VAT 18% | | | 1,617.66 |
| **Total** | | | **10,604.66** |

The quote is ILS 1,395.34 under budget, so there is no warning. With a budget of ILS 10,000, the warning would show ILS 604.66 over.

**What happens next**

1. The customer approves the plan. Opening a project fails, because the budget is not approved yet.
2. The customer approves the budget. Avi opens a project and five tasks are created.
3. Avi assigns the irrigation task to Yossi. Yossi sees the address and the plan, without prices. Dana does not see the task.
4. After setup, the customer asks for maintenance: two visits a month for ILS 450 before VAT, which is ILS 531 including VAT **[Assumption]**.
5. After budget approval an agreement is opened. Avi creates the month's visits and gets two tasks. Running it again creates nothing.

This scenario is also the acceptance test for milestone 2.

## 12. Work plan up to milestone 2

| Stage | Work | Done when |
|---|---|---|
| 0 | PRD approval, first ADR, GitHub, Supabase and Railway accounts | Instructor approval, and a Supabase project in the student's account |
| 1 | Repository structure, basic FastAPI server, `/health` and logs | The server and a first test run locally |
| 2 | Migrations for all tables and constraints, demo data | The tables and data are visible in Table Editor |
| 3 | Login, roles, RLS and the task trigger | Permission tests pass for every type of user |
| 4 | Customers, requests, price list, plans and quotes | The calculation in section 11 is matched exactly |
| 5 | Approvals, projects, agreements and tasks | The scenario in section 11 passes through the API |
| 6 | Deployment to the Railway `dev` environment | `/health` and the scenario pass against the cloud address |

**Stop here.** The frontend, the production environment and AI start only after separate approval.

ADR candidates: enforcing RLS through the user's token, and keeping amounts in separate tables.

## 13. Demo data and risks

**Demo data:** 3 users (Avi, Yossi and Dana; employee names are an **[Assumption]**), 15 customers in the Sharon area, 25 requests of both types and all garden sizes, 18 price items, 18 quotes, 6 projects and 5 agreements. Setup budgets are mostly ILS 5,000–20,000 **[Assumption]**.

| Risk | Response |
|---|---|
| The missing transcript contradicts this document | Obtain it, or get the instructor's approval to work without it |
| An employee sees prices | Separate tables, RLS and automated permission tests |
| Misuse of the secret key bypasses permissions | The key is used in one module, for user management only |
| Scope grows | Stop at milestone 2; additions move to a later milestone |
| Cloud and API costs | Check account terms and set a spending limit before deployment |

## 14. Assumptions and open questions for Avi

None of these block the build. Until there is an answer, the assumption applies.

| # | Question | Current assumption |
|---|---|---|
| 1 | What are the real prices and units? | The values in section 5.1 |
| 2 | Does the price include labor, or is labor a separate line? | Includes supply and installation |
| 3 | Does garden size affect the price? | No, only the classification |
| 4 | Is "medium small" one pot or two sizes? | Two items: medium and small |
| 5 | Are items missing, such as soil, an irrigation controller or waste removal? | Not included; Avi can add items |
| 6 | Is there a fee for a garden plan that was not approved? | No |
| 7 | Does the business charge VAT, and at what rate? | Yes, 18% |
| 8 | Does the customer's stated budget include VAT? | Yes |
| 9 | What is the usual setup budget range? | ILS 5,000–20,000 |
| 10 | Does maintenance need budget approval only? | Yes |
| 11 | What does a maintenance visit include? | Pruning, weeding, fertilizing and an irrigation check |
| 12 | What are the fixed setup stages? | The five tasks in section 7.1 |
| 13 | Is a full month charged when an agreement starts mid-month? | Yes, with all visits of that month |
| 14 | What are the employees' names? | Yossi and Dana |
