"""Finance seed: default categories and rules, plus optional fictitious demo data."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules import SeedOptions
from app.modules.finance.defaults import ensure_default_categories, ensure_default_rules
from app.modules.finance.demo import clear_demo_data, has_demo_data, seed_demo_data
from app.modules.finance.goals import ensure_default_net_worth_goals
from app.modules.finance.invoices import refresh_tasks
from app.modules.finance.models import Account, Category
from app.modules.finance.rules import apply_category_fixes
from app.modules.finance.transfers import detect_internal_transfers


def seed(session: Session, options: SeedOptions) -> list[str]:
    lines: list[str] = []
    fresh_database = session.scalar(select(Category.id)) is None
    lines.append(f"Finanças: {ensure_default_categories(session)} categorias padrão criadas")
    goals = ensure_default_net_worth_goals(session)
    if goals:
        lines.append(f"Finanças: {goals} metas de patrimônio iniciais (20, 30 e 40 mil)")
    rules = ensure_default_rules(session)
    if rules:
        lines.append(f"Finanças: {rules} regras padrão criadas (IA, iFood)")
    fixed = apply_category_fixes(session)
    if fixed:
        lines.append(f"Finanças: {fixed} transações recategorizadas (pagamento de fatura)")

    refresh_tasks(session)  # weekly invoices to send to the accountant

    if options.clear_demo:
        clear_demo_data(session)
        lines.append("Finanças: dados de demonstração removidos")
        return lines
    if options.no_demo or not (fresh_database or options.demo):
        return lines
    if has_demo_data(session):
        lines.append("Finanças: dados de demonstração já existem")
    elif session.scalar(select(Account.id)) is not None:
        lines.append("Finanças: já existem contas reais; demonstração não criada")
    else:
        count = seed_demo_data(session)
        detect_internal_transfers(session)
        lines.append(f"Finanças: {count} transações fictícias criadas")
    return lines
