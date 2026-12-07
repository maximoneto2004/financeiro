"""Nutrition module: tell your day by audio, foods matched to the TACO table, daily macros."""

from app.modules import Module


def _import_models() -> None:
    from app.modules.nutrition import models  # noqa: F401


def _build() -> Module:
    from app.modules.nutrition.api import router
    from app.modules.nutrition.report import report_sections

    return Module(
        key="nutrition",
        name="Alimentação",
        routers=[router],
        import_models=_import_models,
        report_sections=report_sections,
    )


module = _build()
