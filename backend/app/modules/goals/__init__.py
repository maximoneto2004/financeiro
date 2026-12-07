"""Life goals module: goals with milestones or a number to reach, and their pace."""

from app.modules import Module


def _import_models() -> None:
    from app.modules.goals import models  # noqa: F401


def _build() -> Module:
    from app.modules.goals.api import router
    from app.modules.goals.report import report_sections
    from app.modules.goals.seed import seed

    return Module(
        key="goals",
        name="Metas de vida",
        routers=[router],
        seed=seed,
        import_models=_import_models,
        report_sections=report_sections,
    )


module = _build()
