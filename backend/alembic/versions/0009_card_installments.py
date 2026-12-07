"""card installments

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-07 21:40:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("transactions") as batch_op:
        batch_op.add_column(sa.Column("provider_date", sa.Date(), nullable=True))
        batch_op.add_column(sa.Column("installment_number", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("installment_total", sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("transactions") as batch_op:
        batch_op.drop_column("installment_total")
        batch_op.drop_column("installment_number")
        batch_op.drop_column("provider_date")
