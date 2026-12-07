from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.finance.defaults import UNCATEGORIZED, ensure_default_categories
from app.modules.finance.demo import DEMO_PREFIX, clear_demo_data, has_demo_data, seed_demo_data
from app.modules.finance.models import Account, Category, Transaction


def test_default_categories_are_idempotent(session: Session) -> None:
    first = ensure_default_categories(session)
    second = ensure_default_categories(session)
    assert first > 0
    assert second == 0
    assert session.scalar(select(Category).where(Category.name == UNCATEGORIZED)) is not None


def test_demo_data_is_fictitious_and_removable(session: Session) -> None:
    ensure_default_categories(session)
    created = seed_demo_data(session, today=date(2026, 12, 7))
    assert created > 50
    assert has_demo_data(session)

    external_ids = session.scalars(select(Transaction.external_id)).all()
    assert all(eid.startswith(DEMO_PREFIX) for eid in external_ids)
    assert len(set(external_ids)) == len(external_ids)
    latest = session.scalar(select(func.max(Transaction.date)))
    assert latest is not None
    assert latest <= date(2026, 12, 7)

    clear_demo_data(session)
    assert not has_demo_data(session)
    assert session.scalar(select(func.count()).select_from(Transaction)) == 0
    assert session.scalar(select(func.count()).select_from(Account)) == 0
