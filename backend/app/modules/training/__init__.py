"""Training module: exercises, workouts and sets, progress charts, records and medals."""

from app.modules import Module


def _import_models() -> None:
    from app.modules.training import models  # noqa: F401


def _build() -> Module:
    from app.modules.training.api import router
    from app.modules.training.report import report_sections
    from app.modules.training.seed import seed

    return Module(
        key="training",
        name="Treino",
        routers=[router],
        seed=seed,
        import_models=_import_models,
        report_sections=report_sections,
    )


module = _build()
