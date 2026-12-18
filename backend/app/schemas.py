from datetime import date
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints, model_validator

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]
Money = Annotated[Decimal, Field(ge=0, le=9_999_999, decimal_places=2)]
Positive = Annotated[Decimal, Field(gt=0, le=99_999, decimal_places=2)]
Percent = Annotated[Decimal, Field(ge=0, le=100, decimal_places=2)]

WorkType = Literal["setup", "maintenance"]
Source = Literal["phone", "telegram", "email", "other"]
Category = Literal["plants", "pots", "rockery", "paving", "irrigation", "lawn"]
Unit = Literal["unit", "sqm", "meter"]
TaskStatus = Literal["todo", "in_progress", "done", "cancelled"]


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")

    def data(self) -> dict:
        """Only the fields the caller sent, ready for JSON."""
        return self.model_dump(mode="json", exclude_unset=True)


class Login(Body):
    email: EmailStr
    password: str = Field(min_length=1, max_length=200)


class UserCreate(Body):
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    full_name: Text


class UserPatch(Body):
    full_name: Text = None
    is_active: bool = None


class CustomerCreate(Body):
    full_name: Text
    phone: Text
    address: Text
    email: EmailStr | None = None
    access_notes: Text | None = None


class CustomerPatch(Body):
    full_name: Text = None
    phone: Text = None
    address: Text = None
    email: EmailStr | None = None
    access_notes: Text | None = None


class RequestCreate(Body):
    customer_id: UUID
    type: WorkType
    source: Source
    description: Text
    area_sqm: Positive | None = None
    budget_ils: Money | None = None

    @model_validator(mode="after")
    def setup_needs_area(self):
        if self.type == "setup" and self.area_sqm is None:
            raise ValueError("area_sqm is required for a setup request")
        return self


class RequestPatch(Body):
    source: Source = None
    description: Text = None
    area_sqm: Positive | None = None
    budget_ils: Money | None = None
    status: Literal["in_progress", "lost"] = None


class PriceItemCreate(Body):
    category: Category
    name: Text
    unit: Unit
    unit_price: Money


class PriceItemPatch(Body):
    category: Category = None
    name: Text = None
    unit: Unit = None
    unit_price: Money = None
    is_active: bool = None


class PlanCreate(Body):
    request_id: UUID
    description: Text
    area_sqm: Positive


class PlanPatch(Body):
    description: Text = None
    area_sqm: Positive = None


class Approval(Body):
    approved_at: date
    approval_method: Literal["phone", "message", "email", "meeting"]


class QuoteItem(Body):
    price_item_id: UUID
    quantity: Positive
    unit_price: Money | None = Field(None, description="Overrides the price list, for this quote only")


class QuoteContent(Body):
    """Setup: garden_plan_id and items. Maintenance: monthly_price and visits_per_month."""

    garden_plan_id: UUID | None = None
    items: list[QuoteItem] | None = None
    monthly_price: Money | None = None
    visits_per_month: int | None = Field(None, ge=1, le=31)
    discount_pct: Percent = Decimal(0)
    vat_rate: Percent = Decimal(18)


class QuoteCreate(QuoteContent):
    request_id: UUID


class ProjectCreate(Body):
    start_date: date | None = None


class ProjectPatch(Body):
    status: Literal["planned", "active", "completed", "cancelled"] = None
    start_date: date | None = None
    end_date: date | None = None


class AgreementCreate(Body):
    start_date: date


class AgreementPatch(Body):
    status: Literal["active", "paused", "ended"] = None
    end_date: date | None = None


class GenerateVisits(Body):
    month: str = Field(pattern=r"^20\d\d-(0[1-9]|1[0-2])$", examples=["2027-01"])


class TaskCreate(Body):
    project_id: UUID | None = None
    agreement_id: UUID | None = None
    title: Text
    instructions: Text | None = None
    assigned_to: UUID | None = None
    due_date: date | None = None

    @model_validator(mode="after")
    def one_parent(self):
        if (self.project_id is None) == (self.agreement_id is None):
            raise ValueError("send exactly one of project_id, agreement_id")
        return self


class TaskPatch(Body):
    """An employee may change only status and employee_note."""

    title: Text = None
    instructions: Text | None = None
    assigned_to: UUID | None = None
    due_date: date | None = None
    status: TaskStatus = None
    employee_note: Text | None = None
