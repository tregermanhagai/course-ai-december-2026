"""Business endpoints. The rules themselves are enforced in the database (supabase/migrations)."""

from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.core import Admin, CurrentUser, User
from app.schemas import (AgreementCreate, AgreementPatch, Approval, Category, CustomerCreate, CustomerPatch,
                         GenerateVisits, PlanCreate, PlanPatch, PriceItemCreate, PriceItemPatch, ProjectCreate,
                         ProjectPatch, QuoteContent, QuoteCreate, RequestCreate, RequestPatch, TaskCreate, TaskPatch,
                         TaskStatus, WorkType)

router = APIRouter()


def page(limit: Annotated[int, Query(ge=1, le=200)] = 100, offset: Annotated[int, Query(ge=0)] = 0) -> dict:
    return {"limit": limit, "offset": offset}


Page = Annotated[dict, Depends(page)]


def where(**filters) -> dict:
    return {name: f"eq.{value}" for name, value in filters.items() if value is not None}


# ---------- Customers ----------

@router.get("/customers", tags=["Customers"])
async def list_customers(user: User, paging: Page, search: Annotated[str | None, Query(max_length=100)] = None):
    """Search by name or phone."""
    params = {"order": "full_name,id", **paging}
    if search:
        # Quoted, so commas and brackets in the text cannot change the filter.
        text = search.strip().replace("\\", "\\\\").replace('"', '\\"')
        params["or"] = f'(full_name.ilike."*{text}*",phone.ilike."*{text}*")'
    return await user.db.list("customers", params)


@router.get("/customers/{id}", tags=["Customers"])
async def get_customer(id: UUID, user: User):
    return await user.db.get("customers", id)


@router.post("/customers", status_code=201, tags=["Customers"])
async def create_customer(body: CustomerCreate, user: Admin):
    return await user.db.insert("customers", body.data())


@router.patch("/customers/{id}", tags=["Customers"])
async def update_customer(id: UUID, body: CustomerPatch, user: Admin):
    return await user.db.update("customers", id, body.data())


# ---------- Requests ----------

@router.get("/requests", tags=["Requests"])
async def list_requests(user: Admin, paging: Page, type: WorkType | None = None,
                        size_category: Literal["small", "medium", "large"] | None = None, open_only: bool = False):
    """Oldest first."""
    params = {"order": "created_at,id", **paging, **where(type=type, size_category=size_category)}
    if open_only:
        params["status"] = "in.(new,in_progress)"
    return await user.db.list("requests", params)


@router.get("/requests/{id}", tags=["Requests"])
async def get_request(id: UUID, user: Admin):
    return await user.db.get("requests", id)


@router.post("/requests", status_code=201, tags=["Requests"])
async def create_request(body: RequestCreate, user: Admin):
    return await user.db.insert("requests", body.data())


@router.patch("/requests/{id}", tags=["Requests"])
async def update_request(id: UUID, body: RequestPatch, user: Admin):
    return await user.db.update("requests", id, body.data())


# ---------- Price list ----------

@router.get("/price-items", tags=["Price list"])
async def list_price_items(user: Admin, paging: Page, category: Category | None = None):
    return await user.db.list("price_items", {"order": "category,name", **paging, **where(category=category)})


@router.post("/price-items", status_code=201, tags=["Price list"])
async def create_price_item(body: PriceItemCreate, user: Admin):
    return await user.db.insert("price_items", body.data())


@router.patch("/price-items/{id}", tags=["Price list"])
async def update_price_item(id: UUID, body: PriceItemPatch, user: Admin):
    return await user.db.update("price_items", id, body.data())


# ---------- Garden plans ----------

@router.get("/garden-plans", tags=["Garden plans"])
async def list_plans(user: User, paging: Page, request_id: UUID | None = None):
    return await user.db.list("garden_plans", {"order": "created_at.desc,id", **paging,
                                               **where(request_id=request_id)})


@router.get("/garden-plans/{id}", tags=["Garden plans"])
async def get_plan(id: UUID, user: User):
    return await user.db.get("garden_plans", id)


@router.post("/garden-plans", status_code=201, tags=["Garden plans"])
async def create_plan(body: PlanCreate, user: Admin):
    """Creates the next version for the request."""
    return await user.db.insert("garden_plans", body.data())


@router.patch("/garden-plans/{id}", tags=["Garden plans"])
async def update_plan(id: UUID, body: PlanPatch, user: Admin):
    return await user.db.update("garden_plans", id, body.data())


@router.post("/garden-plans/{id}/send", tags=["Garden plans"])
async def send_plan(id: UUID, user: Admin):
    return await user.db.update("garden_plans", id, {"status": "sent"})


@router.post("/garden-plans/{id}/approve", tags=["Garden plans"])
async def approve_plan(id: UUID, body: Approval, user: Admin):
    return await user.db.update("garden_plans", id, {"status": "approved", **body.data()})


@router.post("/garden-plans/{id}/reject", tags=["Garden plans"])
async def reject_plan(id: UUID, user: Admin):
    return await user.db.update("garden_plans", id, {"status": "rejected"})


# ---------- Quotes ----------

