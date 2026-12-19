from fastapi import APIRouter

from app.core.deps import AdminUser, CurrentUser, DbSession, PageParams, PathId, Search
from app.schemas.common import Page
from app.schemas.service import ServiceCreate, ServiceRead, ServiceUpdate
from app.services import catalog

router = APIRouter(prefix="/services", tags=["services"])


@router.get("", response_model=Page[ServiceRead])
def list_services(
    db: DbSession,
    actor: CurrentUser,
    page: PageParams,
    is_active: bool | None = None,
    search: Search = None,
):
    return catalog.list_services(
        db, actor, is_active=is_active, search=search, limit=page.limit, offset=page.offset
    )


@router.post("", response_model=ServiceRead, status_code=201)
def create_service(data: ServiceCreate, db: DbSession, actor: AdminUser):
    service = catalog.create_service(db, data)
    db.commit()
    return service


@router.get("/{service_id}", response_model=ServiceRead)
def get_service(service_id: PathId, db: DbSession, actor: CurrentUser):
    return catalog.get_service(db, actor, service_id)


@router.patch("/{service_id}", response_model=ServiceRead)
def update_service(service_id: PathId, data: ServiceUpdate, db: DbSession, actor: AdminUser):
    service = catalog.update_service(db, actor, service_id, data)
    db.commit()
    return service


@router.delete("/{service_id}", status_code=204)
def delete_service(service_id: PathId, db: DbSession, actor: AdminUser) -> None:
    catalog.delete_service(db, actor, service_id)
    db.commit()
