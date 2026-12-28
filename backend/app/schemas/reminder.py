from datetime import datetime

from pydantic import BaseModel

from app.models import ProcedureStatus, ReminderChannel, ReminderKind, ReminderStatus, TreatmentPlace
from app.schemas.common import ORMModel, InputModel


class ReminderRead(BaseModel):
    id: int
    kind: ReminderKind
    channel: ReminderChannel
    status: ReminderStatus
    remind_at: datetime
    event_at: datetime
    sent_at: datetime | None
    read_at: datetime | None
    error: str | None
    title: str
    details: str
    pet_id: int
    pet_name: str
    pet_species: str
    pet_species_group: str
    pet_photo_url: str | None
    owner_name: str
    appointment_id: int | None
    procedure_id: int | None
    medical_record_id: int | None = None
    plan_id: int | None = None
    # лікар прийому чи запису: для «Записатися» на повторний огляд до того самого лікаря
    vet_id: int | None = None
    # послуга прийому: для «Обрати інший час» після скасування клінікою
    service_id: int | None = None
    # після скасування клінікою власник уже записав тварину на ту саму послугу: замість кнопки — «Ви вже записалися»
    rebooked: bool = False
    # для нагадувань про процедуру: де виконується й чи вже відмічена (кнопки «Виконано» / «Пропущено»)
    procedure_place: TreatmentPlace | None = None
    procedure_status: ProcedureStatus | None = None


class ChannelAvailability(BaseModel):
    """Які канали налаштовано на сервері (на сайті — завжди)."""

    email: bool
    telegram: bool


class SendTestChannel(BaseModel):
    channel: ReminderChannel
    ok: bool
    # текст помилки, якщо ok = false
    error: str | None


class SendTestResult(BaseModel):
    results: list[SendTestChannel]
    # через скільки секунд можна надіслати наступне тестове
    retry_after: int


class UnreadCount(BaseModel):
    count: int


class NotificationSettings(InputModel):
    notify_email: bool | None = None
    notify_telegram: bool | None = None


class TelegramLink(BaseModel):
    url: str
    expires_at: datetime
