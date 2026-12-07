"""Categorization rules CRUD and bulk recategorization."""

import re

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from app.api.deps import SessionDep
from app.modules.finance.models import Category, Rule
from app.modules.finance.rules import apply_rule, matching_transactions, recategorize_all
from app.modules.finance.schemas import RuleCreateOut, RuleIn, RuleOut

router = APIRouter(prefix="/api/finance/rules", tags=["finance"])

FIELDS = {"description", "raw_description"}


def _validate(session: SessionDep, body: RuleIn) -> None:
    if not body.pattern.strip():
        raise HTTPException(422, "O padrão não pode ser vazio")
    if body.field not in FIELDS:
        raise HTTPException(422, "Campo inválido")
    if session.get(Category, body.category_id) is None:
        raise HTTPException(422, "Categoria inexistente")
    if body.is_regex:
        try:
            re.compile(body.pattern)
        except re.error as exc:
            raise HTTPException(422, f"Expressão regular inválida: {exc}") from exc


@router.get("", response_model=list[RuleOut])
def list_rules(session: SessionDep) -> list[Rule]:
    return list(session.scalars(select(Rule).order_by(Rule.priority, Rule.id)))


@router.post("", response_model=RuleCreateOut)
def create_rule(body: RuleIn, session: SessionDep, apply_existing: bool = True) -> RuleCreateOut:
    _validate(session, body)
    rule = Rule(**body.model_dump())
    session.add(rule)
    session.flush()
    applied = apply_rule(session, rule) if apply_existing and rule.active else 0
    session.commit()
    return RuleCreateOut(rule=RuleOut.model_validate(rule), applied=applied)


@router.put("/{rule_id}", response_model=RuleOut)
def update_rule(rule_id: int, body: RuleIn, session: SessionDep) -> Rule:
    rule = session.get(Rule, rule_id)
    if rule is None:
        raise HTTPException(404, "Regra não encontrada")
    _validate(session, body)
    for key, value in body.model_dump().items():
        setattr(rule, key, value)
    session.commit()
    return rule


@router.delete("/{rule_id}", status_code=204)
def delete_rule(rule_id: int, session: SessionDep) -> None:
    rule = session.get(Rule, rule_id)
    if rule is None:
        raise HTTPException(404, "Regra não encontrada")
    session.delete(rule)
    session.commit()


@router.post("/preview")
def preview_rule(body: RuleIn, session: SessionDep) -> dict[str, int]:
    _validate(session, body)
    return {"matches": len(matching_transactions(session, Rule(**body.model_dump())))}


@router.post("/recategorize")
def recategorize(session: SessionDep) -> dict[str, int]:
    """Re-apply rules and provider categories to every transaction not edited by hand."""
    changed = recategorize_all(session)
    session.commit()
    return {"changed": changed}
