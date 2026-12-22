"""note on receipts added by hand (e.g. the account the money went to)

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-22 16:40:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0023"
down_revision: str | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("invoice_manual_receipts") as batch_op:
        batch_op.add_column(sa.Column("note", sa.String(length=100), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("invoice_manual_receipts") as batch_op:
        batch_op.drop_column("note")
