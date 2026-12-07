"""Local date helpers. The user's timezone comes from settings (default America/Fortaleza)."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

from app.config import get_settings


def today() -> date:
    return datetime.now(ZoneInfo(get_settings().timezone)).date()
