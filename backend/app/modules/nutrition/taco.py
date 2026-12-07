"""The TACO food table (versioned in data/taco.json) with a simple Portuguese search.

Source: TACO 4ª ed. (NEPA/UNICAMP, 2011); household measures from IBGE POF 2008-2009. See
data/README.md.
"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

DATA = Path(__file__).parent / "data" / "taco.json"


@dataclass(frozen=True)
class Food:
    id: int
    name: str
    category: str
    kcal: float  # per 100 g
    protein_g: float
    carbs_g: float
    fat_g: float
    fiber_g: float
    measures: tuple[tuple[str, float], ...] = field(default_factory=tuple)
    custom: bool = False


def plain(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9 ]+", " ", text)


# Common ways of saying a food -> words of its TACO name.
SYNONYMS: dict[str, str] = {
    "pao frances": "pao trigo frances",
    "pao de sal": "pao trigo frances",
    "pao careca": "pao trigo frances",
    "ovo": "ovo galinha inteiro cozido",
    "ovos": "ovo galinha inteiro cozido",
    "peixe": "pescada file frito",
    "tomate": "tomate com semente cru",
    "carne": "carne bovina contra file grelhado",
    "ovo frito": "ovo galinha inteiro frito",
    "ovo cozido": "ovo galinha inteiro cozido",
    "ovo mexido": "ovo galinha inteiro frito",
    "frango": "frango peito sem pele grelhado",
    "peito de frango": "frango peito sem pele grelhado",
    "arroz": "arroz tipo 1 cozido",
    "arroz branco": "arroz tipo 1 cozido",
    "feijao": "feijao carioca cozido",
    "feijao preto": "feijao preto cozido",
    "cafe": "cafe infusao 10",
    "cafe com leite": "cafe infusao 10",
    "leite": "leite vaca integral",
    "banana": "banana prata crua",
    "maca": "maca fuji com casca crua",
    "carne moida": "carne bovina acem moido cozido",
    "bife": "carne bovina contra file grelhado",
    "batata": "batata inglesa cozida",
    "batata frita": "batata inglesa frita",
    "macarrao": "macarrao trigo cozido",
    "tapioca": "tapioca com manteiga",
    "cuscuz": "cuscuz milho cozido com sal",
    "queijo": "queijo minas frescal",
    "presunto": "presunto sem capa de gordura",
    "manteiga": "manteiga com sal",
    "acucar": "acucar refinado",
    "suco de laranja": "laranja pera suco",
    "aveia": "aveia flocos crua",
    "frango grelhado": "frango peito sem pele grelhado",
    "coca": "refrigerante tipo cola",
    "coca cola": "refrigerante tipo cola",
    "refrigerante": "refrigerante tipo cola",
    "guarana": "refrigerante tipo guarana",
    "cerveja": "cerveja pilsen",
    "acai": "acai polpa xarope guarana",
    "hamburguer": "hamburguer bovino grelhado",
}

# Phrases replaced inside longer queries ("arroz branco cozido" -> "arroz tipo 1 cozido").
PHRASES: tuple[tuple[str, str], ...] = (
    ("arroz branco", "arroz tipo 1"),
    ("pao frances", "pao trigo frances"),
    ("pao de forma", "pao trigo forma"),
    ("peito de frango", "frango peito sem pele"),
    ("file de frango", "frango peito sem pele"),
    ("carne moida", "carne bovina moido"),
    ("ovo", "ovo galinha inteiro"),
    ("ovos", "ovo galinha inteiro"),
)

# Usually eaten cooked: raw items rank lower unless the query says "cru".
COOKED_CATEGORIES = {
    "Carnes e derivados",
    "Pescados e frutos do mar",
    "Ovos e derivados",
    "Cereais e derivados",
    "Leguminosas e derivados",
}
RAW_WORDS = {"cru", "crua", "crus", "cruas"}

STOP = {"de", "da", "do", "das", "dos", "com", "e", "um", "uma", "a", "o", "em", "no", "na"}


def _words(text: str) -> list[str]:
    return [w for w in plain(text).split() if w not in STOP]


@cache
def foods() -> tuple[Food, ...]:
    raw = json.loads(DATA.read_text(encoding="utf-8"))
    return tuple(
        Food(
            id=f["id"],
            name=f["name"],
            category=f["category"],
            kcal=f["kcal"] or 0,
            protein_g=f["protein_g"] or 0,
            carbs_g=f["carbs_g"] or 0,
            fat_g=f["fat_g"] or 0,
            fiber_g=f["fiber_g"] or 0,
            measures=tuple((m, g) for m, g in f["measures"]),
        )
        for f in raw["foods"]
    )


@cache
def _index() -> tuple[tuple[Food, tuple[str, ...]], ...]:
    return tuple((f, tuple(_words(f.name))) for f in foods())


def by_id(food_id: int) -> Food | None:
    return next((f for f in foods() if f.id == food_id), None)


def _score(query: list[str], words: tuple[str, ...]) -> float:
    if not query:
        return 0
    score = 0.0
    for i, q in enumerate(query):
        hit = next((w for w in words if w == q), None) or next(
            (w for w in words if len(q) >= 3 and (w.startswith(q) or q.startswith(w[:5]))), None
        )
        if hit:
            score += 2 if hit == q else 1
            if i == 0 and words and words[0] == hit:
                score += 1.5  # the main word of the query is the food itself
    return score / len(query) - 0.02 * len(words)


def search(query: str, limit: int = 8, extra: tuple[Food, ...] = ()) -> list[Food]:
    key = " ".join(_words(query))
    expanded = SYNONYMS.get(key)
    if expanded is None:
        expanded = f" {key} "
        for phrase, replacement in PHRASES:
            expanded = expanded.replace(f" {phrase} ", f" {replacement} ")
        expanded = expanded.strip()
    terms = expanded.split()
    scored = [
        (_score(terms, words), f)
        for f, words in (*_index(), *((c, tuple(_words(c.name))) for c in extra))
    ]
    scored = [(s, f) for s, f in scored if s > 0.3]
    if not RAW_WORDS & set(terms):
        scored = [
            (
                s - 0.3
                if f.category in COOKED_CATEGORIES and RAW_WORDS & set(_words(f.name))
                else s,
                f,
            )
            for s, f in scored
        ]
    scored.sort(key=lambda sf: (-sf[0], len(sf[1].name)))
    return [f for _, f in scored[:limit]]


def _singular(word: str) -> str:
    if word.endswith("oes") or word.endswith("aes"):
        return word[:-3] + "ao"
    if word.endswith("res") or word.endswith("zes"):
        return word[:-2]
    if len(word) > 3 and word.endswith("s"):
        return word[:-1]
    return word


def grams_for(food: Food, quantity: float, unit: str) -> float | None:
    """Grams for '2 colheres de sopa', '1 unidade', '150 g' using the household measures."""
    unit_plain = plain(unit).strip()
    if unit_plain in {"g", "grama", "gramas"}:
        return quantity
    if unit_plain in {"kg", "quilo"}:
        return quantity * 1000
    if unit_plain in {"ml", "mililitro", "mililitros"}:
        return quantity  # close enough for drinks
    singular = " ".join(_singular(w) for w in unit_plain.split())
    for measure, grams in food.measures:
        m = plain(measure)
        if m.startswith(singular) or singular.startswith(m.split(" (")[0]):
            return quantity * grams
    return None
