"""Послуги клініки (модуль названо catalog, щоб не плутати з пакетом services)."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Appointment, HospitalStay, RecordType, Service, User, UserRole
from app.schemas.service import ServiceCreate, ServiceUpdate
from app.services.common import apply_changes, paginate
from app.services.errors import ConflictError, InvalidDataError, NotFoundError


def get_service(db: Session, actor: User, service_id: int) -> Service:
    service = db.get(Service, service_id)
    if service is None or (
        actor.role == UserRole.OWNER and (not service.is_active or service.record_type == RecordType.HOSPITAL)
    ):
        raise NotFoundError("Послугу не знайдено")
    return service


def list_services(
    db: Session,
    actor: User,
    *,
    is_active: bool | None,
    search: str | None,
    limit: int,
    offset: int,
):
    query = select(Service).order_by(Service.name, Service.id)
    if actor.role == UserRole.OWNER:
        # стаціонар власник не обирає: його призначає лікар у плані лікування
        query = query.where(Service.is_active, Service.record_type != RecordType.HOSPITAL)
    if is_active is not None:
        query = query.where(Service.is_active == is_active)
    if search:
        query = query.where(Service.name.icontains(search, autoescape=True))
    return paginate(db, query, limit, offset)


def active_services(db: Session) -> list[Service]:
    """Послуги, на які можна записатися (лендинг): без стаціонару."""
    return list(
        db.scalars(
            select(Service).where(Service.is_active, Service.record_type != RecordType.HOSPITAL).order_by(Service.id)
        )
    )


def _check_hospital_type(service: Service | None, record_type: RecordType | None) -> None:
    """Послуга стаціонару в клініці одна (створює міграція 0019): тип не призначається й не знімається."""
    was = service is not None and service.record_type == RecordType.HOSPITAL
    if record_type is None or (record_type == RecordType.HOSPITAL) == was:
        return
    raise InvalidDataError(
        "Тип «Стаціонар» має лише послуга «Стаціонар (доба)»"
        if record_type == RecordType.HOSPITAL
        else "Тип послуги стаціонару змінити не можна"
    )


def _check_name(db: Session, name: str | None, service_id: int | None = None) -> None:
    if name is None:
        return
    # порівнює та сама функція, що й в унікальному індексі: без урахування регістру й зайвих пробілів
    query = select(Service.id).where(func.lower(func.regexp_replace(func.btrim(Service.name), r"\s+", " ", "g")) == func.lower(name))
    if service_id is not None:
        query = query.where(Service.id != service_id)
    if db.scalar(query.limit(1)) is not None:
        raise ConflictError("Послуга з такою назвою вже існує")


def create_service(db: Session, data: ServiceCreate) -> Service:
    _check_name(db, data.name)
    _check_hospital_type(None, data.record_type)
    service = Service(**data.model_dump())
    db.add(service)
    db.flush()
    return service


def update_service(db: Session, actor: User, service_id: int, data: ServiceUpdate) -> Service:
    service = get_service(db, actor, service_id)
    _check_name(db, data.name, service.id)
    _check_hospital_type(service, data.record_type)
    apply_changes(service, data)
    db.flush()
    return service


def delete_service(db: Session, actor: User, service_id: int) -> None:
    service = get_service(db, actor, service_id)
    used = select(Appointment.id).where(Appointment.service_id == service.id).limit(1)
    stays = select(HospitalStay.id).where(HospitalStay.service_id == service.id).limit(1)
    if db.scalar(used) is not None or db.scalar(stays) is not None:
        raise ConflictError("Послуга використана в прийомах: деактивуйте її замість видалення")
    db.delete(service)
    db.flush()
