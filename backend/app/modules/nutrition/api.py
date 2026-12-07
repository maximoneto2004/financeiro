"""Nutrition API: food search (TACO + own foods), audio/text interpretation, diary, goals."""

from __future__ import annotations

import base64
import binascii
from datetime import date, timedelta

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app import clock
from app.ai import AIUnavailable, provider
from app.api.deps import SessionDep
from app.config import get_settings
from app.modules.nutrition import service, taco
from app.modules.nutrition.interpret import interpret
from app.modules.nutrition.models import MEAL_LABELS, CustomFood, FoodEntry, Meal
from app.modules.nutrition.transcribe import TranscribeUnavailable, transcribe, transcriber

router = APIRouter(prefix="/api/nutrition", tags=["nutrition"])

MAX_AUDIO_BYTES = 25 * 1024 * 1024


class FoodOut(BaseModel):
    id: int
    name: str
    category: str
    custom: bool
    kcal: float
    protein_g: float
    carbs_g: float
    fat_g: float
    fiber_g: float
    measures: list[tuple[str, float]]


def _food(f: taco.Food) -> FoodOut:
    return FoodOut(
        id=f.id,
        name=f.name,
        category=f.category,
        custom=f.custom,
        kcal=f.kcal,
        protein_g=f.protein_g,
        carbs_g=f.carbs_g,
        fat_g=f.fat_g,
        fiber_g=f.fiber_g,
        measures=list(f.measures),
    )


class StatusOut(BaseModel):
    transcriber: str | None
    transcriber_local: bool
    ai_provider: str | None
    ai_model: str | None
    ai_local: bool
    meals: dict[str, str]


@router.get("/status", response_model=StatusOut)
def status() -> StatusOut:
    settings = get_settings()
    t = transcriber(settings)
    ai = provider(settings)
    return StatusOut(
        transcriber=t.name if t else None,
        transcriber_local=bool(t and t.local),
        ai_provider=ai.name if ai else None,
        ai_model=ai.model if ai else None,
        ai_local=bool(ai and ai.local),
        meals={m.value: label for m, label in MEAL_LABELS.items()},
    )


@router.get("/foods", response_model=list[FoodOut])
def search_foods(session: SessionDep, q: str = "", limit: int = 10) -> list[FoodOut]:
    if not q.strip():
        return []
    return [_food(f) for f in taco.search(q, min(limit, 30), service.custom_foods(session))]


# -- audio and text -----------------------------------------------------------------------------


class AudioIn(BaseModel):
    content_base64: str
    mime_type: str = "audio/webm"


class TextOut(BaseModel):
    text: str


