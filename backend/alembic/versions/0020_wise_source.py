"""wise: new account/transaction source for the Wise API

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-22 13:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD = ("pluggy", "inter_api", "file", "manual")
NEW = (*OLD, "wise_api")
TABLES = (("accounts", "account_source"), ("transactions", "transaction_source"))


def _enum(values: tuple[str, ...], name: str) -> sa.Enum:
    return sa.Enum(*values, name=name, native_enum=False, create_constraint=True, length=20)


def _change(values_from: tuple[str, ...], values_to: tuple[str, ...]) -> None:
    for table, name in TABLES:
        with op.batch_alter_table(table, recreate="always") as batch_op:
            batch_op.alter_column(
                "source",
                existing_type=_enum(values_from, name),
                type_=_enum(values_to, name),
                existing_nullable=False,
            )


def upgrade() -> None:
    _change(OLD, NEW)


def downgrade() -> None:
    _change(NEW, OLD)
