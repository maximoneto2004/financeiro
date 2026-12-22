"""Build, save and send reports. Each enabled module contributes its own sections."""

from __future__ import annotations

import logging
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from sqlalchemy.orm import Session

from app import clock
from app.config import Settings
from app.core_models import ReportRun
from app.modules import enabled_modules
from app.reports.blocks import (
    KIND_LABELS,
    Metric,
    Metrics,
    Note,
    ReportContext,
    ReportKind,
    Score,
    Section,
)
from app.reports.pdf import render
from app.reports.whatsapp import WhatsAppError, send_document

log = logging.getLogger(__name__)

WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


def period_for(kind: ReportKind, ref: date, settings: Settings) -> ReportContext:
    """Daily: the day itself. Weekly: the 7 days ending on ref. Monthly: the month before ref
    when ref is in the first days of a month (the scheduled run), else ref's own month so far."""
    if kind is ReportKind.DAILY:
        return ReportContext(kind, ref, ref + timedelta(days=1), ref)
    if kind is ReportKind.WEEKLY:
        return ReportContext(kind, ref - timedelta(days=6), ref + timedelta(days=1), ref)
    if ref.day <= max(settings.report_monthly_day, 1):
        last = ref.replace(day=1) - timedelta(days=1)
        return ReportContext(kind, last.replace(day=1), ref.replace(day=1), ref)
    return ReportContext(kind, ref.replace(day=1), ref + timedelta(days=1), ref)


def subtitle(ctx: ReportContext) -> str:
    last = ctx.end - timedelta(days=1)
    if ctx.kind is ReportKind.DAILY:
        return f"{WEEKDAY_PT[ctx.start.weekday()]}, {ctx.start:%d/%m/%Y}"
    if (
        ctx.kind is ReportKind.MONTHLY
        and ctx.start.day == 1
        and (last + timedelta(days=1)).day == 1
    ):
        return f"{MONTHS_PT[ctx.start.month - 1]} de {ctx.start.year}"
    return f"{ctx.start:%d/%m} a {last:%d/%m/%Y}"


WEEKDAY_PT = ("Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo")
MONTHS_PT = (
    "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
    "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro",
)  # fmt: skip


def _module_sections(
    session: Session, settings: Settings, ctx: ReportContext
) -> tuple[list[Section], dict[str, str]]:
    sections: list[Section] = []
    names: dict[str, str] = {}
    for module in enabled_modules(settings):
        if module.report_sections is None:
            continue
        names[module.key] = module.name
        try:
            for section in module.report_sections(session, ctx):
                section.module = module.key
                sections.append(section)
        except Exception:  # one broken module must not block the whole report
            log.exception("Report sections failed for module %s", module.key)
            sections.append(Section(f"{module.name}: erro ao montar esta parte", module=module.key))
    return sections, names


def previous_period(ctx: ReportContext) -> ReportContext:
    if ctx.kind is ReportKind.WEEKLY:
        shift = timedelta(days=7)
        return ReportContext(ctx.kind, ctx.start - shift, ctx.start, ctx.today - shift)
    start = (ctx.start - timedelta(days=1)).replace(day=1)
    return ReportContext(ctx.kind, start, ctx.start, ctx.start - timedelta(days=1))


def build_sections(session: Session, settings: Settings, ctx: ReportContext) -> list[Section]:
    sections, names = _module_sections(session, settings, ctx)
    if ctx.kind is ReportKind.DAILY:
        return sections
    previous: int | None = None
    try:
        prev_sections, _ = _module_sections(session, settings, previous_period(ctx))
        prev_parts = score_parts(prev_sections, names)
        previous = _average(prev_parts) if prev_parts else None
    except Exception:
        log.exception("Previous period score failed")
    return _overview(sections, ctx, names, previous)


SCORE_FLOOR = 12  # an area never shows as a flat zero


def score_parts(sections: list[Section], names: dict[str, str]) -> list[tuple[str, int]]:
    """One score per module: the first highlighted metric that carries one."""
    parts: dict[str, int] = {}
    for section in sections:
        for block in section.blocks:
            if isinstance(block, Metrics):
                for m in block.items:
                    if m.score is not None and section.module not in parts:
                        parts[section.module] = max(SCORE_FLOOR, min(100, m.score))
    return [(names.get(k, k), v) for k, v in parts.items()]


def _average(parts: list[tuple[str, int]]) -> int:
    return round(sum(v for _, v in parts) / len(parts))


