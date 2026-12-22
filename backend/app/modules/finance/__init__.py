"""Finance module: accounts, transactions, Open Finance sync, budgets and goals."""

from app.modules import Module


def _import_models() -> None:
    from app.modules.finance import models  # noqa: F401


def _build() -> Module:
    from app.modules.finance.ai_api import router as ai_router
    from app.modules.finance.api import router
    from app.modules.finance.dashboard_api import router as dashboard_router
    from app.modules.finance.goals_api import router as goals_router
    from app.modules.finance.import_api import router as import_router
    from app.modules.finance.invoices import on_linked_task
    from app.modules.finance.invoices_api import router as invoices_router
    from app.modules.finance.report import report_sections
    from app.modules.finance.rules_api import router as rules_router
    from app.modules.finance.scheduler import register_jobs
    from app.modules.finance.seed import seed
    from app.modules.finance.sync_api import router as sync_router
    from app.modules.finance.transactions_api import router as transactions_router

    return Module(
        key="finance",
        name="Finanças",
        routers=[
            router,
            ai_router,
            dashboard_router,
            goals_router,
            import_router,
            invoices_router,
            transactions_router,
            rules_router,
            sync_router,
        ],
        register_jobs=register_jobs,
        seed=seed,
        import_models=_import_models,
        report_sections=report_sections,
        on_linked_task=on_linked_task,
    )


module = _build()
