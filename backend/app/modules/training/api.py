"""Training API: exercises, workouts with sets, progress per exercise, records, goals, medals."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

from app import clock
from app.api.deps import SessionDep
from app.modules.training import stats
from app.modules.training.models import Exercise, LoadGoal, Workout, WorkoutSet
from app.modules.training.seed import clear_demo, has_demo

router = APIRouter(prefix="/api/training", tags=["training"])


# -- exercises ----------------------------------------------------------------------------------


class ExerciseIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    muscle_group: str = Field(default="Outros", max_length=40)
    bodyweight: bool = False
    notes: str | None = None
    active: bool = True


class ExerciseOut(ExerciseIn):
    id: int
    workouts: int = 0
    last_date: date | None = None


@router.get("/exercises", response_model=list[ExerciseOut])
def list_exercises(session: SessionDep) -> list[ExerciseOut]:
    usage = {
        ex_id: (count, last)
        for ex_id, count, last in session.execute(
            select(
                WorkoutSet.exercise_id,
                func.count(func.distinct(WorkoutSet.workout_id)),
                func.max(Workout.date),
            )
            .join(Workout)
            .group_by(WorkoutSet.exercise_id)
        )
    }
    out = []
    for ex in session.scalars(select(Exercise).order_by(Exercise.muscle_group, Exercise.name)):
        count, last = usage.get(ex.id, (0, None))
        out.append(
            ExerciseOut(
                id=ex.id,
                name=ex.name,
                muscle_group=ex.muscle_group,
                bodyweight=ex.bodyweight,
                notes=ex.notes,
                active=ex.active,
                workouts=count,
                last_date=last,
            )
        )
    return out


@router.post("/exercises", response_model=ExerciseOut, status_code=201)
def create_exercise(body: ExerciseIn, session: SessionDep) -> ExerciseOut:
    ex = Exercise(**body.model_dump() | {"name": body.name.strip()})
    session.add(ex)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(409, "Já existe um exercício com esse nome") from exc
    return ExerciseOut(id=ex.id, **body.model_dump() | {"name": ex.name})


@router.put("/exercises/{exercise_id}", response_model=ExerciseOut)
def update_exercise(exercise_id: int, body: ExerciseIn, session: SessionDep) -> ExerciseOut:
    ex = session.get(Exercise, exercise_id)
    if ex is None:
        raise HTTPException(404, "Exercício não encontrado")
    for key, value in body.model_dump().items():
        setattr(ex, key, value.strip() if key == "name" else value)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(409, "Já existe um exercício com esse nome") from exc
    return ExerciseOut(id=ex.id, **body.model_dump() | {"name": ex.name})


class PointOut(BaseModel):
    date: date
    workout_id: int
    top_weight_g: int
    top_reps: int
    best_e1rm_g: int
    volume_g: int
    sets: int


class RecordOut(BaseModel):
    kind: str
    label: str
    exercise_id: int
    exercise: str
    date: date
    workout_id: int
    value: int
    detail: str


class ProgressOut(BaseModel):
    exercise: ExerciseOut
    points: list[PointOut]
    records: list[RecordOut]
    best_weight_g: int
    best_e1rm_g: int


@router.get("/exercises/{exercise_id}/progress", response_model=ProgressOut)
def exercise_progress(exercise_id: int, session: SessionDep) -> ProgressOut:
    ex = session.get(Exercise, exercise_id)
    if ex is None:
        raise HTTPException(404, "Exercício não encontrado")
    points = stats.exercise_history(session, exercise_id)
    recs = [r for r in stats.records(session) if r.exercise_id == exercise_id]
    return ProgressOut(
        exercise=ExerciseOut(
            id=ex.id,
            name=ex.name,
            muscle_group=ex.muscle_group,
            bodyweight=ex.bodyweight,
            notes=ex.notes,
            active=ex.active,
            workouts=len(points),
            last_date=points[-1].date if points else None,
        ),
        points=[PointOut.model_validate(p, from_attributes=True) for p in points],
        records=[RecordOut.model_validate(r, from_attributes=True) for r in recs],
        best_weight_g=max((p.top_weight_g for p in points), default=0),
        best_e1rm_g=max((p.best_e1rm_g for p in points), default=0),
    )


# -- workouts -----------------------------------------------------------------------------------


class SetIn(BaseModel):
    exercise_id: int
    reps: int = Field(ge=0, le=1000)
    weight_g: int = Field(default=0, ge=0, le=1_000_000)
    rpe_x10: int | None = Field(default=None, ge=10, le=100)
    warmup: bool = False


class SetOut(SetIn):
    id: int
    position: int
    exercise: str


class WorkoutIn(BaseModel):
    date: date
    title: str = Field(default="Treino", max_length=100)
    notes: str | None = None
    duration_min: int | None = Field(default=None, ge=0, le=600)
    sets: list[SetIn] = Field(default_factory=list)


class WorkoutOut(BaseModel):
    id: int
    date: date
    title: str
    notes: str | None
    duration_min: int | None
    demo: bool
    sets: list[SetOut]
    volume_g: int
    exercises: int


class SavedOut(BaseModel):
    workout: WorkoutOut
    new_records: list[RecordOut]


def _out(w: Workout) -> WorkoutOut:
    sets = [
        SetOut(
            id=s.id,
            position=s.position,
            exercise=s.exercise.name,
            exercise_id=s.exercise_id,
            reps=s.reps,
            weight_g=s.weight_g,
            rpe_x10=s.rpe_x10,
            warmup=s.warmup,
        )
        for s in w.sets
    ]
    working = [s for s in w.sets if not s.warmup]
    return WorkoutOut(
        id=w.id,
        date=w.date,
        title=w.title,
        notes=w.notes,
        duration_min=w.duration_min,
        demo=w.demo,
        sets=sets,
        volume_g=sum(s.weight_g * s.reps for s in working),
        exercises=len({s.exercise_id for s in w.sets}),
    )


def _load(session: SessionDep, workout_id: int) -> Workout:
    w = session.scalar(
        select(Workout)
        .options(selectinload(Workout.sets).selectinload(WorkoutSet.exercise))
        .where(Workout.id == workout_id)
    )
    if w is None:
        raise HTTPException(404, "Treino não encontrado")
    return w


@router.get("/workouts", response_model=list[WorkoutOut])
def list_workouts(session: SessionDep, limit: int = 30, offset: int = 0) -> list[WorkoutOut]:
    stmt = (
        select(Workout)
        .options(selectinload(Workout.sets).selectinload(WorkoutSet.exercise))
        .order_by(Workout.date.desc(), Workout.id.desc())
        .offset(offset)
        .limit(min(limit, 200))
    )
    return [_out(w) for w in session.scalars(stmt)]


@router.get("/workouts/{workout_id}", response_model=WorkoutOut)
def get_workout(workout_id: int, session: SessionDep) -> WorkoutOut:
    return _out(_load(session, workout_id))


def _apply(session: SessionDep, workout: Workout, body: WorkoutIn) -> None:
    if not any(s.reps > 0 for s in body.sets):
        raise HTTPException(422, "Registre pelo menos uma série com repetições")
    known = set(session.scalars(select(Exercise.id)))
    if any(s.exercise_id not in known for s in body.sets):
        raise HTTPException(422, "Exercício desconhecido")
    workout.date = body.date
    workout.title = body.title.strip() or "Treino"
    workout.notes = (body.notes or "").strip() or None
    workout.duration_min = body.duration_min
    workout.sets.clear()
    session.flush()
    for position, s in enumerate(body.sets):
        workout.sets.append(WorkoutSet(position=position, **s.model_dump()))


def _saved(session: SessionDep, workout: Workout, before: set[tuple[str, int, date]]) -> SavedOut:
    session.commit()
    fresh = [
        r
        for r in stats.records(session)
        if r.workout_id == workout.id and (r.kind, r.exercise_id, r.date) not in before
    ]
    stats.goal_statuses(session, clock.today())
    session.commit()
    return SavedOut(
        workout=_out(_load(session, workout.id)),
        new_records=[RecordOut.model_validate(r, from_attributes=True) for r in fresh],
    )


def _record_keys(session: SessionDep) -> set[tuple[str, int, date]]:
    return {(r.kind, r.exercise_id, r.date) for r in stats.records(session)}


@router.post("/workouts", response_model=SavedOut, status_code=201)
def create_workout(body: WorkoutIn, session: SessionDep) -> SavedOut:
    if not any(s.reps > 0 for s in body.sets):
        raise HTTPException(422, "Registre pelo menos uma série com repetições")
    if has_demo(session):
        clear_demo(session)  # the first real workout replaces the demonstration
    before = _record_keys(session)
    workout = Workout()
    session.add(workout)
    _apply(session, workout, body)
    return _saved(session, workout, before)


@router.put("/workouts/{workout_id}", response_model=SavedOut)
def update_workout(workout_id: int, body: WorkoutIn, session: SessionDep) -> SavedOut:
    workout = _load(session, workout_id)
    before = _record_keys(session)
    _apply(session, workout, body)
    workout.demo = False
    return _saved(session, workout, before)


@router.delete("/workouts/{workout_id}", status_code=204)
def delete_workout(workout_id: int, session: SessionDep) -> None:
    session.delete(_load(session, workout_id))
    session.commit()


@router.get("/workouts/last/{title}", response_model=WorkoutOut | None)
def last_by_title(title: str, session: SessionDep) -> WorkoutOut | None:
    """The latest workout with this title, to repeat it as a template."""
    w = session.scalar(
        select(Workout)
        .options(selectinload(Workout.sets).selectinload(WorkoutSet.exercise))
        .where(func.lower(Workout.title) == title.strip().lower())
        .order_by(Workout.date.desc(), Workout.id.desc())
        .limit(1)
    )
    return _out(w) if w else None


# -- overview, goals, settings ------------------------------------------------------------------


class StreakOut(BaseModel):
    current_weeks: int
    best_weeks: int
    this_week: int
    target: int


class MedalOut(BaseModel):
    key: str
    name: str
    description: str
    earned: bool
    progress: int


class GoalOut(BaseModel):
    id: int
    exercise_id: int
    exercise: str
    target_weight_g: int
    target_reps: int
    best_g: int
    share: int
    achieved_at: date | None


class WeekOut(BaseModel):
    week: date
    workouts: int
    volume_g: int


class MuscleShare(BaseModel):
    muscle_group: str
    sets: int
    volume_g: int


class OverviewOut(BaseModel):
    streak: StreakOut
    total_workouts: int
    total_volume_g: int
    month_workouts: int
    recent: list[WorkoutOut]
    records: list[RecordOut]
    medals: list[MedalOut]
    goals: list[GoalOut]
    weeks: list[WeekOut]
    muscle_split: list[MuscleShare]
    titles: list[str]
    demo: bool


@router.get("/overview", response_model=OverviewOut)
def overview(session: SessionDep) -> OverviewOut:
    today = clock.today()
    workouts = stats.load_workouts(session)
    recs = stats.records(session, workouts)
    streak = stats.streak(workouts, stats.weekly_target(session), today)
    totals = stats.totals(workouts, len(recs), streak.best_weeks)
    goals = stats.goal_statuses(session, today)
    session.commit()
    weeks: list[WeekOut] = []
    start = stats.week_start(today)
    for i in range(11, -1, -1):
        week = start.fromordinal(start.toordinal() - 7 * i)
        in_week = [w for w in workouts if stats.week_start(w.date) == week]
        weeks.append(
            WeekOut(
                week=week,
                workouts=len(in_week),
                volume_g=sum(s.weight_g * s.reps for w in in_week for s in w.sets if not s.warmup),
            )
        )
    split: dict[str, MuscleShare] = {}
    since = today.fromordinal(today.toordinal() - 29)
    for w in workouts:
        if w.date < since:
            continue
        for s in w.sets:
            if s.warmup:
                continue
            group = s.exercise.muscle_group or "Outros"
            share = split.setdefault(group, MuscleShare(muscle_group=group, sets=0, volume_g=0))
            share.sets += 1
            share.volume_g += s.weight_g * s.reps
    titles: list[str] = []
    for w in reversed(workouts):
        if w.title not in titles:
            titles.append(w.title)
    return OverviewOut(
        streak=StreakOut.model_validate(streak, from_attributes=True),
        total_workouts=totals.workouts,
        total_volume_g=totals.volume_g,
        month_workouts=sum(
            1 for w in workouts if (w.date.year, w.date.month) == (today.year, today.month)
        ),
        recent=list_workouts(session, limit=8),
        records=[RecordOut.model_validate(r, from_attributes=True) for r in recs[:10]],
        medals=[MedalOut.model_validate(m, from_attributes=True) for m in stats.medals(totals)],
        goals=[GoalOut.model_validate(g, from_attributes=True) for g in goals],
        weeks=weeks,
        muscle_split=sorted(split.values(), key=lambda m: -m.sets),
        titles=titles[:10],
        demo=any(w.demo for w in workouts),
    )


class GoalIn(BaseModel):
    exercise_id: int
    target_weight_g: int = Field(gt=0, le=1_000_000)
    target_reps: int = Field(default=1, ge=1, le=100)


@router.post("/goals", response_model=GoalOut, status_code=201)
def create_goal(body: GoalIn, session: SessionDep) -> GoalOut:
    if session.get(Exercise, body.exercise_id) is None:
        raise HTTPException(422, "Exercício desconhecido")
    goal = LoadGoal(**body.model_dump())
    session.add(goal)
    session.flush()
    status = next(g for g in stats.goal_statuses(session, clock.today()) if g.id == goal.id)
    session.commit()
    return GoalOut.model_validate(status, from_attributes=True)


@router.delete("/goals/{goal_id}", status_code=204)
def delete_goal(goal_id: int, session: SessionDep) -> None:
    goal = session.get(LoadGoal, goal_id)
    if goal is not None:
        session.delete(goal)
        session.commit()


class SettingsIn(BaseModel):
    weekly_target: int = Field(ge=1, le=14)


@router.put("/settings", response_model=SettingsIn)
def update_settings(body: SettingsIn, session: SessionDep) -> SettingsIn:
    stats.set_weekly_target(session, body.weekly_target)
    session.commit()
    return body
