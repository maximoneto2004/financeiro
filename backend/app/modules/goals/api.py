"""Life goals API."""

from __future__ import annotations

import unicodedata
from datetime import date

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app import clock
from app.api.deps import SessionDep
from app.modules.goals.models import Checkpoint, Goal, GoalKind, GoalStatus, Milestone
from app.modules.goals.progress import progress
from app.modules.goals.seed import clear_demo

router = APIRouter(prefix="/api/goals", tags=["goals"])

AREAS = ["Saúde", "Carreira", "Finanças", "Relacionamentos", "Aprendizado", "Pessoal", "Viagem"]


class MilestoneOut(BaseModel):
    id: int
    title: str
    done_on: date | None


class CheckpointOut(BaseModel):
    id: int
    day: date
    value: float
    note: str | None


class GoalIn(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    area: str = Field(default="Pessoal", min_length=1, max_length=40)
    why: str | None = None
    kind: GoalKind = GoalKind.MILESTONES
    start_value: float | None = None
    target_value: float | None = None
    unit: str | None = Field(default=None, max_length=20)
    target_date: date | None = None
    milestones: list[str] = Field(default_factory=list)  # only used when creating


class GoalOut(BaseModel):
    id: int
    title: str
    area: str
    why: str | None
    kind: GoalKind
    start_value: float | None
    target_value: float | None
    current_value: float | None
    unit: str | None
    target_date: date | None
    status: GoalStatus
    done_on: date | None
    created_on: date
    demo: bool
    milestones: list[MilestoneOut]
    checkpoints: list[CheckpointOut]
    share: float
    expected: float | None
    pace: str
    days_left: int | None


def _out(goal: Goal) -> GoalOut:
    p = progress(goal, clock.today())
    return GoalOut(
        id=goal.id,
        title=goal.title,
        area=goal.area,
        why=goal.why,
        kind=GoalKind(goal.kind),
        start_value=goal.start_value,
        target_value=goal.target_value,
        current_value=goal.current_value,
        unit=goal.unit,
        target_date=goal.target_date,
        status=GoalStatus(goal.status),
        done_on=goal.done_on,
        created_on=goal.created_on,
        demo=goal.demo,
        milestones=[
            MilestoneOut(id=m.id, title=m.title, done_on=m.done_on) for m in goal.milestones
        ],
        checkpoints=[
            CheckpointOut(id=c.id, day=c.date, value=c.value, note=c.note) for c in goal.checkpoints
        ],
        share=round(p.share, 4),
        expected=None if p.expected is None else round(p.expected, 4),
        pace=p.pace,
        days_left=p.days_left,
    )


def _get(session: SessionDep, goal_id: int) -> Goal:
    goal = session.get(Goal, goal_id)
    if goal is None:
        raise HTTPException(404, "Meta não encontrada")
    return goal


def _plain(text: str) -> str:
    return "".join(
        c
        for c in unicodedata.normalize("NFKD", text.strip().lower())
        if not unicodedata.combining(c)
    )


def _area(session: SessionDep, area: str) -> str:
    """Reuse an existing or standard area when only case/accents differ ("saude" -> "Saúde")."""
    known = AREAS + list(session.scalars(select(Goal.area).distinct()))
    match = next((a for a in known if _plain(a) == _plain(area)), None)
    return match or area.strip()[:1].upper() + area.strip()[1:]


def _validate(body: GoalIn) -> None:
    if body.kind == GoalKind.NUMBER and (body.start_value is None or body.target_value is None):
        raise HTTPException(422, "Informe o valor inicial e o valor alvo")
    if body.kind == GoalKind.NUMBER and body.start_value == body.target_value:
        raise HTTPException(422, "O valor alvo precisa ser diferente do inicial")


@router.get("/areas")
def areas(session: SessionDep) -> list[str]:
    used = set(session.scalars(select(Goal.area).distinct()))
    return AREAS + sorted(used - set(AREAS))


@router.get("", response_model=list[GoalOut])
def list_goals(session: SessionDep) -> list[GoalOut]:
    goals = session.scalars(
        select(Goal)
        .options(selectinload(Goal.milestones), selectinload(Goal.checkpoints))
        .order_by(Goal.position, Goal.id)
    )
    return [_out(g) for g in goals]


@router.post("", response_model=GoalOut, status_code=201)
def create_goal(body: GoalIn, session: SessionDep) -> GoalOut:
    _validate(body)
    clear_demo(session)
    last = session.scalar(select(func.max(Goal.position))) or 0
    data = body.model_dump(exclude={"milestones"})
    goal = Goal(
        **data
        | {"title": body.title.strip(), "kind": body.kind.value, "area": _area(session, body.area)},
        current_value=body.start_value,
        created_on=clock.today(),
        position=last + 1,
    )
    goal.milestones = [
        Milestone(title=t.strip(), position=i)
        for i, t in enumerate(m for m in body.milestones if m.strip())
    ]
    session.add(goal)
    session.commit()
    return _out(goal)


@router.put("/{goal_id}", response_model=GoalOut)
def update_goal(goal_id: int, body: GoalIn, session: SessionDep) -> GoalOut:
    _validate(body)
    goal = _get(session, goal_id)
    for key, value in body.model_dump(exclude={"milestones"}).items():
        setattr(goal, key, value)
    goal.kind = body.kind.value
    goal.title = goal.title.strip()
    goal.area = _area(session, body.area)
    if goal.kind == GoalKind.NUMBER and goal.current_value is None:
        goal.current_value = goal.start_value
    session.commit()
    return _out(goal)


class StatusIn(BaseModel):
    status: GoalStatus


@router.post("/{goal_id}/status", response_model=GoalOut)
def set_status(goal_id: int, body: StatusIn, session: SessionDep) -> GoalOut:
    goal = _get(session, goal_id)
    goal.status = body.status.value
    goal.done_on = clock.today() if body.status is GoalStatus.DONE else None
    session.commit()
    return _out(goal)


@router.delete("/{goal_id}", status_code=204)
def delete_goal(goal_id: int, session: SessionDep) -> Response:
    session.delete(_get(session, goal_id))
    session.commit()
    return Response(status_code=204)


class MilestoneIn(BaseModel):
    title: str = Field(min_length=1, max_length=160)


@router.post("/{goal_id}/milestones", response_model=GoalOut, status_code=201)
def add_milestone(goal_id: int, body: MilestoneIn, session: SessionDep) -> GoalOut:
    goal = _get(session, goal_id)
    goal.milestones.append(Milestone(title=body.title.strip(), position=len(goal.milestones)))
    session.commit()
    return _out(goal)


class MilestoneDoneIn(BaseModel):
    done: bool


def _milestone(session: SessionDep, goal_id: int, milestone_id: int) -> Milestone:
    m = session.get(Milestone, milestone_id)
    if m is None or m.goal_id != goal_id:
        raise HTTPException(404, "Etapa não encontrada")
    return m


@router.post("/{goal_id}/milestones/{milestone_id}/done", response_model=GoalOut)
def toggle_milestone(
    goal_id: int, milestone_id: int, body: MilestoneDoneIn, session: SessionDep
) -> GoalOut:
    m = _milestone(session, goal_id, milestone_id)
    m.done_on = clock.today() if body.done else None
    goal = m.goal
    _auto_complete(goal)
    session.commit()
    return _out(goal)


@router.delete("/{goal_id}/checkpoints/{checkpoint_id}", response_model=GoalOut)
def delete_checkpoint(goal_id: int, checkpoint_id: int, session: SessionDep) -> GoalOut:
    goal = _get(session, goal_id)
    cp = next((c for c in goal.checkpoints if c.id == checkpoint_id), None)
    if cp is None:
        raise HTTPException(404, "Registro não encontrado")
    goal.checkpoints.remove(cp)
    session.flush()
    goal.current_value = (
        max(goal.checkpoints, key=lambda c: (c.date, c.id)).value
        if goal.checkpoints
        else goal.start_value
    )
    _auto_complete(goal)
    session.commit()
    return _out(goal)


@router.delete("/{goal_id}/milestones/{milestone_id}", response_model=GoalOut)
def delete_milestone(goal_id: int, milestone_id: int, session: SessionDep) -> GoalOut:
    m = _milestone(session, goal_id, milestone_id)
    goal = m.goal
    goal.milestones.remove(m)
    session.commit()
    return _out(goal)


class ValueIn(BaseModel):
    value: float
    day: date | None = None
    note: str | None = Field(default=None, max_length=200)


@router.post("/{goal_id}/value", response_model=GoalOut)
def record_value(goal_id: int, body: ValueIn, session: SessionDep) -> GoalOut:
    goal = _get(session, goal_id)
    if goal.kind != GoalKind.NUMBER:
        raise HTTPException(422, "Só metas numéricas recebem valores")
    day = body.day or clock.today()
    goal.checkpoints.append(Checkpoint(date=day, value=body.value, note=body.note))
    session.flush()
    goal.current_value = max(goal.checkpoints, key=lambda c: (c.date, c.id)).value
    _auto_complete(goal)
    session.commit()
    return _out(goal)


def _auto_complete(goal: Goal) -> None:
    """Finishing the last milestone or reaching the number completes the goal (and undoing
    it reopens a goal that was completed this way)."""
    if goal.status not in (GoalStatus.ACTIVE, GoalStatus.DONE):
        return
    p = progress(goal, clock.today()) if goal.status == GoalStatus.ACTIVE else None
    if goal.status == GoalStatus.ACTIVE and p and p.share >= 1 and goal.kind != GoalKind.SINGLE:
        goal.status = GoalStatus.DONE
        goal.done_on = clock.today()
    elif goal.status == GoalStatus.DONE and goal.kind != GoalKind.SINGLE:
        goal.status = GoalStatus.ACTIVE  # re-evaluate without the forced 100%
        if progress(goal, clock.today()).share >= 1:
            goal.status = GoalStatus.DONE
        else:
            goal.done_on = None
