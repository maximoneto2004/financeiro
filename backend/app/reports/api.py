"""Report endpoints: history, generate now (optionally send) and download the PDFs."""

from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel
from sqlalchemy import select

from app.api.deps import SessionDep
from app.config import get_settings
from app.core_models import ReportRun
from app.reports.blocks import ReportKind
from app.reports.service import build_pdf, generate, period_for, report_path

router = APIRouter(prefix="/api/reports", tags=["reports"])


class ReportRunOut(BaseModel):
    id: int
    kind: ReportKind
    period_start: dt.date
    period_end: dt.date
    created_at: dt.datetime
    trigger: str
    status: str
    sent_at: dt.datetime | None
    error: str | None
    has_file: bool


class ReportsInfoOut(BaseModel):
    whatsapp_configured: bool
    auto: list[ReportKind]
    daily_hour: int
    weekly_day: str
    weekly_hour: int
    monthly_day: int
    monthly_hour: int
    runs: list[ReportRunOut]


def _out(run: ReportRun) -> ReportRunOut:
    settings = get_settings()
    return ReportRunOut(
        id=run.id,
        kind=ReportKind(run.kind),
        period_start=run.period_start,
        period_end=run.period_end,
        created_at=run.created_at,
        trigger=run.trigger,
        status=run.status,
        sent_at=run.sent_at,
        error=run.error,
        has_file=report_path(settings, run) is not None,
    )


@router.get("", response_model=ReportsInfoOut)
def reports(session: SessionDep) -> ReportsInfoOut:
    settings = get_settings()
    runs = session.scalars(select(ReportRun).order_by(ReportRun.id.desc()).limit(30)).all()
    return ReportsInfoOut(
        whatsapp_configured=settings.whatsapp_configured,
        auto=[k for k in ReportKind if k.value in settings.reports_auto_kinds],
        daily_hour=settings.report_daily_hour,
        weekly_day=settings.report_weekly_day,
        weekly_hour=settings.report_weekly_hour,
        monthly_day=settings.report_monthly_day,
        monthly_hour=settings.report_monthly_hour,
        runs=[_out(r) for r in runs],
    )


@router.get("/preview/{kind}")
def preview(kind: ReportKind, session: SessionDep, date: dt.date | None = None) -> Response:
    """Build the PDF without saving or sending it."""
    from app import clock

    settings = get_settings()
    if date is None:
        today = clock.today()
        # The monthly preview shows the last closed month unless a date is given.
        date = today.replace(day=1) if kind is ReportKind.MONTHLY else today
    ctx = period_for(kind, date, settings)
    filename, content = build_pdf(session, settings, ctx)
    session.commit()  # persists caches (exchange rate) touched while building
    return Response(
        content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{filename}"'},
    )


class GenerateIn(BaseModel):
    date: dt.date | None = None
    send: bool = True


@router.post("/{kind}", response_model=ReportRunOut)
def generate_now(kind: ReportKind, body: GenerateIn, session: SessionDep) -> ReportRunOut:
    run = generate(session, get_settings(), kind, ref=body.date, send=body.send)
    return _out(run)


@router.get("/{run_id}/pdf")
def download(run_id: int, session: SessionDep) -> FileResponse:
    run = session.get(ReportRun, run_id)
    path = report_path(get_settings(), run) if run else None
    if path is None:
        raise HTTPException(404, "Arquivo do relatório não encontrado")
    return FileResponse(
        path, media_type="application/pdf", filename=path.name, content_disposition_type="inline"
    )
