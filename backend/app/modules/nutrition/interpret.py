"""Turn what was said ("almocei arroz, feijão e um bife...") into foods, portions and nutrients."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.ai import complete_json
from app.config import Settings
from app.modules.nutrition import taco
from app.modules.nutrition.models import Meal

SYSTEM = (
    "Você extrai alimentos de relatos em português do Brasil sobre o que a pessoa comeu. "
    "Para cada alimento: descrição curta no estilo da tabela TACO (alimento, tipo, preparo; "
    "ex.: 'arroz branco cozido', 'pão francês', 'ovo frito'), quantidade, unidade falada "
    "(unidade, colher de sopa, fatia, copo, g, ml, prato...), estimativa em gramas e a refeição "
    "(breakfast, lunch, snack, dinner ou other). Separe pratos compostos nos ingredientes "
    "principais quando fizer sentido. Não invente alimentos que não foram citados."
)

SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "description": {"type": "string"},
                    "quantity": {"type": "number"},
                    "unit": {"type": "string"},
                    "grams": {"type": "number"},
                    "meal": {"type": "string", "enum": [m.value for m in Meal]},
                },
                "required": ["description", "quantity", "unit", "grams", "meal"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["items"],
    "additionalProperties": False,
}


@dataclass
class Item:
    said: str
    quantity: float
    unit: str
    meal: str
    grams: int
    grams_source: str  # measure | estimate | default
    food: taco.Food | None
    alternatives: list[taco.Food] = field(default_factory=list)


def interpret(
    settings: Settings, text: str, custom: tuple[taco.Food, ...] = (), *, ai: Any = None
) -> list[Item]:
    answer = (ai or complete_json)(settings, SYSTEM, f"Relato:\n{text.strip()}", SCHEMA)
    raw = answer.get("items", []) if isinstance(answer, dict) else []
    return [_item(r, custom) for r in raw if isinstance(r, dict) and r.get("description")]


def _item(raw: dict[str, Any], custom: tuple[taco.Food, ...]) -> Item:
    said = str(raw["description"]).strip()
    quantity = float(raw.get("quantity") or 1)
    unit = str(raw.get("unit") or "unidade")
    meal = str(raw.get("meal") or Meal.OTHER.value)
    if meal not in {m.value for m in Meal}:
        meal = Meal.OTHER.value
    found = taco.search(said, limit=6, extra=custom)
    food = found[0] if found else None
    grams: float | None = taco.grams_for(food, quantity, unit) if food else None
    source = "measure"
    if grams is None and raw.get("grams"):
        grams, source = float(raw["grams"]), "estimate"
    if grams is None:
        grams, source = 100.0, "default"
    return Item(said, quantity, unit, meal, max(1, round(grams)), source, food, found[1:])
