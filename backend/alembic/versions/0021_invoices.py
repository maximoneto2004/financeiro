"""invoices: invoice control for Wise receipts and tasks linked to other modules

Revision ID: 0021
Revises: 0020
Create Date: 2026-12-22 15:30:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0021"
down_revision: str | None = "0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "invoice_receipts",
        sa.Column("transaction_id", sa.Integer(), nullable=False),
        sa.Column("skipped", sa.Boolean(), nullable=False),
        sa.Column("issued_at", sa.DateTime(), nullable=True),
        sa.Column("sent_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["transaction_id"], ["transactions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("transaction_id"),
    )
    with op.batch_alter_table("tasks_items") as batch_op:
        batch_op.add_column(sa.Column("source_key", sa.String(length=100), nullable=True))
        batch_op.add_column(sa.Column("link", sa.String(length=100), nullable=True))
        batch_op.create_index("ix_tasks_items_source_key", ["source_key"], unique=True)


def downgrade() -> None:
    with op.batch_alter_table("tasks_items") as batch_op:
        batch_op.drop_index("ix_tasks_items_source_key")
        batch_op.drop_column("link")
        batch_op.drop_column("source_key")
    op.drop_table("invoice_receipts")
