"""FastAPI application entry point: mounts the enabled modules."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api.core import router as core_router
from app.config import get_settings
from app.modules import enabled_modules
from app.reports.api import router as reports_router
from app.scheduler import start_scheduler, stop_scheduler

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
# httpx logs full request URLs at INFO; keep them out of the logs.
logging.getLogger("httpx").setLevel(logging.WARNING)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    start_scheduler(settings, enabled_modules(settings))
    yield
    stop_scheduler()


def create_app(*, with_scheduler: bool = True) -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name, version=__version__, lifespan=lifespan if with_scheduler else None
    )
    # Only the local Vite dev server may call the API from a browser.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(core_router)
    app.include_router(reports_router)
    for module in enabled_modules(settings):
        for router in module.routers:
            app.include_router(router)
    return app


app = create_app()
