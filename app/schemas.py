from datetime import date
from pydantic import BaseModel, ConfigDict, Field


class CategoryCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    monthly_budget_cents: int = Field(..., ge=0)


class CategoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    monthly_budget_cents: int


class TransactionCreate(BaseModel):
    category_id: int = Field(..., gt=0)
    amount_cents: int = Field(..., gt=0)
    note: str | None = Field(default=None, max_length=255)
    occurred_on: date


class TransactionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    category_id: int
    amount_cents: int
    note: str | None
    occurred_on: date


class BudgetSummaryItem(BaseModel):
    category_id: int
    category_name: str
    monthly_budget_cents: int
    spent_cents: int
    remaining_cents: int