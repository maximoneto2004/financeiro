"""Seed command: default categories plus optional fictitious demo data.

Usage:
    python -m app.seed              # categories; demo data only on a brand-new database
    python -m app.seed --no-demo    # categories only
    python -m app.seed --demo       # add demo data now (if there are no accounts yet)
    python -m app.seed --clear-demo # remove demo data (it will not come back by itself)
"""

import argparse

from sqlalchemy import select

from app.db import SessionLocal
from app.defaults import ensure_default_categories, ensure_default_rules
from app.demo import clear_demo_data, has_demo_data, seed_demo_data
from app.models import Account, Category


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed the Financeiro database")
    parser.add_argument("--no-demo", action="store_true", help="skip fictitious demo data")
    parser.add_argument(
        "--demo", action="store_true", help="add demo data if there are no accounts"
    )
    parser.add_argument("--clear-demo", action="store_true", help="remove fictitious demo data")
    args = parser.parse_args()

    with SessionLocal.begin() as session:
        fresh_database = session.scalar(select(Category.id)) is None
        created = ensure_default_categories(session)
        print(f"Categorias padrão: {created} criadas")
        rules = ensure_default_rules(session)
        if rules:
            print(f"Regras padrão: {rules} criadas (IA, iFood)")

        if args.clear_demo:
            clear_demo_data(session)
            print("Dados de demonstração removidos")
            return

        if args.no_demo or not (fresh_database or args.demo):
            return
        if has_demo_data(session):
            print("Dados de demonstração já existem")
        elif session.scalar(select(Account.id)) is not None:
            print("Já existem contas reais; dados de demonstração não foram criados")
        else:
            count = seed_demo_data(session)
            print(f"Dados de demonstração: {count} transações fictícias criadas")


if __name__ == "__main__":
    main()
