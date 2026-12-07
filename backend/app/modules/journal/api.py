"""Journal API: daily entries, search, mood stats, a writing prompt and "on this day"."""

from __future__ import annotations

from collections import Counter
from datetime import date, timedelta

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import or_, select

from app import clock
from app.api.deps import SessionDep
from app.modules.journal.models import Entry

router = APIRouter(prefix="/api/journal", tags=["journal"])

PROMPTS = (
    "O que foi a melhor parte do seu dia?",
    "Pelo que você é grato hoje?",
    "O que te deixou com energia? E o que tirou?",
    "Qual foi a decisão mais importante que você tomou hoje?",
    "O que você aprendeu hoje?",
    "Tem algo te preocupando? Escreva sem filtro.",
    "Quem fez diferença no seu dia?",
    "O que você faria diferente se pudesse repetir hoje?",
    "Do que você se orgulha esta semana?",
    "Como está seu corpo hoje: sono, treino, comida?",
    "Qual pequena vitória merece ser lembrada?",
    "O que você quer que o amanhã tenha?",
)


def prompt_for(day: date) -> str:
    return PROMPTS[day.toordinal() % len(PROMPTS)]


def _tags(raw: list[str]) -> str:
    seen: dict[str, None] = {}
    for tag in raw:
        clean = tag.strip().lower().lstrip("#").replace(",", " ")[:30]
        if clean:
            seen[clean] = None
    return ",".join(seen)


class EntryIn(BaseModel):
    mood: int | None = Field(default=None, ge=1, le=5)
    energy: int | None = Field(default=None, ge=1, le=5)
    text: str = Field(default="", max_length=20000)
    tags: list[str] = Field(default_factory=list)


class EntryOut(BaseModel):
    day: date
    mood: int | None
    energy: int | None
    text: str
    tags: list[str]
    words: int


def _out(e: Entry) -> EntryOut:
    return EntryOut(
        day=e.date,
        mood=e.mood,
        energy=e.energy,
        text=e.text,
        tags=e.tag_list,
        words=len(e.text.split()),
    )


@router.get("/entries", response_model=list[EntryOut])
def list_entries(
    session: SessionDep,
    start: date | None = None,
    end: date | None = None,
    q: str | None = None,
    tag: str | None = None,
    limit: int = 60,
) -> list[EntryOut]:
    query = select(Entry).order_by(Entry.date.desc()).limit(max(1, min(limit, 400)))
    if start:
        query = query.where(Entry.date >= start)
    if end:
        query = query.where(Entry.date <= end)
    if q:
        query = query.where(or_(Entry.text.icontains(q.strip()), Entry.tags.icontains(q.strip())))
    if tag:
        query = query.where(Entry.tags.contains(tag.strip().lower()))
    entries = [_out(e) for e in session.scalars(query)]
    if tag:
        entries = [e for e in entries if tag.strip().lower() in e.tags]
    return entries


class DayOut(BaseModel):
    day: date
    entry: EntryOut | None
    prompt: str
    on_this_day: list[tuple[str, EntryOut]]  # ("há 1 mês", entry)


def _months_ago(day: date, months: int) -> date | None:
    year, month = divmod(day.year * 12 + day.month - 1 - months, 12)
    try:
        return date(year, month + 1, day.day)
    except ValueError:
        return None


@router.get("/day/{day}", response_model=DayOut)
def get_day(day: date, session: SessionDep) -> DayOut:
    entry = session.scalar(select(Entry).where(Entry.date == day))
    memories: list[tuple[str, EntryOut]] = []
    for label, months in (("Há 1 mês", 1), ("Há 6 meses", 6), ("Há 1 ano", 12), ("Há 2 anos", 24)):
        past = _months_ago(day, months)
        old = past and session.scalar(select(Entry).where(Entry.date == past))
        if old:
            memories.append((label, _out(old)))
    return DayOut(
        day=day,
        entry=_out(entry) if entry else None,
        prompt=prompt_for(day),
        on_this_day=memories,
    )


@router.put("/day/{day}", response_model=EntryOut)
def save_day(day: date, body: EntryIn, session: SessionDep) -> EntryOut:
    if day > clock.today():
        raise HTTPException(422, "Ainda não dá para escrever sobre um dia que não chegou")
    entry = session.scalar(select(Entry).where(Entry.date == day))
    if entry is None:
        entry = Entry(date=day)
        session.add(entry)
    entry.mood = body.mood
    entry.energy = body.energy
    entry.text = body.text.strip()
    entry.tags = _tags(body.tags)
    session.commit()
    return _out(entry)


@router.delete("/day/{day}", status_code=204)
def delete_day(day: date, session: SessionDep) -> Response:
    entry = session.scalar(select(Entry).where(Entry.date == day))
    if entry:
        session.delete(entry)
        session.commit()
    return Response(status_code=204)


class StatsOut(BaseModel):
    days: list[tuple[date, int | None, int | None]]  # (day, mood, energy) for the period
    entries: int
    average_mood: float | None
    average_energy: float | None
    streak: int  # consecutive days written, ending today or yesterday
    total_entries: int
    top_tags: list[tuple[str, int]]
    mood_by_weekday: list[float | None]  # Monday first


def writing_streak(days: set[date], today: date) -> int:
    day = today if today in days else today - timedelta(days=1)
    streak = 0
    while day in days:
        streak += 1
        day -= timedelta(days=1)
    return streak


@router.get("/stats", response_model=StatsOut)
def stats(session: SessionDep, days: int = 30) -> StatsOut:
    today = clock.today()
    start = today - timedelta(days=max(1, min(days, 400)) - 1)
    all_entries = list(session.scalars(select(Entry)))
    period = [e for e in all_entries if start <= e.date <= today]
    by_day = {e.date: e for e in period}
    moods = [e.mood for e in period if e.mood]
    energies = [e.energy for e in period if e.energy]
    weekday: list[list[int]] = [[] for _ in range(7)]
    for e in period:
        if e.mood:
            weekday[e.date.weekday()].append(e.mood)
    tags = Counter(t for e in period for t in e.tag_list)
    series = []
    day = start
    while day <= today:
        found = by_day.get(day)
        series.append((day, found.mood if found else None, found.energy if found else None))
        day += timedelta(days=1)
    return StatsOut(
        days=series,
        entries=len(period),
        average_mood=round(sum(moods) / len(moods), 2) if moods else None,
        average_energy=round(sum(energies) / len(energies), 2) if energies else None,
        streak=writing_streak({e.date for e in all_entries}, today),
        total_entries=len(all_entries),
        top_tags=tags.most_common(8),
        mood_by_weekday=[round(sum(w) / len(w), 2) if w else None for w in weekday],
    )
