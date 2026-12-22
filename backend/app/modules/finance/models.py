"""ORM models. Money is always stored as integer cents; negative amounts are outflows."""

from __future__ import annotations

import enum
from datetime import UTC, date, datetime
from datetime import date as Day  # for columns declared after a field named "date"

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base, UTCDateTime


def utcnow() -> datetime:
    return datetime.now(UTC)


def _enum(cls: type[enum.Enum], name: str) -> Enum:
    return Enum(
        cls,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=20,
        values_callable=lambda members: [m.value for m in members],
    )


class AccountType(enum.StrEnum):
    CHECKING = "checking"
    CREDIT_CARD = "credit_card"
    SAVINGS = "savings"


class OwnerType(enum.StrEnum):
    PF = "PF"
    PJ = "PJ"


class Source(enum.StrEnum):
    PLUGGY = "pluggy"
    INTER_API = "inter_api"
    FILE = "file"
    MANUAL = "manual"
    WISE_API = "wise_api"


class CategoryKind(enum.StrEnum):
    EXPENSE = "expense"
    INCOME = "income"
    TRANSFER = "transfer"


class TransactionStatus(enum.StrEnum):
    PENDING = "pending"
    POSTED = "posted"


class CategorySource(enum.StrEnum):
    """Which layer set a transaction's category (user edits are never overwritten by syncs)."""

    USER = "user"
    RULE = "rule"
    PROVIDER = "provider"
    DEFAULT = "default"


class InternalStatus(enum.StrEnum):
    """How a transaction got (or lost) its internal-transfer mark."""

    AUTO = "auto"  # detected by the heuristic or the provider category; awaiting review
    CONFIRMED = "confirmed"  # the user confirmed it
    REJECTED = "rejected"  # the user undid it; never auto-marked again


class SyncStatus(enum.StrEnum):
    RUNNING = "running"
    SUCCESS = "success"
    PARTIAL = "partial"
    ERROR = "error"
    SKIPPED = "skipped"


class Account(Base):
    __tablename__ = "accounts"

    id: Mapped[int] = mapped_column(primary_key=True)
    external_id: Mapped[str | None] = mapped_column(String(100), unique=True)
    institution: Mapped[str] = mapped_column(String(100))
    name: Mapped[str] = mapped_column(String(150))
    type: Mapped[AccountType] = mapped_column(_enum(AccountType, "account_type"))
    owner_type: Mapped[OwnerType] = mapped_column(_enum(OwnerType, "owner_type"))
    source: Mapped[Source] = mapped_column(_enum(Source, "account_source"))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    number: Mapped[str | None] = mapped_column(String(50))
    provider_item_id: Mapped[str | None] = mapped_column(String(100))
    balance_cents: Mapped[int | None] = mapped_column(BigInteger)  # always BRL
    # ISO code of the account's own currency. For non-BRL accounts balance_cents is converted by
    # PTAX and the account's own figure is kept in balance_original_cents.
    currency: Mapped[str] = mapped_column(String(3), default="BRL", server_default="BRL")
    balance_original_cents: Mapped[int | None] = mapped_column(BigInteger)
    balance_updated_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    # True once the user edits owner_type, so syncs stop guessing PF/PJ for this account.
    owner_locked: Mapped[bool] = mapped_column(Boolean, default=False)
    # The user renamed the account or institution: syncs keep their labels.
    labels_locked: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")

    transactions: Mapped[list[Transaction]] = relationship(back_populates="account")


