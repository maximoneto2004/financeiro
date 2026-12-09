"""slim hub: tasks get their own module

The habits, nutrition, life goals, documents and journal modules were removed from the code.
Their tables are left untouched in the database (nothing is lost; they are simply unused).
The to-do list moves from habits_tasks to tasks_items.

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-09 12:30:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("habits_tasks") as batch_op:
        batch_op.drop_index("ix_habits_tasks_due_date")
    op.rename_table("habits_tasks", "tasks_items")
    with op.batch_alter_table("tasks_items") as batch_op:
        batch_op.create_index("ix_tasks_items_due_date", ["due_date"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table("tasks_items") as batch_op:
        batch_op.drop_index("ix_tasks_items_due_date")
    op.rename_table("tasks_items", "habits_tasks")
    with op.batch_alter_table("habits_tasks") as batch_op:
        batch_op.create_index("ix_habits_tasks_due_date", ["due_date"], unique=False)
