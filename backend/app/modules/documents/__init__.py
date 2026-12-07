"""Documents module: expiry dates (IDs, passport, warranties, insurance) with reminders."""

from app.modules import Module


def _import_models() -> None:
    from app.modules.documents import models  # noqa: F401


def _build() -> Module:
    from app.modules.documents.api import router
    from app.modules.documents.report import report_sections
    from app.modules.documents.seed import seed

    return Module(
        key="documents",
        name="Documentos",
        routers=[router],
        seed=seed,
        import_models=_import_models,
        report_sections=report_sections,
    )


module = _build()
