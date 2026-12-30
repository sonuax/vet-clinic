from fastapi import APIRouter

from app.core.deps import (
    ClinicalUser,
    DbSession,
    PageParams,
    PathId,
    QueryId,
    Search,
    VetUser,
)
from app.schemas.common import Page
from app.schemas.medical_record import (
    MedicalRecordCreate,
    MedicalRecordRead,
    MedicalRecordUpdate,
)
from app.services import medical_records

router = APIRouter(prefix="/medical-records", tags=["medical-records"])


@router.get("", response_model=Page[MedicalRecordRead])
def list_records(
    db: DbSession,
    actor: ClinicalUser,
    page: PageParams,
    pet_id: QueryId = None,
    vet_id: QueryId = None,
    search: Search = None,
):
    return medical_records.list_records(
        db,
        actor,
        pet_id=pet_id,
        vet_id=vet_id,
        search=search,
        limit=page.limit,
        offset=page.offset,
    )


@router.post("", response_model=MedicalRecordRead, status_code=201)
def create_record(data: MedicalRecordCreate, db: DbSession, actor: VetUser):
    record = medical_records.create_record(db, actor, data)
    db.commit()
    return record


@router.get("/{record_id}", response_model=MedicalRecordRead)
def get_record(record_id: PathId, db: DbSession, actor: ClinicalUser):
    return medical_records.get_record(db, actor, record_id)


@router.patch("/{record_id}", response_model=MedicalRecordRead)
def update_record(record_id: PathId, data: MedicalRecordUpdate, db: DbSession, actor: VetUser):
    record = medical_records.update_record(db, actor, record_id, data)
    db.commit()
    return record


@router.patch("/{record_id}/no-plan", response_model=MedicalRecordRead)
def mark_no_plan(record_id: PathId, db: DbSession, actor: VetUser):
    """«План не потрібен»: лише автор запису; працює й після строку редагування."""
    record = medical_records.mark_no_plan(db, actor, record_id)
    db.commit()
    return record


@router.delete("/{record_id}", status_code=204)
def delete_record(record_id: PathId, db: DbSession, actor: VetUser) -> None:
    medical_records.delete_record(db, actor, record_id)
    db.commit()
