"""Habits API: habits with daily check-ins and streaks, plus a to-do list."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select

from app import clock
from app.api.deps import SessionDep
from app.modules.habits import stats
from app.modules.habits.models import ALL_DAYS, CheckIn, Habit, Task
from app.modules.habits.seed import clear_demo

router = APIRouter(prefix="/api/habits", tags=["habits"])


# -- habits -------------------------------------------------------------------------------------


class HabitIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    icon: str = Field(default="✅", max_length=8)
    target: int = Field(default=1, ge=1, le=100)
    unit: str | None = Field(default=None, max_length=20)
    days_mask: int = Field(default=ALL_DAYS, ge=1, le=ALL_DAYS)
    active: bool = True


class HabitOut(HabitIn):
    id: int
    position: int
    demo: bool
    created_on: date
    scheduled_today: bool
    count_today: int
    done_today: bool
    streak: int
    best_streak: int
    rate_30d: int | None
    last_days: list[int]  # counts for the last 7 days, oldest first; -1 = not scheduled


def _out(habit: Habit, counts: dict[date, int], today: date) -> HabitOut:
    s = stats.habit_stats(habit, counts, today)
    week = [today - timedelta(days=i) for i in range(6, -1, -1)]
    return HabitOut(
        id=habit.id,
        name=habit.name,
        icon=habit.icon,
        target=habit.target,
        unit=habit.unit,
        days_mask=habit.days_mask,
        active=habit.active,
        position=habit.position,
        demo=habit.demo,
        created_on=habit.created_on,
        scheduled_today=habit.scheduled(today),
        count_today=s.count_today,
        done_today=s.done_today,
        streak=s.streak,
        best_streak=s.best_streak,
        rate_30d=s.rate_30d,
        last_days=[counts.get(d, 0) if habit.scheduled(d) else -1 for d in week],
    )


def _load(session: SessionDep, habits: list[Habit]) -> list[HabitOut]:
    today = clock.today()
    first = min((h.created_on for h in habits), default=today)
    counts = stats.counts_by_day(
        session, [h.id for h in habits], first - timedelta(days=400), today
    )
    return [_out(h, counts[h.id], today) for h in habits]


@router.get("/habits", response_model=list[HabitOut])
def list_habits(session: SessionDep, include_inactive: bool = False) -> list[HabitOut]:
    query = select(Habit).order_by(Habit.position, Habit.id)
    if not include_inactive:
        query = query.where(Habit.active.is_(True))
    return _load(session, list(session.scalars(query)))


def _get(session: SessionDep, habit_id: int) -> Habit:
    habit = session.get(Habit, habit_id)
    if habit is None:
        raise HTTPException(404, "Hábito não encontrado")
    return habit


@router.post("/habits", response_model=HabitOut, status_code=201)
def create_habit(body: HabitIn, session: SessionDep) -> HabitOut:
    clear_demo(session)
    last = session.scalar(select(func.max(Habit.position))) or 0
    habit = Habit(
        **body.model_dump() | {"name": body.name.strip()},
        position=last + 1,
        created_on=clock.today(),
    )
    session.add(habit)
    session.commit()
    return _load(session, [habit])[0]


@router.put("/habits/{habit_id}", response_model=HabitOut)
def update_habit(habit_id: int, body: HabitIn, session: SessionDep) -> HabitOut:
    habit = _get(session, habit_id)
    for key, value in body.model_dump().items():
        setattr(habit, key, value)
    habit.name = habit.name.strip()
    session.commit()
    return _load(session, [habit])[0]


@router.delete("/habits/{habit_id}", status_code=204)
def delete_habit(habit_id: int, session: SessionDep) -> Response:
    session.delete(_get(session, habit_id))
    session.commit()
    return Response(status_code=204)


class OrderIn(BaseModel):
    ids: list[int]


@router.post("/habits/order", status_code=204)
def reorder(body: OrderIn, session: SessionDep) -> Response:
    for position, habit_id in enumerate(body.ids):
        habit = session.get(Habit, habit_id)
        if habit:
            habit.position = position
    session.commit()
    return Response(status_code=204)


class CheckInIn(BaseModel):
    day: date | None = None  # default today
    count: int = Field(ge=0, le=1000)


@router.put("/habits/{habit_id}/checkin", response_model=HabitOut)
def set_checkin(habit_id: int, body: CheckInIn, session: SessionDep) -> HabitOut:
    """Set the count for a day (0 removes the check-in)."""
    habit = _get(session, habit_id)
    today = clock.today()
    day = body.day or today
    if day > today:
        raise HTTPException(422, "Não dá para marcar um dia que ainda não chegou")
    row = session.scalar(select(CheckIn).where(CheckIn.habit_id == habit.id, CheckIn.date == day))
    if body.count == 0:
        if row:
            session.delete(row)
    elif row:
        row.count = body.count
    else:
        session.add(CheckIn(habit_id=habit.id, date=day, count=body.count))
        if day < habit.created_on:
            habit.created_on = day  # backfilling extends the habit's history
    session.commit()
    return _load(session, [habit])[0]


class HistoryOut(BaseModel):
    habit_id: int
    days: list[tuple[date, int, bool]]  # (day, count, scheduled)


@router.get("/habits/{habit_id}/history", response_model=HistoryOut)
def history(habit_id: int, session: SessionDep, days: int = 91) -> HistoryOut:
    habit = _get(session, habit_id)
    today = clock.today()
    start = today - timedelta(days=max(1, min(days, 400)) - 1)
    counts = stats.counts_by_day(session, [habit.id], start, today)[habit.id]
    out = []
    day = start
    while day <= today:
        out.append((day, counts.get(day, 0), habit.scheduled(day) and day >= habit.created_on))
        day += timedelta(days=1)
    return HistoryOut(habit_id=habit.id, days=out)


# -- tasks --------------------------------------------------------------------------------------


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
    )


@router.get("/tasks", response_model=list[TaskOut])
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


@router.post("/tasks", response_model=TaskOut, status_code=201)
def create_task(body: TaskIn, session: SessionDep) -> TaskOut:
    task = Task(**body.model_dump() | {"title": body.title.strip()})
    session.add(task)
    session.commit()
    return _task_out(task, clock.today())


@router.put("/tasks/{task_id}", response_model=TaskOut)
def update_task(task_id: int, body: TaskIn, session: SessionDep) -> TaskOut:
    task = _get_task(session, task_id)
    for key, value in body.model_dump().items():
        setattr(task, key, value)
    task.title = task.title.strip()
    session.commit()
    return _task_out(task, clock.today())


class DoneIn(BaseModel):
    done: bool


@router.post("/tasks/{task_id}/done", response_model=TaskOut)
def set_done(task_id: int, body: DoneIn, session: SessionDep) -> TaskOut:
    task = _get_task(session, task_id)
    task.done_at = datetime.now(UTC) if body.done else None
    session.commit()
    return _task_out(task, clock.today())


@router.delete("/tasks/{task_id}", status_code=204)
def delete_task(task_id: int, session: SessionDep) -> Response:
    session.delete(_get_task(session, task_id))
    session.commit()
    return Response(status_code=204)


@router.post("/tasks/clear-done", status_code=204)
def clear_done(session: SessionDep) -> Response:
    session.execute(delete(Task).where(Task.done_at.is_not(None)))
    session.commit()
    return Response(status_code=204)
