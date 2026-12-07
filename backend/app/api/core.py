"""Hub-level endpoints: health and the list of enabled modules."""

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import text

from app import __version__
from app.api.deps import SessionDep
from app.config import get_settings
from app.modules import enabled_modules

router = APIRouter(prefix="/api", tags=["core"])


class ModuleOut(BaseModel):
    key: str
    name: str


class HealthOut(BaseModel):
    status: str
    version: str
    app_name: str
    modules: list[ModuleOut]


@router.get("/health", response_model=HealthOut)
def health(session: SessionDep) -> HealthOut:
    session.execute(text("SELECT 1"))
    settings = get_settings()
    return HealthOut(
        status="ok",
        version=__version__,
        app_name=settings.app_name,
        modules=[ModuleOut(key=m.key, name=m.name) for m in enabled_modules(settings)],
    )
