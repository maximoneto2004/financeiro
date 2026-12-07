"""Hub-level endpoints: health and the list of enabled modules."""

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import text

from app import __version__
from app.ai import ollama_available, provider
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


class AIStatusOut(BaseModel):
    provider: str | None
    model: str | None
    local: bool
    available: bool


@router.get("/ai/status", response_model=AIStatusOut)
def ai_status() -> AIStatusOut:
    """Which model answers AI features, and whether it can be reached right now."""
    settings = get_settings()
    chosen = provider(settings)
    if chosen is None:
        return AIStatusOut(provider=None, model=None, local=True, available=False)
    available = ollama_available(settings) if chosen.local else True
    return AIStatusOut(
        provider=chosen.name, model=chosen.model, local=chosen.local, available=available
    )
