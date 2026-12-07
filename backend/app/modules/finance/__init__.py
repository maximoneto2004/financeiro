"""Finance module: accounts, transactions, Open Finance sync, budgets and goals."""

from app.modules import Module


def _import_models() -> None:
    from app.modules.finance import models  # noqa: F401


def _build() -> Module:
    from app.modules.finance.api import router
    from app.modules.finance.scheduler import register_jobs
    from app.modules.finance.seed import seed
    from app.modules.finance.sync_api import router as sync_router

    return Module(
        key="finance",
        name="Finanças",
        routers=[router, sync_router],
        register_jobs=register_jobs,
        seed=seed,
        import_models=_import_models,
    )


module = _build()
