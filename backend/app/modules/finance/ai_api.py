"""AI category suggestions for transactions left in "A categorizar".

The model only suggests; nothing changes until the user accepts. With the default local Ollama,
descriptions never leave the computer; with a cloud key, only descriptions and amounts are sent.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.ai import AIUnavailable, complete_json, provider
from app.api.deps import SessionDep
from app.config import get_settings
from app.modules.finance.defaults import UNCATEGORIZED, category_paths
from app.modules.finance.models import (
    Category,
    CategoryKind,
    CategorySource,
    Transaction,
)

router = APIRouter(prefix="/api/finance/ai", tags=["finance"])

BATCH = 40
SYSTEM = (
    "Você classifica transações bancárias brasileiras em categorias de finanças pessoais. "
    "Use somente as categorias da lista. Se não tiver segurança razoável, use null."
)


class SuggestIn(BaseModel):
    limit: int = Field(default=BATCH, ge=1, le=200)


class Suggestion(BaseModel):
    transaction_id: int
    description: str
    amount_cents: int
    category_id: int
    category_path: str
    confidence: float


class SuggestOut(BaseModel):
    provider: str
    model: str
    local: bool
    suggestions: list[Suggestion]
    skipped: int


def _schema() -> dict[str, object]:
    return {
        "type": "object",
        "properties": {
            "items": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "integer"},
                        "category": {"type": ["string", "null"]},
                        "confidence": {"type": "number"},
                    },
                    "required": ["id", "category", "confidence"],
                    "additionalProperties": False,
                },
            }
        },
        "required": ["items"],
        "additionalProperties": False,
    }


@router.post("/suggest-categories", response_model=SuggestOut)
def suggest_categories(body: SuggestIn, session: SessionDep) -> SuggestOut:
    settings = get_settings()
    chosen = provider(settings)
    if chosen is None:
        raise HTTPException(400, "IA desligada (AI_PROVIDER=off no .env)")
    paths = category_paths(session)
    kinds = {cid: kind for cid, kind in session.execute(select(Category.id, Category.kind))}
    allowed = {
        path: cid
        for path, cid in paths.items()
        if path != UNCATEGORIZED and kinds.get(cid) != CategoryKind.TRANSFER
    }
    pending = session.scalars(
        select(Transaction)
        .where(
            Transaction.category_id == paths[UNCATEGORIZED],
            Transaction.is_internal_transfer.is_(False),
        )
        .order_by(Transaction.date.desc())
        .limit(body.limit)
    ).all()
    if not pending:
        return SuggestOut(
            provider=chosen.name, model=chosen.model, local=chosen.local, suggestions=[], skipped=0
        )
    by_id = {t.id: t for t in pending}
    suggestions: list[Suggestion] = []
    for start in range(0, len(pending), BATCH):
        chunk = pending[start : start + BATCH]
        lines = "\n".join(
            f"{t.id} | {t.description} | {'entrada' if t.amount_cents > 0 else 'saída'} "
            f"R$ {abs(t.amount_cents) / 100:.2f}"
            for t in chunk
        )
        prompt = (
            "Categorias (use exatamente um destes textos):\n"
            + "\n".join(sorted(allowed))
            + "\n\nTransações (id | descrição | tipo e valor):\n"
            + lines
            + "\n\nResponda com uma categoria por id e a confiança de 0 a 1."
        )
        try:
            answer = complete_json(settings, SYSTEM, prompt, _schema())
        except AIUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc
        for item in answer.get("items", []) if isinstance(answer, dict) else []:
            tx = by_id.get(item.get("id"))
            path = item.get("category")
            if tx is None or path not in allowed:
                continue
            suggestions.append(
                Suggestion(
                    transaction_id=tx.id,
                    description=tx.description,
                    amount_cents=tx.amount_cents,
                    category_id=allowed[path],
                    category_path=path,
                    confidence=max(0.0, min(1.0, float(item.get("confidence") or 0))),
                )
            )
    suggestions.sort(key=lambda s: -s.confidence)
    return SuggestOut(
        provider=chosen.name,
        model=chosen.model,
        local=chosen.local,
        suggestions=suggestions,
        skipped=len(pending) - len(suggestions),
    )


class AcceptItem(BaseModel):
    transaction_id: int
    category_id: int


class AcceptIn(BaseModel):
    items: list[AcceptItem]


@router.post("/accept")
def accept(body: AcceptIn, session: SessionDep) -> dict[str, int]:
    valid = set(session.scalars(select(Category.id)))
    updated = 0
    for item in body.items:
        tx = session.get(Transaction, item.transaction_id)
        if tx is None or item.category_id not in valid:
            continue
        tx.category_id = item.category_id
        tx.category_source = CategorySource.USER  # accepted by the user: syncs keep it
        updated += 1
    session.commit()
    return {"updated": updated}
