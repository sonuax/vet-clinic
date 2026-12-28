from datetime import time
from functools import lru_cache
from pathlib import Path
from typing import Annotated
from zoneinfo import ZoneInfo

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    database_url: str = "postgresql+psycopg://vet:vet@localhost:5433/vet_clinic"
    jwt_secret: str = Field(min_length=32)
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60

    # розклад клініки (місцевий час)
    clinic_timezone: str = "Europe/Kyiv"
    clinic_open: time = time(9, 0)
    clinic_close: time = time(18, 0)
    slot_step_minutes: int = Field(default=15, ge=5, le=240)
    # вихідні дні тижня: 1 — понеділок … 7 — неділя
    clinic_days_off: set[Annotated[int, Field(ge=1, le=7)]] = {7}

    # графік лікування: нічне вікно (місцевий час) і мінімум між різними призначеннями
    night_start: time = time(23, 0)
    night_end: time = time(7, 0)
    procedure_min_gap_minutes: int = Field(default=30, ge=0, le=720)

    # нагадування: планувальник і канали. Без налаштувань канал просто вимкнено.
    scheduler_enabled: bool = True
    reminder_check_seconds: int = Field(default=60, ge=1, le=3600)
    reminder_max_retries: int = Field(default=3, ge=0, le=10)
    reminder_retry_minutes: int = Field(default=2, ge=1, le=120)
    smtp_host: str = ""
    smtp_port: int = 1025
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "VetConnect <noreply@vetconnect.local>"
    smtp_starttls: bool = False
    telegram_bot_token: str = ""
    # якщо не задано, ім'я бота береться з Telegram (getMe)
    telegram_bot_username: str = ""
    telegram_link_minutes: int = Field(default=15, ge=1, le=1440)
    # скільки діє посилання для відновлення пароля з листа
    password_reset_minutes: int = Field(default=30, ge=5, le=1440)

    # адреса сайту для посилань у листах і Telegram
    site_url: str = "http://localhost:5173"

    media_dir: Path = BACKEND_DIR / "media"

    @field_validator("clinic_timezone")
    @classmethod
    def known_timezone(cls, value: str) -> str:
        ZoneInfo(value)
        return value

    @model_validator(mode="after")
    def opens_before_closing(self):
        if self.clinic_open >= self.clinic_close:
            raise ValueError("CLINIC_OPEN має бути раніше за CLINIC_CLOSE")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
