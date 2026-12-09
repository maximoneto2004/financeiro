"""Tasks module: a simple to-do list with due dates and priorities."""

from app.modules import Module


def _import_models() -> None:
    from app.modules.tasks import models  # noqa: F401


def _build() -> Module:
    from app.modules.tasks.api import router
    from app.modules.tasks.report import report_sections

    return Module(
        key="tasks",
        name="Tarefas",
        routers=[router],
        import_models=_import_models,
        report_sections=report_sections,
    )


module = _build()
