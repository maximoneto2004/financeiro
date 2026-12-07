"""Journal module: a quick daily entry with mood, energy and tags."""

from app.modules import Module


def _import_models() -> None:
    from app.modules.journal import models  # noqa: F401


def _build() -> Module:
    from app.modules.journal.api import router
    from app.modules.journal.report import report_sections

    return Module(
        key="journal",
        name="Diário",
        routers=[router],
        import_models=_import_models,
        report_sections=report_sections,
    )


module = _build()
