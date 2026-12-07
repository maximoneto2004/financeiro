"""Subset of Pluggy API payloads that Financeiro uses. Unknown fields are ignored."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class _Model(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)


class PluggyError(_Model):
    code: str | None = None
    message: str | None = None


class PluggyConnector(_Model):
    id: int | None = None
    name: str | None = None


class PluggyItem(_Model):
    id: str
    status: str
    executionStatus: str | None = None
    error: PluggyError | None = None
    consentExpiresAt: datetime | None = None
    lastUpdatedAt: datetime | None = None
    connector: PluggyConnector | None = None


class PluggyAccount(_Model):
    id: str
    itemId: str | None = None
    type: str  # BANK | CREDIT
    subtype: str | None = None  # CHECKING_ACCOUNT | SAVINGS_ACCOUNT | CREDIT_CARD
    name: str
    marketingName: str | None = None
    number: str | None = None
    balance: float | None = None
    currencyCode: str | None = None
    taxNumber: str | None = None
    owner: str | None = None


class CreditCardMetadata(_Model):
    installmentNumber: int | None = None
    totalInstallments: int | None = None
    billId: str | None = None


class PluggyTransaction(_Model):
    id: str
    accountId: str | None = None
    date: datetime
    description: str
    descriptionRaw: str | None = None
    amount: float
    amountInAccountCurrency: float | None = None
    currencyCode: str | None = None
    category: str | None = None
    categoryId: str | None = None
    type: str  # DEBIT (outflow) | CREDIT (inflow)
    status: str | None = None  # PENDING | POSTED
    operationType: str | None = None
    providerId: str | None = None
    creditCardMetadata: CreditCardMetadata | None = None


class AccountsPage(_Model):
    page: int = 1
    totalPages: int = 1
    results: list[PluggyAccount]


class TransactionsPage(_Model):
    results: list[PluggyTransaction]
    next: str | None = None
