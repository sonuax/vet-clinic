from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import AwareDatetime, computed_field

from app.models import HospitalStayStatus
from app.schemas.common import InputModel, ORMModel, PatchModel
from app.services import hospital, scheduling


class HospitalInput(InputModel):
    """Стаціонар у формі плану; без нього — типові дати з процедур «у стаціонарі»."""

    admitted_at: AwareDatetime
    planned_discharge_at: AwareDatetime


class HospitalEstimate(ORMModel):
    """Попередній перегляд: орієнтовні доби й вартість за поточною ціною послуги."""

    admitted_at: datetime
    planned_discharge_at: datetime
    price_per_day: Decimal
    days: int
    total: Decimal


class HospitalStayRead(ORMModel):
    id: int
    plan_id: int
    plan_title: str
    pet_id: int
    pet_name: str
    vet_id: int
    vet_name: str
    service_id: int
    # ціна доби на момент госпіталізації
    price_per_day: Decimal
    admitted_at: datetime
    planned_discharge_at: datetime
    discharged_at: datetime | None
    # підсумок виписки; у активного — null (поточні значення в current_*)
    days: int | None
    total: Decimal | None
    status: HospitalStayStatus

    @computed_field
    @property
    def current_days(self) -> int:
        """Діб на зараз (для виписаного — підсумок)."""
        return self.days if self.days is not None else hospital.days_between(self.admitted_at, scheduling.now())

    @computed_field
    @property
    def current_total(self) -> Decimal:
        return self.total if self.total is not None else hospital.charge(self.price_per_day, self.admitted_at, scheduling.now())[1]

    @computed_field
    @property
    def overdue(self) -> bool:
        """Орієнтовна виписка минула, а тварину не виписано."""
        return self.status == HospitalStayStatus.ACTIVE and self.planned_discharge_at < scheduling.now()


class HospitalStayDetails(HospitalStayRead):
    # невідмічені процедури «у стаціонарі» після цього моменту: для діалогу «Виписати»
    remaining: int


class HospitalStayUpdate(PatchModel):
    planned_discharge_at: AwareDatetime


class DischargeRequest(InputModel):
    # доля невідмічених процедур «у стаціонарі» після виписки; якщо їх немає — ігнорується
    remaining: Literal["home", "cancel"] | None = None
