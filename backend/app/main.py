"""FastAPI application entry point: mounts the enabled modules."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.responses import Response
from starlette.staticfiles import StaticFiles
from starlette.types import Scope

from app import __version__
from app.api.core import router as core_router
from app.config import get_settings
from app.modules import enabled_modules
from app.reports.api import router as reports_router
from app.scheduler import start_scheduler, stop_scheduler

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
# httpx logs full request URLs at INFO; keep them out of the logs.
logging.getLogger("httpx").setLevel(logging.WARNING)


# `npm run build` output; `scripts/dev.py --app` builds it and the API serves it on its own port.
FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"


class FrontendFiles(StaticFiles):
    """The built frontend. Hashed assets are cached for good; everything else is revalidated
    so a rebuild shows up on the next reload."""

    def file_response(
        self, full_path: Any, stat_result: Any, scope: Scope, status_code: int = 200
    ) -> Response:
        response = super().file_response(full_path, stat_result, scope, status_code)
        if scope["path"].startswith("/assets/"):
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        else:
            response.headers["Cache-Control"] = "no-cache"
        return response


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
    # The app uses hash routes (#/hoje), so the files themselves are all there is to serve.
    # Mounted last so every /api route wins.
    if (FRONTEND_DIST / "index.html").exists():
        app.mount("/", FrontendFiles(directory=FRONTEND_DIST, html=True), name="frontend")
    return app


app = create_app()
