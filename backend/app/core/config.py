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
