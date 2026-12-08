"""Layered categorization: (a) user rules, (b) Pluggy category mapped, (c) "A categorizar"."""

from __future__ import annotations

import re
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.finance.defaults import (
    CARD_BILL_PAYMENT,
    INTERNAL_TRANSFER,
    INVESTMENTS,
    UNCATEGORIZED,
    category_paths,
)
from app.modules.finance.models import CategorySource, Rule

# Pluggy category names (lower-case, as returned in `category`) -> our category path.
# Taxonomy from https://docs.pluggy.ai/en/docs/products/transaction-categorization.md
PROVIDER_CATEGORY_MAP: dict[str, str] = {
    # Income
    "income": "Receitas",
    "salary": "Receitas/Pró-labore",
    "entrepreneurial activities": "Receitas/Clientes PJ",
    "retirement": "Receitas",
    "government aid": "Receitas",
    "non-recurring income": "Receitas",
    "proceeds interests and dividends": "Receitas/Rendimentos",
    # Investments (money set aside, not spending)
    "investments": INVESTMENTS,
    "automatic investment": INVESTMENTS,
    "fixed income": INVESTMENTS,
    "fixed income investment": INVESTMENTS,
    "mutual funds": INVESTMENTS,
    "variable income": INVESTMENTS,
    "pension": INVESTMENTS,
    # Transfers
    "same person transfer": INTERNAL_TRANSFER,
    "same person transfer - cash": INTERNAL_TRANSFER,
    "same person transfer - pix": INTERNAL_TRANSFER,
    "same person transfer - ted": INTERNAL_TRANSFER,
    "credit card payment": CARD_BILL_PAYMENT,
    "transfers": "Pix e transferências",
    "transfer - pix": "Pix e transferências",
    "transfer - ted": "Pix e transferências",
    "transfer - doc": "Pix e transferências",
    "transfer - cash": "Pix e transferências",
    "transfer - internal": "Pix e transferências",
    "third-party transfers": "Pix e transferências",
    "pix": "Pix e transferências",
    "ted": "Pix e transferências",
    "doc": "Pix e transferências",
    # Food
    "groceries": "Alimentação/Mercado",
    "food and drinks": "Alimentação",
    "eating out": "Alimentação/Restaurantes",
    "food delivery": "Alimentação/Delivery",
    # Housing and services
    "housing": "Moradia",
    "rent": "Moradia/Aluguel",
    "utilities": "Moradia",
    "electricity": "Moradia/Energia",
    "water": "Moradia/Água",
    "gas": "Moradia",
    "houseware": "Compras",
    "urban land and building tax": "Impostos",
    "telecommunications": "Moradia/Internet",
    "internet": "Moradia/Internet",
    "mobile": "Moradia/Internet",
    "tv": "Assinaturas/Streaming",
    # Digital
    "digital services": "Assinaturas/Software",
    "video streaming": "Assinaturas/Streaming",
    "music streaming": "Assinaturas/Streaming",
    "gaming": "Lazer",
    # Health
    "healthcare": "Saúde",
    "pharmacy": "Saúde/Farmácia",
    "dentist": "Saúde/Consultas",
    "optometry": "Saúde/Consultas",
    "hospital clinics and labs": "Saúde/Consultas",
    "health insurance": "Saúde/Plano de saúde",
    # Transport
    "transportation": "Transporte",
    "taxi and ride-hailing": "Transporte/Aplicativos",
    "public transportation": "Transporte",
    "car rental": "Transporte",
    "bicycle": "Transporte",
    "automotive": "Transporte",
    "gas stations": "Transporte/Combustível",
    "parking": "Transporte",
    "tolls and in-vehicle payment": "Transporte",
    "vehicle maintenance": "Transporte/Manutenção",
    "vehicle ownership taxes and fees": "Impostos",
    # Shopping, education, leisure
    "shopping": "Compras",
    "online shopping": "Compras",
    "electronics": "Compras",
    "clothing": "Compras",
    "pet supplies and vet": "Compras",
    "kids and toys": "Compras",
    "bookstore": "Educação",
    "sports goods": "Compras",
    "office supplies": "Compras",
    "education": "Educação",
    "online courses": "Educação",
    "university": "Educação",
    "school": "Educação",
    "kindergarten": "Educação",
    "wellness and fitness": "Saúde",
    "gyms and fitness centers": "Saúde",
    "leisure": "Lazer",
    "tickets": "Lazer",
    "cinema, theater and concerts": "Lazer",
    "travel": "Lazer",
    "airport and airlines": "Lazer",
    "accommodation": "Lazer",
    "gambling": "Lazer",
    # Taxes and fees
    "taxes": "Impostos",
    "income taxes": "Impostos",
    "taxes on investments": "Impostos",
    "tax on financial operations": "Impostos",
    "bank fees": "Serviços/Tarifas bancárias",
    "account fees": "Serviços/Tarifas bancárias",
    "wire transfer fees and atm fees": "Serviços/Tarifas bancárias",
    "credit card fees": "Serviços/Tarifas bancárias",
    "late payment and overdraft costs": "Serviços/Tarifas bancárias",
    "interests charged": "Serviços/Tarifas bancárias",
    "insurance": "Serviços",
    "services": "Serviços",
}

