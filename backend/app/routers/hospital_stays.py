from fastapi import APIRouter

from app.core.deps import DbSession, PageParams, PathId, StaffUser, VetUser
from app.schemas.common import Page
from app.schemas.hospital import DischargeRequest, HospitalStayDetails, HospitalStayUpdate
from app.services import hospital, reminders

router = APIRouter(prefix="/hospital-stays", tags=["hospital-stays"])


@router.get("", response_model=Page[HospitalStayDetails])
def list_stays(db: DbSession, actor: StaffUser, page: PageParams, active: bool | None = None):
    """Лікар — стаціонар своїх пацієнтів, адміністратор — усіх. Власник бачить стаціонар у складі плану."""
    return hospital.list_stays(db, actor, active=active, limit=page.limit, offset=page.offset)


@router.patch("/{stay_id}", response_model=HospitalStayDetails)
def update_stay(stay_id: PathId, data: HospitalStayUpdate, db: DbSession, actor: VetUser):
    """Змінити орієнтовну виписку: лише лікар, який призначив стаціонар (автор плану)."""
    stay = hospital.update_stay(db, actor, stay_id, data.planned_discharge_at)
    db.commit()
    return stay


@router.post("/{stay_id}/discharge", response_model=HospitalStayDetails)
def discharge(stay_id: PathId, data: DischargeRequest, db: DbSession, actor: VetUser):
    """Виписати зараз: доби й сума; решта процедур «у стаціонарі» — «вдома» або скасовано."""
    stay = hospital.discharge_stay(db, actor, stay_id, data.remaining)
    db.commit()
    reminders.send_notices(db, plan_id=stay.plan_id)
    return stay
