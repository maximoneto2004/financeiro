"""Agenda module: the user's Google Calendar (read-only), shown in the hub and in reports."""

from app.modules import Module


def _import_models() -> None:
    from app.modules.agenda import models  # noqa: F401


def _build() -> Module:
    from app.modules.agenda.api import router
    from app.modules.agenda.jobs import register_jobs
    from app.modules.agenda.report import report_sections

    return Module(
        key="agenda",
        name="Agenda",
        routers=[router],
        register_jobs=register_jobs,
        import_models=_import_models,
        report_sections=report_sections,
    )


module = _build()
