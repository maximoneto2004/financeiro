"""Pydantic response models."""

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict

from app.modules.finance.models import (
    AccountType,
    CategoryKind,
    CategorySource,
    InternalStatus,
    OwnerType,
    Source,
    TransactionStatus,
)

Day = date  # alias: a field named `date` shadows the type inside some models


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class FinanceInfoOut(BaseModel):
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
    currency: str = "BRL"
    balance_original_cents: int | None = None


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
    currency: str = "BRL"
    original_amount_cents: int | None = None
    description: str
    raw_description: str | None
    category_id: int | None
    category_source: CategorySource
    provider_category: str | None
    source: Source
    status: TransactionStatus
    is_internal_transfer: bool
    internal_status: InternalStatus | None
    transfer_pair_id: int | None
    notes: str | None
    installment_number: int | None = None
    installment_total: int | None = None
    provider_date: Day | None = None


class TransactionPage(BaseModel):
    items: list[TransactionOut]
    total: int
    income_cents: int
    expense_cents: int


class TransactionUpdate(BaseModel):
    category_id: int | None = None
    notes: str | None = None
    is_internal_transfer: bool | None = None


class RuleSuggestion(BaseModel):
    pattern: str
    category_id: int
    matches: int


class TransactionUpdateOut(BaseModel):
    transaction: TransactionOut
    rule_suggestion: RuleSuggestion | None = None


class BulkCategory(BaseModel):
    ids: list[int]
    category_id: int


class TransferPairOut(BaseModel):
    """A detected pair, or a single side when the other account is not synced (e.g. Inter PJ)."""

    outflow: TransactionOut | None
    inflow: TransactionOut | None


class RuleIn(BaseModel):
    pattern: str
    is_regex: bool = False
    field: str = "description"
    category_id: int
    priority: int = 100
    active: bool = True


class RuleOut(ORMModel):
    id: int
    pattern: str
    is_regex: bool
    field: str
    category_id: int
    priority: int
    active: bool


class RuleCreateOut(BaseModel):
    rule: RuleOut
    applied: int


class MonthSummaryOut(BaseModel):
    month: str
    owner: str
    income_cents: int
    expense_cents: int
    transaction_count: int
