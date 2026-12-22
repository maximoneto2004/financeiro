"""foreign currencies: account and transaction currency, original amounts

amount_cents and balance_cents stay in BRL (every report sums them). Accounts in another
currency (e.g. Wise USD) keep their own figures in balance_original_cents; transactions made in
another currency keep theirs in original_amount_cents, with `currency` naming it.

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-22 12:30:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("accounts") as batch_op:
        batch_op.add_column(
            sa.Column("currency", sa.String(3), nullable=False, server_default="BRL")
        )
        batch_op.add_column(sa.Column("balance_original_cents", sa.BigInteger(), nullable=True))
    with op.batch_alter_table("transactions") as batch_op:
        batch_op.add_column(
            sa.Column("currency", sa.String(3), nullable=False, server_default="BRL")
        )
        batch_op.add_column(sa.Column("original_amount_cents", sa.BigInteger(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("transactions") as batch_op:
        batch_op.drop_column("original_amount_cents")
        batch_op.drop_column("currency")
    with op.batch_alter_table("accounts") as batch_op:
        batch_op.drop_column("balance_original_cents")
        batch_op.drop_column("currency")
