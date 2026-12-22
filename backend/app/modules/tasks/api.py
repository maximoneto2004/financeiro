"""Tasks API: a to-do list with due dates, priorities and done/undone."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, select

from app import clock
from app.api.deps import SessionDep
from app.config import get_settings
from app.modules import enabled_modules
from app.modules.tasks.models import Task

router = APIRouter(prefix="/api/tasks", tags=["tasks"])


class TaskIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    notes: str | None = None
    due_date: date | None = None
    priority: int = Field(default=1, ge=0, le=2)


class TaskOut(TaskIn):
    id: int
    done: bool
    done_at: datetime | None
    created_at: datetime
    overdue: bool
    link: str | None  # set when another module owns the task: page that explains it


def _task_out(task: Task, today: date) -> TaskOut:
    return TaskOut(
        id=task.id,
        title=task.title,
        notes=task.notes,
        due_date=task.due_date,
        priority=task.priority,
        done=task.done_at is not None,
        done_at=task.done_at,
        created_at=task.created_at,
        overdue=task.done_at is None and task.due_date is not None and task.due_date < today,
        link=task.link,
    )


@router.get("", response_model=list[TaskOut])
def list_tasks(session: SessionDep, status: str = "open") -> list[TaskOut]:
    """status: open | done (last 30 days) | all."""
    today = clock.today()
    query = select(Task)
    if status == "open":
        query = query.where(Task.done_at.is_(None))
    elif status == "done":
        since = datetime.now(UTC) - timedelta(days=30)
        query = query.where(Task.done_at.is_not(None), Task.done_at >= since)
    tasks = list(session.scalars(query))
    # open first; then by due date (none last), priority, age
    tasks.sort(
        key=lambda t: (
            t.done_at is not None,
            t.due_date is None,
            t.due_date or date.max,
            -t.priority,
            t.created_at,
        )
    )
    if status == "done":
        tasks.sort(key=lambda t: t.done_at or t.created_at, reverse=True)
    return [_task_out(t, today) for t in tasks]


def _get_task(session: SessionDep, task_id: int) -> Task:
    task = session.get(Task, task_id)
    if task is None:
        raise HTTPException(404, "Tarefa não encontrada")
    return task


def _get_own_task(session: SessionDep, task_id: int) -> Task:
    """A task the user may edit or delete: not one kept by another module."""
    task = _get_task(session, task_id)
    if task.source_key:
        raise HTTPException(409, "Esta tarefa é automática; mude os dados na página dela")
    return task


@router.post("", response_model=TaskOut, status_code=201)
def create_task(body: TaskIn, session: SessionDep) -> TaskOut:
    task = Task(**body.model_dump() | {"title": body.title.strip()})
    session.add(task)
    session.commit()
    return _task_out(task, clock.today())


@router.put("/{task_id}", response_model=TaskOut)
def update_task(task_id: int, body: TaskIn, session: SessionDep) -> TaskOut:
    task = _get_own_task(session, task_id)
    for key, value in body.model_dump().items():
        setattr(task, key, value)
    task.title = task.title.strip()
    session.commit()
    return _task_out(task, clock.today())


class DoneIn(BaseModel):
    done: bool


@router.post("/{task_id}/done", response_model=TaskOut)
def set_done(task_id: int, body: DoneIn, session: SessionDep) -> TaskOut:
    task = _get_task(session, task_id)
    task.done_at = datetime.now(UTC) if body.done else None
    if task.source_key:
        owner = task.source_key.split(":")[0]
        for module in enabled_modules(get_settings()):
            if module.key == owner and module.on_linked_task:
                module.on_linked_task(session, task.source_key, body.done)
    session.commit()
    return _task_out(task, clock.today())


@router.delete("/{task_id}", status_code=204)
def delete_task(task_id: int, session: SessionDep) -> Response:
    session.delete(_get_own_task(session, task_id))
    session.commit()
    return Response(status_code=204)


@router.post("/clear-done", status_code=204)
def clear_done(session: SessionDep) -> Response:
    session.execute(delete(Task).where(Task.done_at.is_not(None)))
    session.commit()
    return Response(status_code=204)