class Category(Base):
    __tablename__ = "categories"
    __table_args__ = (UniqueConstraint("name", "parent_id", name="uq_categories_name_parent"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id", ondelete="SET NULL"))
    color: Mapped[str] = mapped_column(String(7), default="#64748b")
    icon: Mapped[str | None] = mapped_column(String(50))
    kind: Mapped[CategoryKind] = mapped_column(_enum(CategoryKind, "category_kind"))

    parent: Mapped[Category | None] = relationship(remote_side=[id])


class Transaction(Base):
    __tablename__ = "transactions"

    id: Mapped[int] = mapped_column(primary_key=True)
    external_id: Mapped[str] = mapped_column(String(150), unique=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    date: Mapped[date] = mapped_column(Date, index=True)
    amount_cents: Mapped[int] = mapped_column(BigInteger)  # always BRL
    # Currency the transaction was made in. When not BRL, original_amount_cents holds the amount
    # in it (same sign as amount_cents).
    currency: Mapped[str] = mapped_column(String(3), default="BRL", server_default="BRL")
    original_amount_cents: Mapped[int | None] = mapped_column(BigInteger)
    description: Mapped[str] = mapped_column(String(255))
    raw_description: Mapped[str | None] = mapped_column(String(255))
    category_id: Mapped[int | None] = mapped_column(
        ForeignKey("categories.id", ondelete="SET NULL"), index=True
    )
    provider_category: Mapped[str | None] = mapped_column(String(100))
    source: Mapped[Source] = mapped_column(_enum(Source, "transaction_source"))
    is_internal_transfer: Mapped[bool] = mapped_column(Boolean, default=False)
    internal_status: Mapped[InternalStatus | None] = mapped_column(
        _enum(InternalStatus, "internal_status")
    )
    transfer_pair_id: Mapped[int | None] = mapped_column(
        ForeignKey("transactions.id", ondelete="SET NULL")
    )
    status: Mapped[TransactionStatus] = mapped_column(
        _enum(TransactionStatus, "transaction_status"), default=TransactionStatus.POSTED
    )
    # Card installments: Pluggy's own date (before re-dating) and the installment position.
    provider_date: Mapped[Day | None] = mapped_column(Date)
    installment_number: Mapped[int | None] = mapped_column(Integer)
    installment_total: Mapped[int | None] = mapped_column(Integer)
    category_source: Mapped[CategorySource] = mapped_column(
        _enum(CategorySource, "category_source"), default=CategorySource.DEFAULT
    )
    provider_id: Mapped[str | None] = mapped_column(String(150))
    provider_category_id: Mapped[str | None] = mapped_column(String(20))
    operation_type: Mapped[str | None] = mapped_column(String(50))
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, onupdate=utcnow)

    account: Mapped[Account] = relationship(back_populates="transactions")
    category: Mapped[Category | None] = relationship()


class Rule(Base):
    __tablename__ = "rules"

    id: Mapped[int] = mapped_column(primary_key=True)
    pattern: Mapped[str] = mapped_column(String(255))
    is_regex: Mapped[bool] = mapped_column(Boolean, default=False)
    field: Mapped[str] = mapped_column(String(50), default="description")
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id", ondelete="CASCADE"))
    priority: Mapped[int] = mapped_column(Integer, default=100)
    active: Mapped[bool] = mapped_column(Boolean, default=True)

    category: Mapped[Category] = relationship()


class Budget(Base):
    __tablename__ = "budgets"
    __table_args__ = (UniqueConstraint("category_id", "month", name="uq_budgets_category_month"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id", ondelete="CASCADE"))
    month: Mapped[str] = mapped_column(String(7))  # "YYYY-MM"
    limit_cents: Mapped[int] = mapped_column(BigInteger)

    category: Mapped[Category] = relationship()


class SyncRun(Base):
    __tablename__ = "sync_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    started_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    status: Mapped[SyncStatus] = mapped_column(_enum(SyncStatus, "sync_status"))
    items_synced: Mapped[int] = mapped_column(Integer, default=0)
    new_transactions: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text)


class PluggyItemState(Base):
    """Last known state of each configured Meu Pluggy item (used for expiry warnings)."""

    __tablename__ = "pluggy_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[str] = mapped_column(String(100), unique=True)
    connector_name: Mapped[str | None] = mapped_column(String(100))
    status: Mapped[str | None] = mapped_column(String(40))
    execution_status: Mapped[str | None] = mapped_column(String(40))
    error_code: Mapped[str | None] = mapped_column(String(60))
    consent_expires_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    last_updated_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    checked_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    last_synced_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    last_error: Mapped[str | None] = mapped_column(Text)


class RecurringIncome(Base):
    """Expected income that repeats every month (e.g. a fixed salary paid in USD)."""

    __tablename__ = "recurring_incomes"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    currency: Mapped[str] = mapped_column(String(3), default="BRL")  # BRL | USD
    amount_cents: Mapped[int] = mapped_column(BigInteger)  # in `currency`
    day_of_month: Mapped[int] = mapped_column(Integer)
    owner_type: Mapped[OwnerType] = mapped_column(_enum(OwnerType, "recurring_owner_type"))
    # Optional text that the incoming transaction description should contain.
    match_text: Mapped[str | None] = mapped_column(String(100))
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class MonthlyGoal(Base):
    """Spending cap and savings target. month=None is the default for every month."""

    __tablename__ = "monthly_goals"
    __table_args__ = (UniqueConstraint("month", name="uq_monthly_goals_month"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    month: Mapped[str | None] = mapped_column(String(7))
    max_spend_cents: Mapped[int | None] = mapped_column(BigInteger)
    save_target_cents: Mapped[int | None] = mapped_column(BigInteger)


class Fund(Base):
    """A savings pot (emergency fund, trip…). Its balance is the sum of its movements."""

    __tablename__ = "funds"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    target_cents: Mapped[int | None] = mapped_column(BigInteger)
    color: Mapped[str] = mapped_column(String(7), default="#0d9488")
    icon: Mapped[str | None] = mapped_column(String(20))
    active: Mapped[bool] = mapped_column(Boolean, default=True)

    movements: Mapped[list[FundMovement]] = relationship(
        back_populates="fund", cascade="all, delete-orphan"
    )


class FundMovement(Base):
    __tablename__ = "fund_movements"

    id: Mapped[int] = mapped_column(primary_key=True)
    fund_id: Mapped[int] = mapped_column(ForeignKey("funds.id", ondelete="CASCADE"), index=True)
    date: Mapped[date] = mapped_column(Date)
    amount_cents: Mapped[int] = mapped_column(BigInteger)  # negative = withdrawal
    note: Mapped[str | None] = mapped_column(String(200))

    fund: Mapped[Fund] = relationship(back_populates="movements")


class ManualAsset(Base):
    """Assets outside the synced accounts (investments elsewhere, cash, a car…)."""

    __tablename__ = "manual_assets"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    value_cents: Mapped[int] = mapped_column(BigInteger)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, onupdate=utcnow)


class NetWorthGoal(Base):
    """Gamified net-worth milestones (levels)."""

    __tablename__ = "net_worth_goals"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    target_cents: Mapped[int] = mapped_column(BigInteger)
    achieved_at: Mapped[date | None] = mapped_column(Date)


class NetWorthSnapshot(Base):
    __tablename__ = "net_worth_snapshots"

    id: Mapped[int] = mapped_column(primary_key=True)
    date: Mapped[date] = mapped_column(Date, unique=True)
    value_cents: Mapped[int] = mapped_column(BigInteger)


class InvoiceReceipt(Base):
    """Invoice progress of a Wise receipt. No row = nothing done yet."""

    __tablename__ = "invoice_receipts"

    transaction_id: Mapped[int] = mapped_column(
        ForeignKey("transactions.id", ondelete="CASCADE"), primary_key=True
    )
    skipped: Mapped[bool] = mapped_column(Boolean, default=False)  # needs no invoice
    issued_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    sent_at: Mapped[datetime | None] = mapped_column(UTCDateTime())  # to the accountant


class InvoiceManualReceipt(Base):
    """Money to invoice that came into an account the hub does not read. Kept out of
    `transactions` so it never counts as income twice."""

    __tablename__ = "invoice_manual_receipts"

    id: Mapped[int] = mapped_column(primary_key=True)
    date: Mapped[date] = mapped_column(Date)
    payer: Mapped[str] = mapped_column(String(150))
    note: Mapped[str | None] = mapped_column(String(100))  # e.g. the account it was paid into
    currency: Mapped[str] = mapped_column(String(3))
    original_amount_cents: Mapped[int | None] = mapped_column(BigInteger)  # None when BRL
    amount_cents: Mapped[int] = mapped_column(BigInteger)  # BRL
    skipped: Mapped[bool] = mapped_column(Boolean, default=False)
    issued_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    sent_at: Mapped[datetime | None] = mapped_column(UTCDateTime())


class InvoicePayer(Base):
    """Who the invoice is issued to (a client abroad). Filled in once, reused every week."""

    __tablename__ = "invoice_payers"

    key: Mapped[str] = mapped_column(String(150), primary_key=True)  # invoices.payer_key(name)
    legal_name: Mapped[str | None] = mapped_column(String(200))
    tax_id: Mapped[str | None] = mapped_column(String(60))
    no_tax_id: Mapped[bool] = mapped_column(Boolean, default=False)  # the client has none
    street: Mapped[str | None] = mapped_column(String(200))
    number: Mapped[str | None] = mapped_column(String(30))
    district: Mapped[str | None] = mapped_column(String(100))
    city: Mapped[str | None] = mapped_column(String(100))
    state: Mapped[str | None] = mapped_column(String(100))
    postal_code: Mapped[str | None] = mapped_column(String(30))
    country: Mapped[str | None] = mapped_column(String(100))
    email: Mapped[str | None] = mapped_column(String(200))
    service: Mapped[str | None] = mapped_column(Text)


class RecurringCharge(Base):
    """User choices about a detected recurring charge (detection itself is computed on the fly)."""

    __tablename__ = "recurring_charges"

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(120), unique=True)
    name: Mapped[str | None] = mapped_column(String(100))
    ignored: Mapped[bool] = mapped_column(Boolean, default=False)