BILL_PAYMENT_OPERATIONS = {"PAGAMENTO_FATURA"}

# Paying a card bill from a checking account. Banks label it in many ways, e.g.
# "Pagamento efetuado - Pagamento Fatura", "PAGTO FATURA CARTAO", "Pag fatura".
BILL_PAYMENT_TEXT = re.compile(
    r"\b(pagamento|pagto|pgto|pag)\.?\b.{0,30}\bfatura\b|\bfatura\b.{0,20}\b(cart[aã]o|paga)\b",
    re.IGNORECASE,
)
# The same payment seen from the card: a credit that settles the bill.
# Inter shows it on the card as "PAGAMENTO ON LINE" (and the provider calls it Shopping).
CARD_PAYMENT_TEXT = re.compile(
    r"\b(pagamento|pagto|pgto)\b.{0,15}\b(recebido|efetuado|fatura|on\s*line|online)\b"
    r"|\bpag\.? fatura\b|^\s*(pagamento|pagto|pgto)\s*$",
    re.IGNORECASE,
)


def is_bill_payment(text: str, *, is_card: bool, amount_cents: int | None = None) -> bool:
    if BILL_PAYMENT_TEXT.search(text):
        return True
    return (
        is_card
        and (amount_cents is None or amount_cents > 0)
        and bool(CARD_PAYMENT_TEXT.search(text))
    )


@dataclass(frozen=True)
class CompiledRule:
    id: int
    field: str
    category_id: int
    regex: re.Pattern[str]


@dataclass(frozen=True)
class Match:
    category_id: int
    source: CategorySource


class Categorizer:
    def __init__(self, session: Session) -> None:
        self.paths = category_paths(session)
        self.uncategorized_id = self.paths[UNCATEGORIZED]
        self.internal_transfer_id = self.paths[INTERNAL_TRANSFER]
        self.rules: list[CompiledRule] = []
        stmt = select(Rule).where(Rule.active.is_(True)).order_by(Rule.priority, Rule.id)
        for rule in session.scalars(stmt):
            pattern = rule.pattern if rule.is_regex else re.escape(rule.pattern)
            try:
                compiled = re.compile(pattern, re.IGNORECASE)
            except re.error:
                continue  # an invalid user regex must not break syncing
            self.rules.append(CompiledRule(rule.id, rule.field, rule.category_id, compiled))

    def match_rule(self, description: str, raw_description: str | None) -> CompiledRule | None:
        for rule in self.rules:
            text = raw_description if rule.field == "raw_description" else description
            if text and rule.regex.search(text):
                return rule
        return None

    def categorize(
        self,
        description: str,
        raw_description: str | None = None,
        provider_category: str | None = None,
        operation_type: str | None = None,
        *,
        is_card: bool = False,
        amount_cents: int | None = None,
    ) -> Match:
        rule = self.match_rule(description, raw_description)
        if rule:
            return Match(rule.category_id, CategorySource.RULE)
        text = f"{description} {raw_description or ''}"
        if operation_type in BILL_PAYMENT_OPERATIONS or is_bill_payment(
            text, is_card=is_card, amount_cents=amount_cents
        ):
            return Match(self.paths[CARD_BILL_PAYMENT], CategorySource.PROVIDER)
        if provider_category:
            path = PROVIDER_CATEGORY_MAP.get(provider_category.strip().lower())
            if path and path in self.paths:
                return Match(self.paths[path], CategorySource.PROVIDER)
        return Match(self.uncategorized_id, CategorySource.DEFAULT)
