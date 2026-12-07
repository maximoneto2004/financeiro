"""Pydantic response models."""

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict

from app.models import AccountType, CategoryKind, OwnerType, Source


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class HealthOut(BaseModel):
    status: str
    version: str
    database: str
    pluggy_configured: bool
    whatsapp_configured: bool
    demo_data: bool


class AccountOut(ORMModel):
    id: int
    institution: str
    name: str
    type: AccountType
    owner_type: OwnerType
    source: Source
    active: bool
    balance_cents: int | None
    balance_updated_at: datetime | None


class CategoryOut(ORMModel):
    id: int
    name: str
    parent_id: int | None
    color: str
    icon: str | None
    kind: CategoryKind


class TransactionOut(ORMModel):
    id: int
    account_id: int
    date: date
    amount_cents: int
    description: str
    category_id: int | None
    provider_category: str | None
    source: Source
    is_internal_transfer: bool
    notes: str | None


class MonthSummaryOut(BaseModel):
    month: str
    owner: str
    income_cents: int
    expense_cents: int
    transaction_count: int
