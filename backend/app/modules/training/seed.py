"""Default exercise catalog (seeded once) and optional fictitious demo workouts."""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app import clock
from app.core_models import AppMeta
from app.modules import SeedOptions
from app.modules.training.models import Exercise, Workout, WorkoutSet

CATALOG_KEY = "training_catalog_seeded"

# (name, muscle group, bodyweight)
DEFAULT_EXERCISES: tuple[tuple[str, str, bool], ...] = (
    ("Supino reto com barra", "Peito", False),
    ("Supino inclinado com halteres", "Peito", False),
    ("Crucifixo na máquina", "Peito", False),
    ("Flexão de braço", "Peito", True),
    ("Agachamento livre", "Pernas", False),
    ("Leg press 45°", "Pernas", False),
    ("Cadeira extensora", "Pernas", False),
    ("Mesa flexora", "Pernas", False),
    ("Stiff", "Pernas", False),
    ("Afundo", "Pernas", False),
    ("Panturrilha em pé", "Pernas", False),
    ("Levantamento terra", "Costas", False),
    ("Remada curvada", "Costas", False),
    ("Puxada frontal", "Costas", False),
    ("Remada baixa", "Costas", False),
    ("Barra fixa", "Costas", True),
    ("Desenvolvimento com halteres", "Ombros", False),
    ("Elevação lateral", "Ombros", False),
    ("Face pull", "Ombros", False),
    ("Rosca direta", "Bíceps", False),
    ("Rosca martelo", "Bíceps", False),
    ("Tríceps pulley", "Tríceps", False),
    ("Tríceps francês", "Tríceps", False),
    ("Mergulho nas paralelas", "Tríceps", True),
    ("Abdominal supra", "Core", True),
    ("Prancha (segundos como reps)", "Core", True),
)


def ensure_catalog(session: Session) -> int:
    if session.get(AppMeta, CATALOG_KEY) is not None:
        return 0
    existing = set(session.scalars(select(Exercise.name)))
    added = 0
    for name, group, bodyweight in DEFAULT_EXERCISES:
        if name not in existing:
            session.add(Exercise(name=name, muscle_group=group, bodyweight=bodyweight))
            added += 1
    session.add(AppMeta(key=CATALOG_KEY, value="1"))
    session.flush()
    return added


def has_demo(session: Session) -> bool:
    return session.scalar(select(Workout.id).where(Workout.demo.is_(True)).limit(1)) is not None


def clear_demo(session: Session) -> None:
    ids = list(session.scalars(select(Workout.id).where(Workout.demo.is_(True))))
    if ids:
        session.execute(delete(WorkoutSet).where(WorkoutSet.workout_id.in_(ids)))
        session.execute(delete(Workout).where(Workout.id.in_(ids)))
    session.flush()


# A push / pull / legs split with slow progression, over the last 8 weeks.
_DEMO_PLAN: dict[str, list[tuple[str, int, int, int]]] = {
    # title: (exercise, start kg, reps, sets)
    "Empurrar": [
        ("Supino reto com barra", 60, 8, 3),
        ("Desenvolvimento com halteres", 18, 10, 3),
        ("Tríceps pulley", 25, 12, 3),
    ],
    "Puxar": [
        ("Puxada frontal", 50, 10, 3),
        ("Remada curvada", 50, 8, 3),
        ("Rosca direta", 25, 10, 3),
    ],
    "Pernas": [
        ("Agachamento livre", 70, 6, 3),
        ("Leg press 45°", 160, 10, 3),
        ("Panturrilha em pé", 60, 15, 3),
    ],
}


def seed_demo(session: Session, today: date | None = None) -> int:
    today = today or clock.today()
    names = {e.name: e.id for e in session.scalars(select(Exercise))}
    start = today - timedelta(weeks=8)
    count = 0
    titles = list(_DEMO_PLAN)
    day = start
    week = 0
    while day < today:
        if day.weekday() in (0, 2, 4):  # Mon / Wed / Fri
            title = titles[count % 3]
            workout = Workout(date=day, title=title, duration_min=55, demo=True)
            position = 0
            for name, start_kg, reps, sets in _DEMO_PLAN[title]:
                weight = (start_kg + 2.5 * (week // 2)) * 1000
                for n in range(sets):
                    workout.sets.append(
                        WorkoutSet(
                            exercise_id=names[name],
                            position=position,
                            reps=reps - (1 if n == sets - 1 else 0),
                            weight_g=int(weight),
                            rpe_x10=75 + 5 * n,
                        )
                    )
                    position += 1
            session.add(workout)
            count += 1
        day += timedelta(days=1)
        if day.weekday() == 0:
            week += 1
    session.flush()
    return count


def seed(session: Session, options: SeedOptions) -> list[str]:
    lines: list[str] = []
    fresh = session.scalar(select(AppMeta.key).where(AppMeta.key == CATALOG_KEY)) is None
    added = ensure_catalog(session)
    if added:
        lines.append(f"Treino: {added} exercícios padrão criados")
    if options.clear_demo:
        clear_demo(session)
        lines.append("Treino: treinos de demonstração removidos")
        return lines
    if options.no_demo or not (fresh or options.demo) or has_demo(session):
        return lines
    if session.scalar(select(Workout.id).limit(1)) is not None:
        return lines  # real workouts exist
    lines.append(f"Treino: {seed_demo(session)} treinos fictícios criados")
    return lines