@router.post("/transcribe", response_model=TextOut)
def transcribe_audio(body: AudioIn) -> TextOut:
    try:
        audio = base64.b64decode(body.content_base64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise HTTPException(422, "Áudio inválido") from exc
    if len(audio) > MAX_AUDIO_BYTES:
        raise HTTPException(413, "Áudio grande demais (máx. 25 MB)")
    suffix = {"audio/ogg": ".ogg", "audio/mp4": ".m4a", "audio/wav": ".wav"}.get(
        body.mime_type.split(";")[0], ".webm"
    )
    try:
        return TextOut(text=transcribe(get_settings(), audio, suffix))
    except TranscribeUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc


class InterpretIn(BaseModel):
    text: str = Field(min_length=1, max_length=5000)


class ItemOut(BaseModel):
    said: str
    quantity: float
    unit: str
    meal: str
    grams: int
    grams_source: str
    food: FoodOut | None
    alternatives: list[FoodOut]


@router.post("/interpret", response_model=list[ItemOut])
def interpret_text(body: InterpretIn, session: SessionDep) -> list[ItemOut]:
    try:
        items = interpret(get_settings(), body.text, service.custom_foods(session))
    except AIUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc
    return [
        ItemOut(
            said=i.said,
            quantity=i.quantity,
            unit=i.unit,
            meal=i.meal,
            grams=i.grams,
            grams_source=i.grams_source,
            food=_food(i.food) if i.food else None,
            alternatives=[_food(a) for a in i.alternatives],
        )
        for i in items
    ]


# -- diary --------------------------------------------------------------------------------------


class EntryIn(BaseModel):
    date: date
    meal: Meal = Meal.OTHER
    taco_id: int | None = None
    custom_food_id: int | None = None
    grams: int = Field(gt=0, le=5000)
    said: str | None = None


class EntryOut(BaseModel):
    id: int
    date: date
    meal: str
    taco_id: int | None
    custom_food_id: int | None
    name: str
    grams: int
    kcal: int
    protein_dg: int
    carbs_dg: int
    fat_dg: int
    fiber_dg: int
    said: str | None


def _resolve(session: SessionDep, body: EntryIn) -> taco.Food:
    if body.custom_food_id is not None:
        custom = session.get(CustomFood, body.custom_food_id)
        if custom is None:
            raise HTTPException(422, "Alimento não encontrado")
        return service.custom_as_food(custom)
    food = taco.by_id(body.taco_id) if body.taco_id is not None else None
    if food is None:
        raise HTTPException(422, "Escolha um alimento da tabela")
    return food


def _fill(entry: FoodEntry, body: EntryIn, food: taco.Food) -> None:
    entry.date = body.date
    entry.meal = body.meal.value
    entry.taco_id = None if food.custom else food.id
    entry.custom_food_id = food.id if food.custom else None
    entry.name = food.name
    entry.grams = body.grams
    entry.said = (body.said or "").strip() or None
    for key, value in service.nutrients(food, body.grams).items():
        setattr(entry, key, value)


@router.get("/entries", response_model=list[EntryOut])
def list_entries(session: SessionDep, day: date | None = None) -> list[FoodEntry]:
    stmt = select(FoodEntry).where(FoodEntry.date == (day or clock.today())).order_by(FoodEntry.id)
    return list(session.scalars(stmt))


@router.post("/entries", response_model=list[EntryOut], status_code=201)
def create_entries(body: list[EntryIn], session: SessionDep) -> list[FoodEntry]:
    created = []
    for item in body:
        entry = FoodEntry()
        _fill(entry, item, _resolve(session, item))
        session.add(entry)
        created.append(entry)
    session.commit()
    return created


@router.put("/entries/{entry_id}", response_model=EntryOut)
def update_entry(entry_id: int, body: EntryIn, session: SessionDep) -> FoodEntry:
    entry = session.get(FoodEntry, entry_id)
    if entry is None:
        raise HTTPException(404, "Registro não encontrado")
    _fill(entry, body, _resolve(session, body))
    session.commit()
    return entry


@router.delete("/entries/{entry_id}", status_code=204)
def delete_entry(entry_id: int, session: SessionDep) -> None:
    entry = session.get(FoodEntry, entry_id)
    if entry is not None:
        session.delete(entry)
        session.commit()


# -- own foods ----------------------------------------------------------------------------------


class CustomFoodIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    kcal: int = Field(ge=0, le=1000)  # per 100 g
    protein_g: float = Field(default=0, ge=0, le=100)
    carbs_g: float = Field(default=0, ge=0, le=100)
    fat_g: float = Field(default=0, ge=0, le=100)
    fiber_g: float = Field(default=0, ge=0, le=100)
    portion_grams: int | None = Field(default=None, gt=0, le=2000)


@router.post("/custom-foods", response_model=FoodOut, status_code=201)
def create_custom_food(body: CustomFoodIn, session: SessionDep) -> FoodOut:
    food = CustomFood(
        name=body.name.strip(),
        kcal=body.kcal,
        protein_dg=round(body.protein_g * 10),
        carbs_dg=round(body.carbs_g * 10),
        fat_dg=round(body.fat_g * 10),
        fiber_dg=round(body.fiber_g * 10),
        portion_grams=body.portion_grams,
    )
    session.add(food)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(409, "Já existe um alimento com esse nome") from exc
    return _food(service.custom_as_food(food))


# -- summary and goals --------------------------------------------------------------------------


class GoalsIO(BaseModel):
    kcal: int | None = Field(default=None, gt=0, le=10000)
    protein_g: int | None = Field(default=None, gt=0, le=1000)
    carbs_g: int | None = Field(default=None, gt=0, le=2000)
    fat_g: int | None = Field(default=None, gt=0, le=1000)


class DayOut(BaseModel):
    date: date
    kcal: int
    protein_dg: int
    carbs_dg: int
    fat_dg: int
    fiber_dg: int
    entries: int


class SummaryOut(BaseModel):
    goals: GoalsIO
    today: DayOut | None
    days: list[DayOut]
    averages: DayOut | None  # over logged days of the window
    streak_days: int  # consecutive days with something logged, ending today or yesterday


@router.get("/summary", response_model=SummaryOut)
def summary(session: SessionDep, day: date | None = None, days: int = 30) -> SummaryOut:
    ref = day or clock.today()
    window = service.logged_days(session, ref, min(max(days, 1), 365))
    by_day = {d.date: d for d in window}
    streak = 0
    cursor = ref if ref in by_day else ref - timedelta(days=1)
    while cursor in by_day:
        streak += 1
        cursor -= timedelta(days=1)
    avg = None
    if window:
        n = len(window)
        avg = DayOut(
            date=ref,
            kcal=round(sum(d.kcal for d in window) / n),
            protein_dg=round(sum(d.protein_dg for d in window) / n),
            carbs_dg=round(sum(d.carbs_dg for d in window) / n),
            fat_dg=round(sum(d.fat_dg for d in window) / n),
            fiber_dg=round(sum(d.fiber_dg for d in window) / n),
            entries=round(sum(d.entries for d in window) / n),
        )
    goals = service.get_goals(session)
    return SummaryOut(
        goals=GoalsIO(**goals.__dict__),
        today=DayOut.model_validate(by_day[ref], from_attributes=True) if ref in by_day else None,
        days=[DayOut.model_validate(d, from_attributes=True) for d in window],
        averages=avg,
        streak_days=streak,
    )


@router.put("/goals", response_model=GoalsIO)
def update_goals(body: GoalsIO, session: SessionDep) -> GoalsIO:
    service.set_goals(session, service.Goals(**body.model_dump()))
    session.commit()
    return body
