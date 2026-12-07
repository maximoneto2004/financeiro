"""Habits module: daily habits with streaks and a to-do list."""

from app.modules import Module


def _import_models() -> None:
    from app.modules.habits import models  # noqa: F401


def _build() -> Module:
    from app.modules.habits.api import router
    from app.modules.habits.report import report_sections
    from app.modules.habits.seed import seed

    return Module(
        key="habits",
        name="Hábitos",
        routers=[router],
        seed=seed,
        import_models=_import_models,
        report_sections=report_sections,
    )


module = _build()
