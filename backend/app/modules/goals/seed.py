"""Fictitious demo goals (only in a fresh setup; removed when the first real goal is made)."""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app import clock
from app.core_models import AppMeta
from app.modules import SeedOptions
from app.modules.goals.models import Checkpoint, Goal, GoalKind, Milestone

SEEDED_KEY = "goals_seeded"


def has_demo(session: Session) -> bool:
    return session.scalar(select(Goal.id).where(Goal.demo.is_(True)).limit(1)) is not None


def clear_demo(session: Session) -> None:
    session.execute(delete(Goal).where(Goal.demo.is_(True)))
    session.flush()


def seed_demo(session: Session, today: date | None = None) -> int:
    today = today or clock.today()
    start = today - timedelta(days=60)
    trip = Goal(
        title="Viagem para o Chile",
        area="Viagem",
        why="Conhecer o deserto do Atacama",
        kind=GoalKind.MILESTONES,
        target_date=today + timedelta(days=150),
        created_on=start,
        position=0,
        demo=True,
    )
    trip.milestones = [
        Milestone(title="Escolher as datas", done_on=start + timedelta(days=5), position=0),
        Milestone(title="Tirar o passaporte", done_on=start + timedelta(days=30), position=1),
        Milestone(title="Comprar as passagens", position=2),
        Milestone(title="Reservar hospedagem", position=3),
    ]
    run = Goal(
        title="Correr 10 km",
        area="Saúde",
        kind=GoalKind.NUMBER,
        start_value=3,
        target_value=10,
        current_value=6,
        unit="km",
        target_date=today + timedelta(days=90),
        created_on=start,
        position=1,
        demo=True,
    )
    run.checkpoints = [
        Checkpoint(date=start + timedelta(days=d), value=v)
        for d, v in ((0, 3), (14, 4), (30, 5), (50, 6))
    ]
    book = Goal(
        title="Ler 12 livros no ano",
        area="Aprendizado",
        kind=GoalKind.NUMBER,
        start_value=0,
        target_value=12,
        current_value=9,
        unit="livros",
        target_date=date(today.year, 12, 31),
        created_on=date(today.year, 1, 1),
        position=2,
        demo=True,
    )
    session.add_all([trip, run, book])
    session.flush()
    return 3


def seed(session: Session, options: SeedOptions) -> list[str]:
    fresh = session.get(AppMeta, SEEDED_KEY) is None
    if fresh:
        session.add(AppMeta(key=SEEDED_KEY, value="1"))
        session.flush()
    if options.clear_demo:
        clear_demo(session)
        return ["Metas de vida: metas de demonstração removidas"]
    if options.no_demo or not (fresh or options.demo) or has_demo(session):
        return []
    if session.scalar(select(Goal.id).limit(1)) is not None:
        return []
    return [f"Metas de vida: {seed_demo(session)} metas fictícias criadas"]
