"""Default category tree. Names are user-facing (pt-BR)."""

from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core_models import AppMeta
from app.modules.finance.models import Category, CategoryKind, Rule

UNCATEGORIZED = "A categorizar"
INTERNAL_TRANSFER = "Transferência interna"
CARD_BILL_PAYMENT = "Pagamento de fatura"
INVESTMENTS = "Investimentos"


@dataclass(frozen=True)
class CategorySpec:
    name: str
    kind: CategoryKind
    color: str
    icon: str
    children: tuple[str, ...] = field(default_factory=tuple)


EXP, INC, TRF = CategoryKind.EXPENSE, CategoryKind.INCOME, CategoryKind.TRANSFER

DEFAULT_CATEGORIES: tuple[CategorySpec, ...] = (
    CategorySpec(
        "Alimentação", EXP, "#f97316", "utensils", ("Delivery", "Mercado", "Restaurantes")
    ),
    CategorySpec("Moradia", EXP, "#0ea5e9", "home", ("Aluguel", "Energia", "Água", "Internet")),
    CategorySpec("Transporte", EXP, "#8b5cf6", "car", ("Combustível", "Aplicativos", "Manutenção")),
    CategorySpec(
        "Saúde", EXP, "#ef4444", "heart-pulse", ("Farmácia", "Consultas", "Plano de saúde")
    ),
    CategorySpec("Assinaturas", EXP, "#ec4899", "repeat", ("IA", "Streaming", "Software")),
    CategorySpec("Lazer", EXP, "#eab308", "party-popper"),
    CategorySpec("Compras", EXP, "#14b8a6", "shopping-bag"),
    CategorySpec("Educação", EXP, "#6366f1", "graduation-cap"),
    CategorySpec("Serviços", EXP, "#64748b", "wrench", ("Contabilidade", "Tarifas bancárias")),
    CategorySpec("Impostos", EXP, "#78716c", "landmark"),
    CategorySpec("Pix e transferências", EXP, "#0d9488", "send"),
    CategorySpec(
        "Receitas", INC, "#22c55e", "wallet", ("Clientes PJ", "Pró-labore", "Rendimentos")
    ),
    CategorySpec(INTERNAL_TRANSFER, TRF, "#94a3b8", "arrow-left-right"),
    CategorySpec(CARD_BILL_PAYMENT, TRF, "#94a3b8", "credit-card"),
    CategorySpec(INVESTMENTS, TRF, "#0891b2", "piggy-bank"),
    CategorySpec(UNCATEGORIZED, EXP, "#a1a1aa", "circle-help"),
)


def ensure_default_categories(session: Session) -> int:
    """Create any missing default categories. Idempotent; returns how many were created."""
    created = 0
    for spec in DEFAULT_CATEGORIES:
        parent = session.scalar(
            select(Category).where(Category.name == spec.name, Category.parent_id.is_(None))
        )
        if parent is None:
            parent = Category(name=spec.name, kind=spec.kind, color=spec.color, icon=spec.icon)
            session.add(parent)
            session.flush()
            created += 1
        for child_name in spec.children:
            exists = session.scalar(
                select(Category.id).where(
                    Category.name == child_name, Category.parent_id == parent.id
                )
            )
            if exists is None:
                session.add(
                    Category(
                        name=child_name,
                        parent_id=parent.id,
                        kind=spec.kind,
                        color=spec.color,
                        icon=spec.icon,
                    )
                )
                created += 1
    session.flush()
    return created


def category_paths(session: Session) -> dict[str, int]:
    """Map "Parent/Child" and top-level "Name" paths to category ids."""
    rows = session.scalars(select(Category)).all()
    by_id = {c.id: c for c in rows}
    paths: dict[str, int] = {}
    for c in rows:
        parent = by_id.get(c.parent_id) if c.parent_id else None
        paths[f"{parent.name}/{c.name}" if parent else c.name] = c.id
    return paths


# (regex pattern, category path). Seeded once as editable user rules.
DEFAULT_RULES: tuple[tuple[str, str], ...] = (
    (r"\b(anthropic|claude(\.ai)?)\b", "Assinaturas/IA"),
    (r"\b(openai|chatgpt)\b", "Assinaturas/IA"),
    (r"\b(cursor|github copilot|copilot)\b", "Assinaturas/IA"),
    (r"\b(midjourney|perplexity|elevenlabs|gemini|manus|lovable)\b", "Assinaturas/IA"),
    (r"\b(ifood|ifd\*)", "Alimentação/Delivery"),
)
DEFAULT_RULES_KEY = "default_rules_seeded"


def ensure_default_rules(session: Session) -> int:
    """Seed the default rules once (the user may edit or delete them afterwards)."""
    if session.get(AppMeta, DEFAULT_RULES_KEY) is not None:
        return 0
    paths = category_paths(session)
    for priority, (pattern, path) in enumerate(DEFAULT_RULES, start=1):
        session.add(
            Rule(
                pattern=pattern,
                is_regex=True,
                field="description",
                category_id=paths[path],
                priority=priority * 10,
            )
        )
    session.add(AppMeta(key=DEFAULT_RULES_KEY, value="1"))
    session.flush()
    return len(DEFAULT_RULES)
