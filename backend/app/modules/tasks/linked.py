"""Tasks that belong to another module (e.g. the weekly invoices of Finance).

The owning module says which tasks should exist with `sync_linked_tasks`; ticking one on the
to-do list goes back to it through `Module.on_linked_task`. Keys look like
"<module>:<subject>:<id>", so the first part names the owner.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.tasks.models import Task


@dataclass(frozen=True)
class LinkedTask:
    key: str
    title: str
    notes: str | None
    due_date: date
    link: str  # hash route of the page that owns it, e.g. "financas/notas"
    done_at: datetime | None = None


def sync_linked_tasks(session: Session, prefix: str, wanted: Iterable[LinkedTask]) -> None:
    """Make the tasks under `prefix` match `wanted`. Finished ones are never created again, so
    clearing the done list keeps them away."""
    existing = {
        t.source_key: t
        for t in session.scalars(select(Task).where(Task.source_key.startswith(prefix)))
    }
    for item in wanted:
        task = existing.pop(item.key, None)
        if task is None:
            if item.done_at is not None:
                continue
            task = Task(source_key=item.key, priority=1)
            session.add(task)
        task.title, task.notes = item.title, item.notes
        task.due_date, task.link = item.due_date, item.link
        task.done_at = item.done_at
    for leftover in existing.values():
        session.delete(leftover)
    session.flush()
