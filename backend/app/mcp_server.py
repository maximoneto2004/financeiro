"""Local, read-only MCP server: lets an AI assistant on this computer read the hub's data.

Run with the backend venv: `python -m app.mcp_server` (stdio). Nothing is exposed on the network
and no tool writes anything. Configure it in Claude Desktop / Claude Code as a stdio server; see
the README ("Servidor MCP").
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from sqlalchemy import select

from app import clock
from app.api.deps import OwnerFilter
from app.config import get_settings
from app.db import SessionLocal
from app.modules import enabled_modules

try:
    from mcp.server.mcpserver import MCPServer
except ModuleNotFoundError as exc:  # pragma: no cover - optional dependency
    raise SystemExit("Instale o extra: pip install -e '.[mcp]' (o dev.py já faz isso)") from exc

server = MCPServer(
    name="meu-hub",
    instructions=(
        "Dados pessoais do hub local (somente leitura). Valores em reais; gastos positivos. "
        "owner: all, PF ou PJ. Meses no formato AAAA-MM."
    ),
)


def _owner(value: str) -> OwnerFilter:
    try:
        return OwnerFilter(value)
    except ValueError:
        return OwnerFilter.ALL


def _month(value: str | None) -> tuple[int, int]:
    if not value:
        today = clock.today()
        return today.year, today.month
    year, month = value.split("-")
    return int(year), int(month)


def _reais(cents: int) -> float:
    return round(cents / 100, 2)


@server.tool(description="Módulos ligados no hub.")
def hub_modules() -> list[dict[str, str]]:
    return [{"key": m.key, "name": m.name} for m in enabled_modules(get_settings())]


@server.tool(description="Resumo de um mês: entradas, gastos, categorias e previsão de fechamento.")
def finance_month_summary(month: str | None = None, owner: str = "all") -> dict[str, Any]:
    from app.modules.finance.insights import (
        expenses_by_category,
        forecast,
        month_bounds,
        shift_month,
        totals,
    )

    year, mon = _month(month)
    start, end = month_bounds(year, mon)
    prev = month_bounds(*shift_month(year, mon, -1))
    who = _owner(owner)
    with SessionLocal() as session:
        income, expense = totals(session, who, start, end)
        categories = expenses_by_category(session, who, start, end, prev)
        fc = forecast(session, who, year, mon, clock.today(), [])
    return {
        "month": f"{year:04d}-{mon:02d}",
        "owner": who.value,
        "income": _reais(income),
        "expenses": _reais(expense),
        "balance": _reais(income - expense),
        "categories": [
            {"name": c.name, "spent": _reais(c.amount_cents), "previous": _reais(c.previous_cents)}
            for c in categories
        ],
        "forecast_expenses": _reais(fc.projected_expense_cents),
        "forecast_balance": _reais(fc.projected_balance_cents),
    }


@server.tool(description="Transações filtradas por texto, período (AAAA-MM-DD) e PF/PJ.")
def finance_transactions(
    search: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    owner: str = "all",
    limit: int = 50,
) -> list[dict[str, Any]]:
    from app.modules.finance.models import Account, Category, Transaction

    start = date.fromisoformat(date_from) if date_from else clock.today() - timedelta(days=30)
    stmt = (
        select(Transaction, Account.name, Account.owner_type, Category.name)
        .join(Account)
        .outerjoin(Category, Transaction.category_id == Category.id)
        .where(Transaction.date >= start)
        .order_by(Transaction.date.desc())
        .limit(max(1, min(limit, 500)))
    )
    if date_to:
        stmt = stmt.where(Transaction.date <= date.fromisoformat(date_to))
    if search:
        stmt = stmt.where(Transaction.description.ilike(f"%{search}%"))
    who = _owner(owner)
    if who is not OwnerFilter.ALL:
        stmt = stmt.where(Account.owner_type == who.value)
    with SessionLocal() as session:
        rows = session.execute(stmt).all()
    return [
        {
            "date": tx.date.isoformat(),
            "description": tx.description,
            "amount": _reais(tx.amount_cents),
            "account": account,
            "owner": str(owner_type),
            "category": category,
            "internal_transfer": tx.is_internal_transfer,
        }
        for tx, account, owner_type, category in rows
    ]


@server.tool(description="Orçamentos do mês por categoria, com quanto já foi gasto.")
def finance_budgets(month: str | None = None, owner: str = "all") -> list[dict[str, Any]]:
    from app.modules.finance.goals import budget_lines

    year, mon = _month(month)
    with SessionLocal() as session:
        lines = budget_lines(session, f"{year:04d}-{mon:02d}", _owner(owner))
    return [
        {
            "category": line.category_name,
            "limit": _reais(line.limit_cents),
            "spent": _reais(line.spent_cents),
            "percent": line.share,
            "status": line.status,
        }
        for line in lines
    ]


@server.tool(description="Assinaturas e cobranças recorrentes, e gastos com ferramentas de IA.")
def finance_subscriptions(owner: str = "all") -> dict[str, Any]:
    from app.modules.finance.recurring import ai_spending, detect_recurring

    with SessionLocal() as session:
        charges = detect_recurring(session, _owner(owner))
        tools = ai_spending(session, _owner(owner))
    return {
        "subscriptions": [
            {
                "name": c.name,
                "cadence": c.cadence,
                "amount": _reais(c.average_cents),
                "per_month": _reais(c.monthly_cents),
                "next": c.next_date.isoformat(),
            }
            for c in charges
            if c.active and not c.ignored
        ],
        "ai_tools": [
            {"name": t.name, "per_month": _reais(t.monthly_cents), "last": t.last_date.isoformat()}
            for t in tools
        ],
    }


@server.tool(description="Patrimônio atual e progresso das metas de patrimônio.")
def finance_net_worth() -> dict[str, Any]:
    from app.modules.finance.goals import net_worth_status

    with SessionLocal() as session:
        status = net_worth_status(session, clock.today())
    return {
        "net_worth": _reais(status.value_cents),
        "goals": [
            {
                "name": g.name,
                "target": _reais(g.target_cents),
                "percent": g.share,
                "achieved_at": g.achieved_at.isoformat() if g.achieved_at else None,
            }
            for g in status.goals
        ],
    }


def main() -> None:
    server.run("stdio")


if __name__ == "__main__":
    main()