def _summary(parts: list[tuple[str, int]], ctx: ReportContext) -> str:
    value = _average(parts)
    period = "Semana" if ctx.kind is ReportKind.WEEKLY else "Mês"
    mood = (
        "excelente" if value >= 85 else "boa" if value >= 70 else "morna" if value >= 45
        else "difícil"
    )  # fmt: skip
    if ctx.kind is ReportKind.MONTHLY:
        mood = {"boa": "bom", "morna": "morno", "difícil": "difícil"}.get(mood, mood)
    if len(parts) == 1:
        return f"{period} {mood} em {parts[0][0]}."
    good = sum(1 for _, v in parts if v >= 70)
    text = f"{period} {mood}: {good} de {len(parts)} áreas foram bem."
    best = max(parts, key=lambda p: p[1])
    worst = min(parts, key=lambda p: p[1])
    if best[1] != worst[1]:
        text += f" Melhor: {best[0]}. Para cuidar: {worst[0]}."
    return text


TONE_ORDER = {"bad": 0, "warning": 1, "neutral": 2, "good": 3}


def _overview(
    sections: list[Section], ctx: ReportContext, names: dict[str, str], previous: int | None
) -> list[Section]:
    """Weekly/monthly reports open with a score, up to 3 alerts and one number per module."""
    head: list[Section] = []
    parts = score_parts(sections, names)
    if parts:
        score = Score(_average(parts), previous, _summary(parts, ctx), parts)
        title = "Nota da semana" if ctx.kind is ReportKind.WEEKLY else "Nota do mês"
        head.append(Section(title, [score], module="hub"))
    alerts = [b for s in sections for b in s.blocks if isinstance(b, Note) and b.alert and b.text]
    alerts.sort(key=lambda n: TONE_ORDER.get(n.tone, 2))
    if alerts:
        promoted = alerts[:3]
        head.append(Section("Atenção", [Note(n.text, n.tone) for n in promoted], module="hub"))
        for s in sections:  # say it once: the alert moves to the top
            s.blocks = [b for b in s.blocks if not any(b is n for n in promoted)]
        sections = [s for s in sections if s.blocks]
    items: list[Metric] = []
    seen: set[tuple[str, str]] = set()
    for section in sections:
        for block in section.blocks:
            if not isinstance(block, Metrics):
                continue
            for m in block.items:
                key = (section.module, m.label)
                if m.highlight and key not in seen:
                    seen.add(key)
                    items.append(Metric(m.label, m.value, m.hint, m.tone))
    if len({module for module, _ in seen}) >= 2:
        title = "Destaques da semana" if ctx.kind is ReportKind.WEEKLY else "Destaques do mês"
        rows = [Metrics(items[i : i + 4]) for i in range(0, len(items), 4)]
        head.append(Section(title, list(rows), module="hub"))
    return [*head, *sections]


def build_pdf(session: Session, settings: Settings, ctx: ReportContext) -> tuple[str, bytes]:
    sections = build_sections(session, settings, ctx)
    title = KIND_LABELS[ctx.kind]
    content = render(settings.app_name, title, subtitle(ctx), sections)
    filename = f"{ctx.kind.value}-{ctx.start.isoformat()}.pdf"
    return filename, content


def build_message(session: Session, settings: Settings, ctx: ReportContext) -> str:
    """WhatsApp text that goes with the PDF (*bold* is WhatsApp markup)."""
    parts = [f"*{KIND_LABELS[ctx.kind]}* · {subtitle(ctx)}"]
    for module in enabled_modules(settings):
        if module.report_message is None:
            continue
        try:
            lines = module.report_message(session, ctx)
        except Exception:  # the PDF still goes, with a shorter text
            log.exception("Report message failed for module %s", module.key)
            continue
        if lines:
            parts.append("\n".join(lines))
    return "\n\n".join(parts)


def generate(
    session: Session,
    settings: Settings,
    kind: ReportKind,
    *,
    ref: date | None = None,
    send: bool = True,
    trigger: str = "manual",
) -> ReportRun:
    ctx = period_for(kind, ref or clock.today(), settings)
    run = ReportRun(
        kind=kind.value,
        period_start=ctx.start,
        period_end=ctx.end,
        trigger=trigger,
        status="saved",
    )
    session.add(run)
    try:
        filename, content = build_pdf(session, settings, ctx)
        folder = Path(settings.reports_dir)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / filename).write_bytes(content)
        run.file_name = filename
    except Exception as exc:
        log.exception("Report generation failed")
        run.status, run.error = "error", f"Falha ao gerar o PDF: {type(exc).__name__}"
        session.commit()
        return run
    if send and settings.whatsapp_configured:
        caption = build_message(session, settings, ctx)
        try:
            send_document(settings, content, filename, caption)
            run.status, run.sent_at = "sent", datetime.now(UTC)
        except WhatsAppError as exc:
            run.status, run.error = "error", str(exc)
    session.commit()
    return run


def report_path(settings: Settings, run: ReportRun) -> Path | None:
    if not run.file_name:
        return None
    path = Path(settings.reports_dir) / run.file_name
    return path if path.is_file() else None
