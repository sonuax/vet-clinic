"""Послуги клініки (модуль названо catalog, щоб не плутати з пакетом services)."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Appointment, Service, User, UserRole
from app.schemas.service import ServiceCreate, ServiceUpdate
from app.services.common import apply_changes, paginate
from app.services.errors import ConflictError, NotFoundError


def get_service(db: Session, actor: User, service_id: int) -> Service:
    service = db.get(Service, service_id)
    if service is None or (actor.role == UserRole.OWNER and not service.is_active):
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
        query = query.where(Service.is_active)
    if is_active is not None:
        query = query.where(Service.is_active == is_active)
    if search:
        query = query.where(Service.name.icontains(search, autoescape=True))
    return paginate(db, query, limit, offset)


def _check_name(db: Session, name: str | None, service_id: int | None = None) -> None:
    if name is None:
        return
    found = db.scalar(select(Service.id).where(Service.name == name))
    if found is not None and found != service_id:
        raise ConflictError("Послуга з такою назвою вже існує")


def create_service(db: Session, data: ServiceCreate) -> Service:
    _check_name(db, data.name)
    service = Service(**data.model_dump())
    db.add(service)
    db.flush()
    return service


def update_service(db: Session, actor: User, service_id: int, data: ServiceUpdate) -> Service:
    service = get_service(db, actor, service_id)
    _check_name(db, data.name, service.id)
    apply_changes(service, data)
    db.flush()
    return service


def delete_service(db: Session, actor: User, service_id: int) -> None:
    service = get_service(db, actor, service_id)
    used = select(Appointment.id).where(Appointment.service_id == service.id).limit(1)
    if db.scalar(used) is not None:
        raise ConflictError("Послуга використана в прийомах: деактивуйте її замість видалення")
    db.delete(service)
    db.flush()
