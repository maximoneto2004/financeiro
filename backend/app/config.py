"""Application settings loaded from environment variables and the root `.env` file."""

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = REPO_ROOT / "data" / "financeiro.db"  # name kept for existing installs


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Meu Hub"
    # Enabled modules, comma-separated (available: finance, agenda, tasks, training)
    modules: str = "finance,agenda,tasks,training"

    database_url: str = f"sqlite:///{DEFAULT_DB_PATH.as_posix()}"
    api_host: str = "127.0.0.1"
    api_port: int = 8000
    timezone: str = "America/Fortaleza"

    # Pluggy / Meu Pluggy (phase 2)
    pluggy_client_id: str = ""
    pluggy_client_secret: SecretStr = SecretStr("")
    pluggy_item_ids: str = ""
    pluggy_base_url: str = "https://api.pluggy.ai"
    # Your own names (person and company), comma-separated: a Pix from one of them is money
    # you moved yourself (e.g. from an account that is not connected), not income.
    owner_names: str = ""
    sync_hour: int = 7
    scheduler_enabled: bool = True
    # First sync of an account reads this much history (Pluggy keeps up to 12 months).
    sync_history_days: int = 365
    # Later syncs re-read this window to pick up pending -> posted updates.
    sync_window_days: int = 60

    # WhatsApp reports via UAZAPI (phase 7, disabled until configured)
    uazapi_base_url: str = ""
    uazapi_token: SecretStr = SecretStr("")
    whatsapp_report_number: str = ""

    # Reports (phase 7): which ones run on their own, and when (local time).
    reports_dir: str = (REPO_ROOT / "data" / "reports").as_posix()
    reports_auto: str = "daily,weekly,monthly"
    report_daily_hour: int = 21
    report_weekly_day: str = "sun"  # mon..sun, the week ends on this day
    report_weekly_hour: int = 20
    report_monthly_day: int = 1  # covers the previous month
    report_monthly_hour: int = 9

    @property
    def module_keys(self) -> set[str]:
        keys = {key.strip().lower() for key in self.modules.split(",") if key.strip()}
        if "habits" in keys:  # older .env files: the to-do list lived in the habits module
            keys.add("tasks")
        return keys

    # AI (phase 8): local Ollama by default; a Claude or OpenAI key is optional.
    ai_provider: str = "auto"  # auto | ollama | anthropic | openai | off
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen2.5:7b"
    anthropic_api_key: SecretStr = SecretStr("")
    anthropic_model: str = "claude-opus-5-5"
    openai_api_key: SecretStr = SecretStr("")
    openai_model: str = ""
    # Google Calendar (agenda module): OAuth client of type "Desktop app" from Google Cloud.
    google_client_id: str = ""
    google_client_secret: SecretStr = SecretStr("")
    # Simpler alternative: the "secret address in iCal format" of each calendar, comma-separated.
    # These URLs are secrets (anyone with them can read the calendar): never log them.
    google_calendar_ics_urls: SecretStr = SecretStr("")
    agenda_sync_minutes: int = 30
    # Public address of the API, used for the OAuth redirect back from Google.
    api_base_url: str = "http://127.0.0.1:8000"
    # Where the browser app lives (the OAuth callback sends the user back there). In app mode the
    # API serves the built frontend itself; `scripts/dev.py` points this at Vite in dev mode.
    app_base_url: str = "http://127.0.0.1:8000"

    @property
    def agenda_ics_urls(self) -> list[str]:
        raw = self.google_calendar_ics_urls.get_secret_value()
        return [u.strip() for u in raw.replace("\n", ",").split(",") if u.strip()]

    @property
    def google_configured(self) -> bool:
        return bool(self.google_client_id and self.google_client_secret.get_secret_value())

    # Banco Inter PJ API (optional, phase 8): mTLS certificate from the Inter PJ app.
    inter_client_id: str = ""
    inter_client_secret: SecretStr = SecretStr("")
    inter_cert_path: str = ""
    inter_key_path: str = ""
    inter_account_number: str = ""  # conta corrente, digits only
    inter_base_url: str = "https://cdpj.partners.bancointer.com.br"

    # Wise API (optional): read-only personal API token from Wise > Settings > API tokens.
    # Business profiles too; balances and activities are read, never anything that moves money.
    wise_api_token: SecretStr = SecretStr("")
    wise_base_url: str = "https://api.wise.com"
    wise_sync_hours: int = 3

    @property
    def wise_configured(self) -> bool:
        return bool(self.wise_api_token.get_secret_value().strip())

    @property
    def inter_configured(self) -> bool:
        return bool(
            self.inter_client_id
            and self.inter_client_secret.get_secret_value()
            and self.inter_cert_path
            and self.inter_key_path
        )

    @property
    def reports_auto_kinds(self) -> set[str]:
        return {k.strip().lower() for k in self.reports_auto.split(",") if k.strip()}

    @property
    def pluggy_item_id_list(self) -> list[str]:
        return [item.strip() for item in self.pluggy_item_ids.split(",") if item.strip()]

    @property
    def owner_name_list(self) -> list[str]:
        return [n.strip() for n in self.owner_names.split(",") if n.strip()]

    @property
    def pluggy_configured(self) -> bool:
        return bool(
            self.pluggy_client_id
            and self.pluggy_client_secret.get_secret_value()
            and self.pluggy_item_id_list
        )

    @property
    def whatsapp_configured(self) -> bool:
        return bool(
            self.uazapi_base_url
            and self.uazapi_token.get_secret_value()
            and self.whatsapp_report_number
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
