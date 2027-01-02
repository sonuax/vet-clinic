import datetime as dt
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

from app.models import AppointmentStatus
from app.schemas.common import Page


class Totals(BaseModel):
    # «прийоми» не враховують скасовані; дохід — лише завершені
    appointments: int
    scheduled: int
    completed: int
    no_show: int
    cancelled: int
    # завершені прийоми + стаціонар, виписаний за період
    revenue: Decimal
    hospital_revenue: Decimal
    # частка неявок серед прийомів, що вже відбулися або були пропущені, у відсотках
    no_show_rate: float | None


class VetRow(BaseModel):
    vet_id: int
    full_name: str
    appointments: int
    completed: int
    no_show: int
    revenue: Decimal
    no_show_rate: float | None


class ServiceRow(BaseModel):
    service_id: int | None
    name: str
    appointments: int
    revenue: Decimal
    share: float
    # лише рядок стаціонару: кількість діб виписаних за період (прийомів у нього немає)
    days: int | None = None


class ReportSummary(BaseModel):
    date_from: dt.date
    date_to: dt.date
    totals: Totals
    vets: list[VetRow]
    services: list[ServiceRow]


class AdminAppointment(BaseModel):
    id: int
    starts_at: datetime
    ends_at: datetime
    status: AppointmentStatus
    reason: str | None
    pet_id: int
    pet_name: str
    owner_name: str
    vet_id: int
    vet_name: str
    service_id: int | None
    service_name: str | None


class SeriesPoint(BaseModel):
    date: dt.date
    appointments: int


class Dashboard(BaseModel):
    period: Literal["week", "month", "year"]
    date_from: dt.date
    date_to: dt.date
    today_appointments: int
    totals: Totals
    # зміна до попереднього періоду, у відсотках; None, якщо раніше нічого не було
    appointments_change: float | None
    revenue_change: float | None
    new_patients: int
    # зараз у стаціонарі (від періоду не залежить)
    hospital_now: int
    reminders_sent: int
    reminders_failed: int
    reminders_change: float | None
    granularity: Literal["day", "month"]
    series: list[SeriesPoint]
    services: list[ServiceRow]
    vets: list[VetRow]
    recent: list[AdminAppointment]


class AppointmentPage(Page[AdminAppointment]):
    pass
