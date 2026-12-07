"""Default category tree. Names are user-facing (pt-BR)."""

from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Category, CategoryKind

UNCATEGORIZED = "A categorizar"
INTERNAL_TRANSFER = "Transferência interna"
CARD_BILL_PAYMENT = "Pagamento de fatura"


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
    CategorySpec(
        "Receitas", INC, "#22c55e", "wallet", ("Clientes PJ", "Pró-labore", "Rendimentos")
    ),
    CategorySpec(INTERNAL_TRANSFER, TRF, "#94a3b8", "arrow-left-right"),
    CategorySpec(CARD_BILL_PAYMENT, TRF, "#94a3b8", "credit-card"),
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
