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
from app.reports.blocks import KIND_LABELS, Metric, Metrics, ReportContext, ReportKind, Section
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


def build_sections(session: Session, settings: Settings, ctx: ReportContext) -> list[Section]:
    sections: list[Section] = []
    for module in enabled_modules(settings):
        if module.report_sections is None:
            continue
        try:
            for section in module.report_sections(session, ctx):
                section.module = module.key
                sections.append(section)
        except Exception:  # one broken module must not block the whole report
            log.exception("Report sections failed for module %s", module.key)
            sections.append(Section(f"{module.name}: erro ao montar esta parte", module=module.key))
    return _with_highlights(sections, ctx)


def _with_highlights(sections: list[Section], ctx: ReportContext) -> list[Section]:
    """Weekly/monthly reports open with one headline number per module ("Destaques")."""
    if ctx.kind is ReportKind.DAILY:
        return sections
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
    if len({module for module, _ in seen}) < 2:
        return sections  # a single module: its own section already says it
    title = "Destaques da semana" if ctx.kind is ReportKind.WEEKLY else "Destaques do mês"
    rows = [Metrics(items[i : i + 4]) for i in range(0, len(items), 4)]
    return [Section(title, list(rows), module="hub"), *sections]


def build_pdf(session: Session, settings: Settings, ctx: ReportContext) -> tuple[str, bytes]:
    sections = build_sections(session, settings, ctx)
    title = KIND_LABELS[ctx.kind]
    content = render(settings.app_name, title, subtitle(ctx), sections)
    filename = f"{ctx.kind.value}-{ctx.start.isoformat()}.pdf"
    return filename, content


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
        caption = f"{KIND_LABELS[kind]} · {subtitle(ctx)}"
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
