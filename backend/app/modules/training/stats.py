"""Training analytics: estimated 1RM, per-exercise history, personal records, streaks, medals."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core_models import AppMeta
from app.modules.training.models import Exercise, LoadGoal, Workout, WorkoutSet

WEEKLY_TARGET_KEY = "training_weekly_target"
DEFAULT_WEEKLY_TARGET = 3


def e1rm(weight_g: int, reps: int) -> int:
    """Estimated one-rep max (Epley), in grams. Sets above 12 reps are poor estimates."""
    if reps <= 0 or weight_g <= 0:
        return 0
    if reps == 1:
        return weight_g
    return round(weight_g * (1 + min(reps, 12) / 30))


def week_start(day: date) -> date:
    return day - timedelta(days=day.weekday())


def weekly_target(session: Session) -> int:
    meta = session.get(AppMeta, WEEKLY_TARGET_KEY)
    try:
        return max(1, int(meta.value)) if meta else DEFAULT_WEEKLY_TARGET
    except ValueError:
        return DEFAULT_WEEKLY_TARGET


def set_weekly_target(session: Session, value: int) -> None:
    meta = session.get(AppMeta, WEEKLY_TARGET_KEY)
    if meta is None:
        session.add(AppMeta(key=WEEKLY_TARGET_KEY, value=str(value)))
    else:
        meta.value = str(value)


# -- per exercise -------------------------------------------------------------------------------


@dataclass
class DayPoint:
    date: date
    workout_id: int
    top_weight_g: int
    top_reps: int
    best_e1rm_g: int
    volume_g: int  # sum of weight x reps of working sets
    sets: int


@dataclass
class Record:
    kind: str  # weight | e1rm | volume | reps
    label: str
    exercise_id: int
    exercise: str
    date: date
    workout_id: int
    value: int  # grams, or reps for kind=reps
    detail: str


def _working(sets: list[WorkoutSet]) -> list[WorkoutSet]:
    return [s for s in sets if not s.warmup and s.reps > 0]


def _points(workouts: list[Workout]) -> dict[int, list[DayPoint]]:
    """Per exercise, one point per workout in date order."""
    out: dict[int, list[DayPoint]] = defaultdict(list)
    for w in sorted(workouts, key=lambda w: (w.date, w.id)):
        by_ex: dict[int, list[WorkoutSet]] = defaultdict(list)
        for s in _working(w.sets):
            by_ex[s.exercise_id].append(s)
        for ex_id, sets in by_ex.items():
            top = max(sets, key=lambda s: (s.weight_g, s.reps))
            out[ex_id].append(
                DayPoint(
                    date=w.date,
                    workout_id=w.id,
                    top_weight_g=top.weight_g,
                    top_reps=top.reps,
                    best_e1rm_g=max(e1rm(s.weight_g, s.reps) for s in sets),
                    volume_g=sum(s.weight_g * s.reps for s in sets),
                    sets=len(sets),
                )
            )
    return out


def load_workouts(session: Session, until: date | None = None) -> list[Workout]:
    stmt = select(Workout).options(selectinload(Workout.sets)).order_by(Workout.date, Workout.id)
    if until is not None:
        stmt = stmt.where(Workout.date <= until)
    return list(session.scalars(stmt))


def exercise_history(session: Session, exercise_id: int) -> list[DayPoint]:
    return _points(load_workouts(session)).get(exercise_id, [])


def records(session: Session, workouts: list[Workout] | None = None) -> list[Record]:
    """Every time a personal record was beaten (first sessions count as the baseline, not a PR).

    Bodyweight exercises (load is extra weight, often zero) track the most reps instead."""
    workouts = workouts if workouts is not None else load_workouts(session)
    names = {e.id: (e.name, e.bodyweight) for e in session.scalars(select(Exercise))}
    found: list[Record] = []
    for ex_id, points in _points(workouts).items():
        name, bodyweight = names.get(ex_id, ("?", False))
        best_weight = best_e1rm = best_volume = best_reps = 0
        for i, p in enumerate(points):
            first = i == 0
            if bodyweight and p.top_weight_g == 0:
                if p.top_reps > best_reps and not first:
                    found.append(
                        Record(
                            "reps",
                            "Mais repetições",
                            ex_id,
                            name,
                            p.date,
                            p.workout_id,
                            p.top_reps,
                            f"{p.top_reps} reps",
                        )
                    )
                best_reps = max(best_reps, p.top_reps)
                continue
            if p.top_weight_g > best_weight and not first:
                found.append(
                    Record(
                        "weight",
                        "Carga máxima",
                        ex_id,
                        name,
                        p.date,
                        p.workout_id,
                        p.top_weight_g,
                        f"{kg(p.top_weight_g)} x {p.top_reps}",
                    )
                )
            elif p.best_e1rm_g > best_e1rm and not first:
                found.append(
                    Record(
                        "e1rm",
                        "1RM estimado",
                        ex_id,
                        name,
                        p.date,
                        p.workout_id,
                        p.best_e1rm_g,
                        kg(p.best_e1rm_g),
                    )
                )
            if p.volume_g > best_volume and not first and p.volume_g > 0:
                found.append(
                    Record(
                        "volume",
                        "Volume no treino",
                        ex_id,
                        name,
                        p.date,
                        p.workout_id,
                        p.volume_g,
                        kg(p.volume_g),
                    )
                )
            best_weight = max(best_weight, p.top_weight_g)
            best_e1rm = max(best_e1rm, p.best_e1rm_g)
            best_volume = max(best_volume, p.volume_g)
    found.sort(key=lambda r: (r.date, r.workout_id), reverse=True)
    return found


def kg(grams: int) -> str:
    value = grams / 1000
    text = f"{value:,.1f}" if value % 1 else f"{value:,.0f}"
    return text.replace(",", "_").replace(".", ",").replace("_", ".") + " kg"


# -- streaks and medals -------------------------------------------------------------------------


@dataclass
class Streak:
    current_weeks: int  # consecutive weeks hitting the target (the running week counts if hit)
    best_weeks: int
    this_week: int
    target: int


def streak(workouts: list[Workout], target: int, today: date) -> Streak:
    per_week: dict[date, int] = defaultdict(int)
    for w in workouts:
        per_week[week_start(w.date)] += 1
    this_week = per_week.get(week_start(today), 0)
    best = run = 0
    if per_week:
        week = min(per_week)
        while week <= week_start(today):
            if per_week.get(week, 0) >= target:
                run += 1
                best = max(best, run)
            elif week != week_start(today):
                run = 0
            week += timedelta(days=7)
    current = run
    return Streak(current, best, this_week, target)


@dataclass(frozen=True)
class Medal:
    key: str
    name: str
    description: str
    earned: bool
    progress: int  # percent towards it


@dataclass
class Totals:
    workouts: int = 0
    volume_g: int = 0
    sets: int = 0
    records: int = 0
    best_streak: int = 0
    months: set[str] = field(default_factory=set)


MEDALS: tuple[tuple[str, str, str, str, int], ...] = (
    # key, name, description, metric, threshold
    ("first", "Primeiro treino", "Registrou o primeiro treino", "workouts", 1),
    ("w10", "Constância", "10 treinos registrados", "workouts", 10),
    ("w50", "Rotina", "50 treinos registrados", "workouts", 50),
    ("w100", "Centenário", "100 treinos registrados", "workouts", 100),
    ("w250", "Lenda da academia", "250 treinos registrados", "workouts", 250),
    ("pr1", "Primeiro recorde", "Bateu o primeiro recorde pessoal", "records", 1),
    ("pr10", "Recordista", "10 recordes pessoais", "records", 10),
    ("pr50", "Máquina de recordes", "50 recordes pessoais", "records", 50),
    ("s4", "Um mês firme", "4 semanas seguidas batendo a meta", "best_streak", 4),
    ("s12", "Trimestre de ferro", "12 semanas seguidas batendo a meta", "best_streak", 12),
    ("s26", "Meio ano sem falhar", "26 semanas seguidas batendo a meta", "best_streak", 26),
    ("t10", "10 toneladas", "10 t levantadas no total", "tonnes", 10),
    ("t100", "100 toneladas", "100 t levantadas no total", "tonnes", 100),
    ("t500", "500 toneladas", "500 t levantadas no total", "tonnes", 500),
)


def medals(totals: Totals) -> list[Medal]:
    values = {
        "workouts": totals.workouts,
        "records": totals.records,
        "best_streak": totals.best_streak,
        "tonnes": totals.volume_g // 1_000_000,
    }
    return [
        Medal(key, name, desc, values[metric] >= goal, min(100, values[metric] * 100 // goal))
        for key, name, desc, metric, goal in MEDALS
    ]


# -- load goals ---------------------------------------------------------------------------------


@dataclass
class GoalStatus:
    id: int
    exercise_id: int
    exercise: str
    target_weight_g: int
    target_reps: int
    best_g: int  # best e1RM so far, comparable with the target's e1RM
    share: int
    achieved_at: date | None


def goal_statuses(session: Session, today: date) -> list[GoalStatus]:
    """Progress of load goals; marks them achieved when a working set meets the target."""
    out: list[GoalStatus] = []
    goals = list(session.scalars(select(LoadGoal).order_by(LoadGoal.id)))
    if not goals:
        return out
    sets_by_ex: dict[int, list[tuple[date, WorkoutSet]]] = defaultdict(list)
    for w in load_workouts(session):
        for s in _working(w.sets):
            sets_by_ex[s.exercise_id].append((w.date, s))
    for goal in goals:
        target = e1rm(goal.target_weight_g, goal.target_reps)
        history = sets_by_ex.get(goal.exercise_id, [])
        best = max((e1rm(s.weight_g, s.reps) for _, s in history), default=0)
        if goal.achieved_at is None:
            hit = [
                d
                for d, s in history
                if s.weight_g >= goal.target_weight_g and s.reps >= goal.target_reps
            ]
            if hit:
                goal.achieved_at = min(hit)
        out.append(
            GoalStatus(
                goal.id,
                goal.exercise_id,
                goal.exercise.name,
                goal.target_weight_g,
                goal.target_reps,
                best,
                100 if goal.achieved_at else min(99, best * 100 // target) if target else 0,
                goal.achieved_at,
            )
        )
    session.flush()
    return out


def totals(workouts: list[Workout], record_count: int, best_streak: int) -> Totals:
    t = Totals(records=record_count, best_streak=best_streak)
    for w in workouts:
        t.workouts += 1
        t.months.add(f"{w.date:%Y-%m}")
        for s in _working(w.sets):
            t.sets += 1
            t.volume_g += s.weight_g * s.reps
    return t
