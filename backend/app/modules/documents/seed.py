"""Fictitious demo documents (only in a fresh setup; removed when the first real one is made)."""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app import clock
from app.core_models import AppMeta
from app.modules import SeedOptions
from app.modules.documents.models import Document

SEEDED_KEY = "documents_seeded"


def has_demo(session: Session) -> bool:
    return session.scalar(select(Document.id).where(Document.demo.is_(True)).limit(1)) is not None


def clear_demo(session: Session) -> None:
    session.execute(delete(Document).where(Document.demo.is_(True)))
    session.flush()


def seed_demo(session: Session, today: date | None = None) -> int:
    today = today or clock.today()
    docs = [
        Document(
            name="CNH",
            kind="Documento",
            number_hint="final 0000",
            expires_on=today + timedelta(days=21),
            remind_days=60,
            location="Carteira",
        ),
        Document(
            name="Passaporte",
            kind="Documento",
            expires_on=today + timedelta(days=900),
            remind_days=180,
            location="Gaveta do escritório",
        ),
        Document(
            name="Garantia do notebook",
            kind="Garantia",
            issued_on=today - timedelta(days=200),
            expires_on=today - timedelta(days=200) + timedelta(days=365),
            remind_days=30,
            notes="Nota fiscal no e-mail",
        ),
        Document(
            name="Seguro do carro",
            kind="Seguro",
            expires_on=today - timedelta(days=3),
            remind_days=30,
        ),
    ]
    for d in docs:
        d.demo = True
    session.add_all(docs)
    session.flush()
    return len(docs)


def seed(session: Session, options: SeedOptions) -> list[str]:
    fresh = session.get(AppMeta, SEEDED_KEY) is None
    if fresh:
        session.add(AppMeta(key=SEEDED_KEY, value="1"))
        session.flush()
    if options.clear_demo:
        clear_demo(session)
        return ["Documentos: documentos de demonstração removidos"]
    if options.no_demo or not (fresh or options.demo) or has_demo(session):
        return []
    if session.scalar(select(Document.id).limit(1)) is not None:
        return []
    return [f"Documentos: {seed_demo(session)} documentos fictícios criados"]