async def load_quote(user: CurrentUser, quote_id) -> dict:
    quote = await user.db.get("quotes", quote_id, "*,items:quote_items(*),request:requests(budget_ils)")
    quote["items"].sort(key=lambda item: item["position"])
    budget = quote.pop("request")["budget_ils"]
    over = Decimal(str(quote["total"])) - Decimal(str(budget)) if budget is not None else Decimal(0)
    # BR-7: a warning only, the quote is not blocked.
    quote["budget_warning"] = f"ההצעה חורגת מתקציב הלקוח ב־{over:,.2f} ש״ח" if over > 0 else None
    return quote


@router.get("/quotes", tags=["Quotes"])
async def list_quotes(user: Admin, paging: Page, request_id: UUID | None = None):
    return await user.db.list("quotes", {"order": "created_at.desc,id", **paging, **where(request_id=request_id)})


@router.get("/quotes/{id}", tags=["Quotes"])
async def get_quote(id: UUID, user: Admin):
    return await load_quote(user, id)


@router.post("/quotes", status_code=201, tags=["Quotes"])
async def create_quote(body: QuoteCreate, user: Admin):
    """Creates the next version for the request. Totals are calculated in the database."""
    data = body.data()
    quote_id = await user.db.rpc(
        "save_quote", {"p_quote_id": None, "p_request_id": data.pop("request_id"), "p_data": data})
    return await load_quote(user, quote_id)


@router.patch("/quotes/{id}", tags=["Quotes"])
async def replace_quote(id: UUID, body: QuoteContent, user: Admin):
    """Replaces the whole content of a draft."""
    await user.db.rpc("save_quote", {"p_quote_id": str(id), "p_request_id": None, "p_data": body.data()})
    return await load_quote(user, id)


@router.post("/quotes/{id}/send", tags=["Quotes"])
async def send_quote(id: UUID, user: Admin):
    return await user.db.update("quotes", id, {"status": "sent"})


@router.post("/quotes/{id}/approve", tags=["Quotes"])
async def approve_quote(id: UUID, body: Approval, user: Admin):
    return await user.db.update("quotes", id, {"status": "approved", **body.data()})


@router.post("/quotes/{id}/reject", tags=["Quotes"])
async def reject_quote(id: UUID, user: Admin):
    return await user.db.update("quotes", id, {"status": "rejected"})


# ---------- Projects ----------

@router.post("/quotes/{id}/project", status_code=201, tags=["Projects"])
async def open_project(id: UUID, body: ProjectCreate, user: Admin):
    """Needs both customer approvals: garden plan and budget (BR-1)."""
    project_id = await user.db.rpc("open_project", {"p_quote_id": str(id),
                                                    "p_start_date": body.data().get("start_date")})
    return await user.db.get("projects", project_id)


@router.get("/projects", tags=["Projects"])
async def list_projects(user: User, paging: Page):
    return await user.db.list("projects", {"order": "created_at.desc,id", **paging})


@router.get("/projects/{id}", tags=["Projects"])
async def get_project(id: UUID, user: User):
    return await user.db.get("projects", id)


@router.patch("/projects/{id}", tags=["Projects"])
async def update_project(id: UUID, body: ProjectPatch, user: Admin):
    return await user.db.update("projects", id, body.data())


# ---------- Maintenance agreements ----------

@router.post("/quotes/{id}/agreement", status_code=201, tags=["Maintenance agreements"])
async def open_agreement(id: UUID, body: AgreementCreate, user: Admin):
    agreement_id = await user.db.rpc("open_agreement", {"p_quote_id": str(id), "p_start_date": str(body.start_date)})
    return await user.db.get("maintenance_agreements", agreement_id)


@router.post("/agreements/generate-visits", tags=["Maintenance agreements"])
async def generate_visits(body: GenerateVisits, user: Admin):
    """Creates the visits of one month. Running it again adds nothing (BR-9)."""
    return {"created": await user.db.rpc("generate_visits", {"p_month": f"{body.month}-01"})}


@router.get("/agreements", tags=["Maintenance agreements"])
async def list_agreements(user: Admin, paging: Page):
    return await user.db.list("maintenance_agreements", {"order": "created_at.desc,id", **paging})


@router.get("/agreements/{id}", tags=["Maintenance agreements"])
async def get_agreement(id: UUID, user: Admin):
    return await user.db.get("maintenance_agreements", id)


@router.patch("/agreements/{id}", tags=["Maintenance agreements"])
async def update_agreement(id: UUID, body: AgreementPatch, user: Admin):
    return await user.db.update("maintenance_agreements", id, body.data())


# ---------- Tasks ----------

@router.get("/tasks", tags=["Tasks"])
async def list_tasks(user: User, paging: Page, project_id: UUID | None = None, agreement_id: UUID | None = None,
                     status: TaskStatus | None = None):
    """An employee gets only their own tasks."""
    return await user.db.list("tasks", {
        "order": "due_date.asc.nullslast,sort_order,id", **paging,
        **where(project_id=project_id, agreement_id=agreement_id, status=status)})


@router.get("/tasks/{id}", tags=["Tasks"])
async def get_task(id: UUID, user: User):
    return await user.db.get("tasks", id, "*,customer:customers(full_name,phone,address,access_notes)")


@router.post("/tasks", status_code=201, tags=["Tasks"])
async def create_task(body: TaskCreate, user: Admin):
    """customer_id is filled in by a database trigger."""
    return await user.db.insert("tasks", body.data())


@router.patch("/tasks/{id}", tags=["Tasks"])
async def update_task(id: UUID, body: TaskPatch, user: User):
    return await user.db.update("tasks", id, body.data())
