"""Finance sections for the PDF reports.

Daily: what happened today and how the month is tracking. Weekly: the week by category, biggest
expenses and the charges coming next week. Monthly: the full picture (PF x PJ, budgets, savings,
net-worth levels, subscriptions and the USD income).
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import OwnerFilter
from app.modules.finance.fx import usd_brl
from app.modules.finance.goals import (
    NetWorthStatus,
    budget_lines,
    monthly_goal_status,
    net_worth_status,
)
from app.modules.finance.insights import (
    base_query,
    delivery_summary,
    expected_incomes,
    expenses_by_category,
    forecast,
    month_bounds,
    shift_month,
    totals,
)
from app.modules.finance.models import (
    Account,
    AccountType,
    NetWorthSnapshot,
    RecurringIncome,
    Transaction,
)
from app.modules.finance.recurring import ai_spending, detect_recurring
from app.reports.blocks import (
    Bar,
    Bars,
    Column,
    Columns,
    Donut,
    Metric,
    Metrics,
    Note,
    Progress,
    ReportContext,
    ReportKind,
    Section,
    Slice,
    Table,
)

ALL = OwnerFilter.ALL


def brl(cents: int) -> str:
    sign = "-" if cents < 0 else ""
    whole, frac = divmod(abs(cents), 100)
    return f"{sign}R$ {whole:,}".replace(",", ".") + f",{frac:02d}"


def change(current: int, previous: int) -> str | None:
    if previous <= 0:
        return None
    pct = round((current - previous) * 100 / previous)
    return f"{'+' if pct > 0 else ''}{pct}% vs período anterior"


def orders(n: int) -> str:
    return f"{n} pedido" if n == 1 else f"{n} pedidos"


def month_label(d: date) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def report_sections(session: Session, ctx: ReportContext) -> list[Section]:
    if ctx.kind is ReportKind.DAILY:
        return _daily(session, ctx)
    if ctx.kind is ReportKind.WEEKLY:
        return _weekly(session, ctx)
    return _monthly(session, ctx)


# -- shared pieces ----------------------------------------------------------------------------


ACCOUNT_KIND = {
    AccountType.CHECKING: "conta",
    AccountType.CREDIT_CARD: "cartão",
    AccountType.SAVINGS: "poupança",
}
PIX_TEXT = re.compile(
    r"^(?P<head>.*?\bpix\b(?:\s+(?:enviado|recebido|transf\w*))?(?:\s+(?:para|de))?\s*[-:]?\s*)"
    r"(?P<name>.+?)(?P<tail>\s+com\s+saldo.*)?$",
    re.IGNORECASE,
)
NAME_PARTICLES = {"de", "da", "do", "das", "dos", "e"}
# Words that mark a company, not a person (compared without accents, lower-case).
BUSINESS_WORDS = {
    "ltda", "me", "mei", "sa", "eireli", "epp", "cia", "companhia", "comercio", "servicos",
    "servico", "loja", "lojas", "mercado", "supermercado", "farmacia", "posto", "bet", "bets",
    "pagamentos", "pagamento", "instituicao", "banco", "digital", "tecnologia", "solucoes",
    "store", "shop", "restaurante", "restaurantes", "bar", "ifood", "com", "brasil", "sorte",
    "apostas", "games", "clube", "academia", "energia", "telecom", "distribuidora", "industria",
    "transportes", "holding", "grupo", "invest", "capital", "consultoria", "ltd", "inc", "llc",
    "online", "agencia", "associacao", "condominio", "igreja", "escola", "colegio", "clinica",
    "hospital", "laboratorio", "seguros", "seguradora", "imobiliaria", "auto", "pecas", "docas",
    "ifd", "uber", "rappi", "nubank", "picpay", "inter", "mercadopago", "pagseguro", "stone",
}  # fmt: skip


def account_label(institution: str, kind: AccountType) -> str:
    bank = re.sub(r"^banco\s+", "", institution, flags=re.IGNORECASE)
    return f"{bank} · {ACCOUNT_KIND.get(kind, kind.value)}"


def _plain(word: str) -> str:
    return unicodedata.normalize("NFKD", word).encode("ascii", "ignore").decode().lower()


def looks_like_person(name: str) -> bool:
    words = name.split()
    if not 2 <= len(words) <= 6:
        return False
    for word in words:
        plain = _plain(word).strip(".")
        if not plain.isalpha() or plain in BUSINESS_WORDS:
            return False
    return sum(_plain(w) not in NAME_PARTICLES for w in words) >= 2


def short_names(description: str) -> str:
    """'Pix enviado - Maria Silva Souza' -> 'Pix enviado - Maria S. S.' (PDFs travel by chat).

    Only names that look like a person are shortened; companies stay as they are.
    """
    found = PIX_TEXT.match(description)
    if not found or not looks_like_person(found.group("name")):
        return description
    words = [w for w in found.group("name").split() if _plain(w) not in NAME_PARTICLES]
    short = " ".join([words[0], *(f"{w[0].upper()}." for w in words[1:])])
    return f"{found.group('head')}{short}".rstrip()


def _transactions(
    session: Session, start: date, end: date, *, limit: int, expenses_only: bool = False
) -> list[tuple[date, str, str, int]]:
    stmt = base_query(
        select(
            Transaction.date,
            Transaction.description,
            Account.institution,
            Account.type,
            Transaction.amount_cents,
        ),
        ALL,
    ).where(Transaction.date >= start, Transaction.date < end)
    if expenses_only:
        stmt = stmt.where(Transaction.amount_cents < 0).order_by(Transaction.amount_cents)
    else:
        stmt = stmt.order_by(Transaction.date, Transaction.id)
    from app.modules.finance.analysis import display_name  # analysis imports this module

    return [
        (d, display_name(desc), account_label(inst, kind), cents)
        for d, desc, inst, kind, cents in session.execute(stmt.limit(limit))
    ]


def _tx_table(rows: list[tuple[date, str, str, int]], with_date: bool = True) -> Table:
    if with_date:
        return Table(
            ["Data", "Descrição", "Conta", "Valor"],
            [[f"{d:%d/%m}", desc, acc, brl(c)] for d, desc, acc, c in rows],
            align="LLLR",
        )
    return Table(
        ["Descrição", "Conta", "Valor"],
        [[desc, acc, brl(c)] for _, desc, acc, c in rows],
        align="LLR",
    )


def _category_bars(
    session: Session, start: date, end: date, prev: tuple[date, date], month: str | None
) -> Bars:
    limits: dict[str, int] = {}
    if month:
        for line in budget_lines(session, month, ALL):
            if line.parent_name is None:
                limits[line.category_name] = line.limit_cents
    items = []
    for cat in expenses_by_category(session, ALL, start, end, prev)[:8]:
        if cat.amount_cents <= 0:
            continue
        limit = limits.get(cat.name)
        tone = "bad" if limit and cat.amount_cents > limit else "neutral"
        text = brl(cat.amount_cents) + (f" / {brl(limit)}" if limit else "")
        items.append(Bar(cat.name, cat.amount_cents, text, marker=limit, tone=tone))
    return Bars(items)


def _delivery(session: Session, ctx: ReportContext, month_start: date, month_end: date) -> Section:
    y, m = shift_month(month_start.year, month_start.month, -1)
    prev = month_bounds(y, m)
    month = delivery_summary(session, ALL, month_start, month_end, prev, month_label(month_start))
    period = delivery_summary(session, ALL, ctx.start, ctx.end, prev, month_label(month_start))
    blocks: list[Metrics | Progress | Note] = []
    if ctx.kind is not ReportKind.MONTHLY:
        word = "hoje" if ctx.kind is ReportKind.DAILY else "na semana"
        blocks.append(
            Metrics(
                [
                    Metric(f"Delivery {word}", brl(period.spent_cents), orders(period.orders)),
                    Metric("No mês", brl(month.spent_cents), orders(month.orders)),
                ]
            )
        )
    if month.limit_cents:
        share = round(month.spent_cents * 100 / month.limit_cents)
        blocks.append(
            Progress(
                "Limite do mês",
                share,
                f"{brl(month.spent_cents)} de {brl(month.limit_cents)} ({share}%)",
            )
        )
        if share > 100:
            blocks.append(Note("Limite do delivery estourado neste mês.", tone="bad", alert=True))
    elif ctx.kind is ReportKind.MONTHLY:
        blocks.append(
            Note(
                f"{brl(month.spent_cents)} em {orders(month.orders)} "
                f"(mês anterior: {brl(month.previous_cents)}). "
                "Defina um limite em Orçamentos > Alimentação > Delivery."
            )
        )
    return Section("Delivery (iFood)", list(blocks))


def _budget_alerts(session: Session, month: str) -> list[Note]:
    notes = []
    for line in budget_lines(session, month, ALL):
        if line.status == "over":
            notes.append(
                Note(
                    f"{line.category_name}: {brl(line.spent_cents)} de {brl(line.limit_cents)} "
                    f"({line.share}%), orçamento estourado.",
                    tone="bad",
                    alert=True,
                )
            )
        elif line.status == "warning":
            notes.append(
                Note(
                    f"{line.category_name}: {line.share}% do orçamento usado.",
                    tone="warning",
                    alert=True,
                )
            )
    return notes


# -- daily ------------------------------------------------------------------------------------


def _daily(session: Session, ctx: ReportContext) -> list[Section]:
    day = ctx.start
    m_start, m_end = month_bounds(day.year, day.month)
    income, expense = totals(session, ALL, ctx.start, ctx.end)
    _, month_expense = totals(session, ALL, m_start, ctx.end)
    fc = forecast(session, ALL, day.year, day.month, day, [])
    goal = monthly_goal_status(session, month_label(day), ALL)

    metrics = [
        Metric("Gastos do dia", brl(expense), tone="bad" if expense else "neutral"),
        Metric("Entradas do dia", brl(income), tone="good" if income else "neutral"),
        Metric(
            "Gastos no mês",
            brl(month_expense),
            f"de {brl(goal.max_spend_cents)} planejados" if goal.max_spend_cents else None,
        ),
        Metric("Ritmo diário", brl(fc.daily_expense_rate_cents), "média usada na previsão"),
        Metric(
            "Previsão de gastos no mês",
            brl(fc.projected_expense_cents),
            f"saldo previsto {brl(fc.projected_balance_cents)}",
        ),
    ]
    summary = Section("Resumo", [Metrics(metrics)])
    if goal.max_spend_cents and goal.spend_share is not None:
        summary.blocks.append(
            Progress(
                "Gasto máximo do mês",
                goal.spend_share,
                f"{brl(goal.spent_cents)} de {brl(goal.max_spend_cents)}",
            )
        )
    summary.blocks.extend(_budget_alerts(session, month_label(day)))

    rows = _transactions(session, ctx.start, ctx.end, limit=25)
    moves = Section(
        "Movimentações do dia",
        [_tx_table(rows, with_date=False) if rows else Note("Nenhuma movimentação hoje.")],
    )
    return [summary, moves, _delivery(session, ctx, m_start, m_end)]


# -- weekly -----------------------------------------------------------------------------------


WEEKDAY_SHORT = ("Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom")


def _ratio_score(value: int, reference: int) -> int:
    """Spending against a reference: 100 at 70% of it or less, 67 at the average, 33 at 130%;
    never below 12 (one bad week should not look like the end of the world)."""
    if reference <= 0:
        return 70 if value == 0 else 50
    ratio = value / reference
    return max(12, min(100, round(100 * (1.6 - ratio) / 0.9)))


def _weekly(session: Session, ctx: ReportContext) -> list[Section]:
    prev = (ctx.start - timedelta(days=7), ctx.start)
    income, expense = totals(session, ALL, ctx.start, ctx.end)
    _, prev_expense = totals(session, ALL, *prev)
    _, eight = totals(session, ALL, ctx.start - timedelta(weeks=8), ctx.start)
    avg_week = eight // 8
    last = ctx.end - timedelta(days=1)
    m_start, m_end = month_bounds(last.year, last.month)
    goal = monthly_goal_status(session, month_label(last), ALL)
    fc = forecast(session, ALL, last.year, last.month, last, [])

    metrics = [
        Metric(
            "Gastos",
            brl(expense),
            f"média de 8 semanas: {brl(avg_week)}" if avg_week else change(expense, prev_expense),
            tone="bad" if avg_week and expense > avg_week * 1.1 else "neutral",
            highlight=True,
            score=_ratio_score(expense, avg_week),
        ),
        Metric("Entradas", brl(income), tone="good" if income else "neutral"),
        Metric("Média por dia", brl(expense // 7)),
        Metric(
            "Previsão do mês",
            brl(fc.projected_expense_cents),
            f"saldo previsto {brl(fc.projected_balance_cents)}",
        ),
    ]
    if goal.max_spend_cents:
        days_left = (m_end - last).days - 1
        room = goal.max_spend_cents - goal.spent_cents
        if days_left > 0:
            metrics.append(
                Metric(
                    "Pode gastar por dia",
                    brl(max(room, 0) // days_left),
                    f"até o fim do mês ({days_left} dias)",
                    tone="bad" if room < 0 else "good",
                )
            )
    summary = Section("Dinheiro na semana", [Metrics(metrics)])

    daily = []
    for i in range(7):
        day = ctx.start + timedelta(days=i)
        _, spent = totals(session, ALL, day, day + timedelta(days=1))
        daily.append(Column(WEEKDAY_SHORT[day.weekday()], spent, _short(spent)))
    summary.blocks.append(
        Columns(
            daily,
            reference=eight // 56 or None,
            reference_label=f"média diária das últimas 8 semanas: {brl(eight // 56)}",
        )
    )
    if goal.max_spend_cents and goal.spend_share is not None:
        summary.blocks.append(
            Progress(
                "Gasto máximo do mês",
                goal.spend_share,
                f"{brl(goal.spent_cents)} de {brl(goal.max_spend_cents)}",
            )
        )
    summary.blocks.extend(_budget_alerts(session, month_label(last)))
    if avg_week and expense > avg_week * 1.3:
        summary.blocks.append(
            Note(
                f"Semana {round(100 * expense / avg_week) - 100}% acima da média das últimas "
                "8 semanas.",
                tone="warning",
                alert=True,
            )
        )

    cats = expenses_by_category(session, ALL, ctx.start, ctx.end, prev)
    categories = Section(
        "Por categoria", [_category_bars(session, ctx.start, ctx.end, prev, month=None)]
    )
    risers = sorted(
        (c for c in cats if c.amount_cents - c.previous_cents > 5000),
        key=lambda c: c.previous_cents - c.amount_cents,
    )[:3]
    for c in risers:
        categories.blocks.append(
            Note(
                f"{c.name} subiu {brl(c.amount_cents - c.previous_cents)} vs semana anterior.",
                tone="warning",
            )
        )
    top = _transactions(session, ctx.start, ctx.end, limit=5, expenses_only=True)
    biggest = Section("5 maiores gastos", [_tx_table(top) if top else Note("Nenhum gasto.")])

    upcoming = [
        c
        for c in detect_recurring(session)
        if c.active and not c.ignored and ctx.end <= c.next_date < ctx.end + timedelta(days=7)
    ]
    charges = Section(
        "Cobranças previstas para a próxima semana",
        [
            Table(
                ["Dia", "Cobrança", "Valor"],
                [[f"{c.next_date:%d/%m}", c.name, brl(c.average_cents)] for c in upcoming],
                align="LLR",
            )
            if upcoming
            else Note("Nenhuma assinatura prevista.")
        ],
    )
    return [summary, categories, biggest, _delivery(session, ctx, m_start, m_end), charges]


def _short(cents: int) -> str:
    """Compact money for chart labels: 1234567 -> "12,3k", 45600 -> "456"."""
    reais = cents / 100
    if reais >= 1000:
        return f"{reais / 1000:.1f}k".replace(".", ",")
    return f"{reais:.0f}" if reais else ""


# -- monthly ----------------------------------------------------------------------------------


def _savings_score(rate: int | None) -> int:
    """Savings rate -> score: 50 when nothing was saved, +0.8 per point saved (100 at about
    62%), -1.2 per point overspent, never below 12."""
    if rate is None:
        return 50
    if rate >= 0:
        return min(100, round(50 + rate * 0.8))
    return max(12, round(50 + rate * 1.2))


MONTHS_SHORT = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")


def _fold(slices: list[Slice], keep: int = 6) -> list[Slice]:
    slices = [s for s in slices if s.value > 0]
    if len(slices) <= keep + 1:
        return slices
    rest = sum(s.value for s in slices[keep:])
    return [*slices[:keep], Slice("Outras", rest, brl(rest), "#cbd5e1")]


def _monthly(session: Session, ctx: ReportContext) -> list[Section]:
    start, end = ctx.start, ctx.end
    month = month_label(start)
    py, pm = shift_month(start.year, start.month, -1)
    prev = month_bounds(py, pm)
    income, expense = totals(session, ALL, start, end)
    p_income, p_expense = totals(session, ALL, *prev)
    net = income - expense
    rate = round(net * 100 / income) if income > 0 else None
    from app.modules.finance.analysis import analyze  # analysis imports this module

    a = analyze(session, ALL, start.year, start.month, ctx.today)

    history: list[tuple[int, int, int]] = []  # (month index, income, expense), oldest first
    for back in range(11, -1, -1):
        y, m = shift_month(start.year, start.month, -back)
        i, e = totals(session, ALL, *month_bounds(y, m))
        history.append((m, i, e))
    six = [e for _, _, e in history[-7:-1] if e] or [0]
    avg6 = sum(six) // len(six)

    overview = Section(
        "Fechamento",
        [
            Metrics(
                [
                    Metric("Entradas", brl(income), change(income, p_income), tone="good"),
                    Metric(
                        "Gastos",
                        brl(expense),
                        f"média de 6 meses: {brl(avg6)}" if avg6 else change(expense, p_expense),
                        tone="bad" if avg6 and expense > avg6 * 1.1 else "neutral",
                    ),
                    Metric(
                        "Sobrou",
                        brl(net),
                        f"{rate}% das entradas" if rate is not None else None,
                        tone="good" if net >= 0 else "bad",
                        highlight=True,
                        score=_savings_score(rate),
                    ),
                    Metric("Mês anterior", brl(p_income - p_expense), "o que sobrou"),
                ]
            )
        ],
    )
    sentences = [
        i.text for i in a.insights if not i.text.startswith(("Gastou", "Até agora gastou"))
    ][:3]
    if sentences:
        overview.blocks.append(Note(" ".join(sentences)))
    overview.blocks.append(
        Columns(
            [Column(MONTHS_SHORT[m - 1], e, _short(e)) for m, _, e in history],
            reference=avg6 or None,
            reference_label=f"média de gastos dos 6 meses anteriores: {brl(avg6)}",
        )
    )
    if net < 0:
        overview.blocks.append(
            Note(f"Gastou {brl(-net)} a mais do que entrou.", tone="bad", alert=True)
        )
    goal = monthly_goal_status(session, month, ALL)
    if goal.max_spend_cents and goal.spend_share is not None:
        overview.blocks.append(
            Progress(
                "Gasto máximo",
                goal.spend_share,
                f"{brl(goal.spent_cents)} de {brl(goal.max_spend_cents)}",
            )
        )
    if goal.save_target_cents and goal.save_share is not None:
        overview.blocks.append(
            Progress(
                "Meta de guardar",
                goal.save_share,
                f"{brl(goal.saved_cents)} de {brl(goal.save_target_cents)}",
            )
        )

    flows = Section("De onde veio e para onde foi")
    sources = _fold([Slice(s.label, s.cents, brl(s.cents), s.color) for s in a.income_sources])
    if sources:
        flows.blocks.append(Donut(sources, brl(a.income_cents), "entradas"))
    spent = _fold([Slice(e.label, e.cents, brl(e.cents), e.color) for e in a.expenses])
    if spent:
        flows.blocks.append(Donut(spent, brl(a.expense_cents), "gastos"))

    owners = []
    for owner in (OwnerFilter.PF, OwnerFilter.PJ):
        o_income, o_expense = totals(session, owner, start, end)
        owners.append(Metric(f"{owner.value}: entradas", brl(o_income)))
        owners.append(Metric(f"{owner.value}: gastos", brl(o_expense)))
    pf_pj = Section("PF x PJ", [Metrics(owners)])

    bars = _category_bars(session, start, end, prev, month=month)
    has_budget = any(b.marker for b in bars.items)
    categories = Section("Categorias (linha = orçamento)" if has_budget else "Categorias", [bars])
    categories.blocks.extend(_budget_alerts(session, month))
    moves = [e for e in a.expenses if e.previous_cents or e.cents]
    up = sorted(moves, key=lambda e: e.previous_cents - e.cents)[:3]
    down = sorted(moves, key=lambda e: e.cents - e.previous_cents)[:3]
    rows = [
        [e.label, brl(e.previous_cents), brl(e.cents), f"+{brl(e.cents - e.previous_cents)}"]
        for e in up
        if e.cents > e.previous_cents
    ] + [
        [e.label, brl(e.previous_cents), brl(e.cents), f"-{brl(e.previous_cents - e.cents)}"]
        for e in down
        if e.cents < e.previous_cents
    ]
    if rows:
        categories.blocks.append(
            Table(["Mais subiram e caíram", "Antes", "Agora", "Dif."], rows, "LRRR")
        )

    sections = [overview, flows, categories, pf_pj, _delivery(session, ctx, start, end)]
    sections.append(_income_section(session, start))
    as_of = min(ctx.today, ctx.end - timedelta(days=1))
    sections.append(_subscriptions_section(session, as_of))
    nw = _net_worth_section(session, ctx.today, as_of)
    pace = sum(i - e for _, i, e in history[-3:]) // 3
    status = net_worth_status(session, ctx.today)
    if status.next_goal and pace > 0 and as_of >= ctx.today - timedelta(days=1):
        missing = max(0, status.next_goal.target_cents - status.value_cents)
        months = -(-missing // pace)
        nw.blocks.append(
            Note(
                f"No ritmo dos últimos 3 meses (sobrando {brl(pace)} por mês), "
                f"“{status.next_goal.name}” chega em cerca de {months} "
                f"{'mês' if months == 1 else 'meses'}.",
                tone="good",
            )
        )
    sections.append(nw)
    sections.append(_next_month(session, end))
    top = _transactions(session, start, end, limit=10, expenses_only=True)
    sections.append(Section("Maiores gastos", [_tx_table(top) if top else Note("Nenhum gasto.")]))
    return [s for s in sections if s.blocks]


def _next_month(session: Session, start: date) -> Section:
    y, m = start.year, start.month
    _, end = month_bounds(y, m)
    upcoming = sorted(
        (
            c
            for c in detect_recurring(session)
            if c.active and not c.ignored and start <= c.next_date < end
        ),
        key=lambda c: c.next_date,
    )
    if not upcoming:
        return Section("Próximo mês")
    total = sum(c.average_cents for c in upcoming)
    return Section(
        "Próximo mês: cobranças previstas",
        [
            Table(
                ["Dia", "Cobrança", "Valor"],
                [[f"{c.next_date:%d/%m}", c.name, brl(c.average_cents)] for c in upcoming],
                align="LLR",
            ),
            Note(f"Total previsto: {brl(total)}."),
        ],
    )


def _income_section(session: Session, start: date) -> Section:
    has_usd = session.scalar(
        select(RecurringIncome.id).where(
            RecurringIncome.active.is_(True), RecurringIncome.currency == "USD"
        )
    )
    rate = usd_brl(session) if has_usd else None
    incomes = expected_incomes(session, ALL, start.year, start.month, rate)
    if not incomes:
        return Section("Renda recorrente")
    rows = []
    for inc in incomes:
        amount = (
            f"US$ {inc.amount_cents / 100:,.2f}" if inc.currency == "USD" else brl(inc.amount_cents)
        )
        if inc.received:
            received = brl(inc.received.amount_cents)
            fx = (
                f"câmbio {inc.received.effective_rate:.4f}".replace(".", ",")
                if inc.received.effective_rate
                else ""
            )
            status = f"recebido {inc.received.date:%d/%m} {fx}".strip()
        else:
            received, status = "-", "não identificado"
        rows.append([inc.name, amount, received, status])
    blocks: list[Table | Note] = [
        Table(["Renda", "Valor", "Recebido", "Situação"], rows, align="LRRL")
    ]
    if rate:
        blocks.append(
            Note(f"PTAX venda de {rate.quoted_on:%d/%m/%Y}: R$ {rate.value:.4f}".replace(".", ","))
        )
    return Section("Renda recorrente", list(blocks))


def _subscriptions_section(session: Session, as_of: date) -> Section:
    # Today's detection knows more history; keep what was running at the end of the period.
    charges = [
        c for c in detect_recurring(session) if c.active_on(as_of) and not c.ignored and not c.is_ai
    ]
    tools = ai_spending(session, today=as_of)
    if not charges and not tools:
        return Section("Assinaturas")
    ai_monthly = sum(t.monthly_cents for t in tools)
    monthly = sum(c.monthly_cents for c in charges) + ai_monthly
    blocks: list[Metrics | Table] = [
        Metrics(
            [
                Metric("Por mês", brl(monthly), f"{len(charges) + len(tools)} cobranças"),
                Metric("Por ano", brl(monthly * 12)),
                Metric("IA por mês", brl(ai_monthly), f"{brl(ai_monthly * 12)} por ano", "accent"),
            ]
        )
    ]
    if tools:
        months = [m for m, _ in tools[0].months[-3:]]
        blocks.append(
            Table(
                ["Ferramenta de IA", *[f"{m[5:]}/{m[2:4]}" for m in months], "Média/mês"],
                [
                    [t.name, *[brl(c) for _, c in t.months[-3:]], brl(t.monthly_cents)]
                    for t in tools
                ],
                align="LRRRR",
            )
        )
    if charges:
        blocks.append(
            Table(
                ["Assinatura", "Frequência", "Por mês"],
                [[c.name, c.cadence_label, brl(c.monthly_cents)] for c in charges[:12]],
                align="LLR",
            )
        )
    return Section("Assinaturas e IA", list(blocks))


def _net_worth_section(session: Session, today: date, as_of: date) -> Section:
    status = net_worth_status(session, today)
    if as_of < today:
        return _past_net_worth(session, status, as_of, as_of.replace(day=1))
    blocks: list[Metrics | Progress | Note] = [
        Metrics(
            [
                Metric("Patrimônio", brl(status.value_cents), tone="accent"),
                Metric("Contas", brl(status.accounts_cents)),
                Metric("Outros bens", brl(status.assets_cents)),
            ]
        )
    ]
    for goal in status.goals:
        done = f" (conquistada em {goal.achieved_at:%d/%m/%Y})" if goal.achieved_at else ""
        blocks.append(
            Progress(goal.name, goal.share, f"{brl(goal.target_cents)} · {goal.share}%{done}")
        )
    return Section("Patrimônio e metas", list(blocks))


def _past_net_worth(
    session: Session, status: NetWorthStatus, as_of: date, month_start: date
) -> Section:
    """Net worth at the end of a closed month, from the daily snapshots."""
    snapshot = session.scalar(
        select(NetWorthSnapshot)
        .where(NetWorthSnapshot.date <= as_of)
        .order_by(NetWorthSnapshot.date.desc())
        .limit(1)
    )
    if snapshot is None:
        return Section("Patrimônio e metas", [Note("Sem registro de patrimônio nesse período.")])
    value = snapshot.value_cents
    blocks: list[Metrics | Progress | Note] = [
        Metrics(
            [
                Metric(
                    "Patrimônio",
                    brl(value),
                    f"em {snapshot.date:%d/%m/%Y}"
                    if snapshot.date >= month_start
                    else f"último registro: {snapshot.date:%d/%m/%Y}",
                    "accent",
                )
            ]
        )
    ]
    for goal in status.goals:
        share = max(0, min(100, round(value * 100 / goal.target_cents))) if goal.target_cents else 0
        done = (
            f" (conquistada em {goal.achieved_at:%d/%m/%Y})"
            if goal.achieved_at and goal.achieved_at <= as_of
            else ""
        )
        blocks.append(Progress(goal.name, share, f"{brl(goal.target_cents)} · {share}%{done}"))
    return Section("Patrimônio e metas", list(blocks))
