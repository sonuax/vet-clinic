from datetime import datetime

from pydantic import BaseModel

from app.services.patients import PatientStatus
from app.schemas.common import ORMModel, Page
from app.schemas.hospital import HospitalStayDetails
from app.schemas.pet import PetRead


class LastVisit(ORMModel):
    starts_at: datetime
    service: str | None


class Patient(BaseModel):
    pet: PetRead
    last_visit: LastVisit | None
    on_treatment: bool
    vaccination_soon: bool
    # останній минулий прийом — неявка
    last_no_show: bool
    # тварина зараз у стаціонарі: з якого часу (госпіталізація), інакше null
    hospital_since: datetime | None
    # обчислюється при кожному запиті, не зберігається
    status: PatientStatus


class PatientPage(Page[Patient]):
    # у всій клініці, без урахування пошуку й фільтра
    pets_total: int
    owners_total: int


class UnclosedItem(BaseModel):
    appointment_id: int
    pet_id: int
    pet_name: str
    service: str | None
    starts_at: datetime


class NeedPlanItem(BaseModel):
    pet_id: int
    pet_name: str
    # лише записи цього лікаря: план створює автор запису
    record_id: int


class MissedItem(BaseModel):
    plan_id: int
    plan_title: str
    pet_id: int
    pet_name: str
    count: int
    # з них без відмітки («не відмічено»), решта — пропущені
    unmarked: int


class AttentionItems(BaseModel):
    """Конкретні справи лікаря: те, що лічать лічильники в Attention."""

    unclosed: list[UnclosedItem]
    need_plan: list[NeedPlanItem]
    missed: list[MissedItem]
    # скасовані через деактивацію акаунта власника
    cancelled: list[UnclosedItem]
    # стаціонар лікаря з минулою орієнтовною випискою (тварину не виписано): кнопка «Виписати»
    overdue_stays: list[HospitalStayDetails]


class Attention(BaseModel):
    """Лічильники «потрібні дії» лікаря; total — на дзвіночку, unclosed_appointments — на вкладці «Розклад»."""

    unclosed_appointments: int
    patients_need_plan: int
    missed_procedures: int
    cancelled_visits: int
    overdue_stays: int
    total: int
