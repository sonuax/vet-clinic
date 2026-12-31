from fastapi import APIRouter

from app.core.deps import DbSession, PathId, QueryId, StaffUser, VetUser
from app.models import UserRole
from app.schemas.template import (
    AppliedPlan,
    PlanTemplateApply,
    PlanTemplateCreate,
    PlanTemplateRead,
    PlanTemplateUpdate,
    RecordTemplateCreate,
    RecordTemplateRead,
    TemplateUpdate,
)
from app.services import templates
from app.services.errors import ForbiddenError

router = APIRouter(tags=["templates"])


def _inactive(actor, include_inactive: bool) -> bool:
    if include_inactive and actor.role != UserRole.ADMIN:
        raise ForbiddenError("Деактивовані шаблони бачить лише адміністратор")
    return include_inactive


@router.get("/record-templates", response_model=list[RecordTemplateRead])
def list_record_templates(db: DbSession, actor: StaffUser, service_id: QueryId = None, include_inactive: bool = False):
    """Активні шаблони висновку; з service_id — цієї послуги й загальні (спершу для послуги)."""
    return templates.list_record_templates(db, service_id, include_inactive=_inactive(actor, include_inactive))


@router.post("/record-templates", response_model=RecordTemplateRead, status_code=201)
def create_record_template(data: RecordTemplateCreate, db: DbSession, actor: StaffUser):
    template = templates.create_record_template(db, actor, data)
    db.commit()
    return template


@router.patch("/record-templates/{template_id}", response_model=RecordTemplateRead)
def update_record_template(template_id: PathId, data: TemplateUpdate, db: DbSession, actor: StaffUser):
    template = templates.update_record_template(db, actor, template_id, data)
    db.commit()
    return template


@router.get("/plan-templates", response_model=list[PlanTemplateRead])
def list_plan_templates(db: DbSession, actor: StaffUser, service_id: QueryId = None, include_inactive: bool = False):
    """Активні шаблони плану; з service_id — цієї послуги й загальні (спершу для послуги)."""
    return templates.list_plan_templates(db, service_id, include_inactive=_inactive(actor, include_inactive))


@router.post("/plan-templates", response_model=PlanTemplateRead, status_code=201)
def create_plan_template(data: PlanTemplateCreate, db: DbSession, actor: StaffUser):
    template = templates.create_plan_template(db, actor, data)
    db.commit()
    return template


@router.patch("/plan-templates/{template_id}", response_model=PlanTemplateRead)
def update_plan_template(template_id: PathId, data: PlanTemplateUpdate, db: DbSession, actor: StaffUser):
    template = templates.update_plan_template(db, actor, template_id, data)
    db.commit()
    return template


@router.post("/plan-templates/{template_id}/apply", response_model=AppliedPlan)
def apply_plan_template(template_id: PathId, data: PlanTemplateApply, db: DbSession, actor: VetUser):
    """Поля форми плану з шаблону для тварини: доза під її вагу, перша доза від сьогодні. Нічого не зберігає."""
    return templates.apply_plan_template(db, actor, template_id, data.pet_id)
