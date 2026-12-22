"""Module registry. Each life area (finance, agenda, training…) is a self-contained module.

A module brings its own models, API routers, scheduled jobs and seed data. Which modules are
active comes from the MODULES setting (comma-separated keys), so anyone can clone the project
and turn on only what they use.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from fastapi import APIRouter
from sqlalchemy.orm import Session

from app.config import Settings

if TYPE_CHECKING:
    from app.reports.blocks import ReportContext, Section


@dataclass(frozen=True)
class SeedOptions:
    demo: bool = False  # add demo data even if the database is not new
    no_demo: bool = False
    clear_demo: bool = False


@dataclass(frozen=True)
class Module:
    key: str
    name: str
    routers: list[APIRouter] = field(default_factory=list)
    register_jobs: Callable[[Any, Settings], None] | None = None
    seed: Callable[[Session, SeedOptions], list[str]] | None = None
    """Seeds defaults/demo data; returns human-readable log lines."""
    import_models: Callable[[], None] | None = None
    report_sections: Callable[[Session, ReportContext], list[Section]] | None = None
    """Sections this module adds to the daily/weekly/monthly PDF reports."""
    report_message: Callable[[Session, ReportContext], list[str]] | None = None
    """Lines this module adds to the WhatsApp text that goes with the PDF."""
    refresh: Callable[[], None] | None = None
    """Pulls new data from outside; runs right before a scheduled report. Must not raise."""


def all_modules() -> list[Module]:
    from app.modules.agenda import module as agenda
    from app.modules.finance import module as finance
    from app.modules.tasks import module as tasks
    from app.modules.training import module as training

    return [finance, agenda, tasks, training]


def enabled_modules(settings: Settings) -> list[Module]:
    wanted = settings.module_keys
    return [m for m in all_modules() if m.key in wanted]


def import_all_models() -> None:
    """Register every module's tables on Base.metadata (used by Alembic)."""
    from app import core_models  # noqa: F401

    for module in all_modules():
        if module.import_models:
            module.import_models()
