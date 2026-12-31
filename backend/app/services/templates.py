"""Шаблони висновку прийому й плану лікування (`models/template.py`).

Спільні для всіх лікарів клініки; змінює чи деактивує автор або адміністратор. Шаблон плану лише
заповнює форму: доза за вагою рахується під вагу поточної тварини, дата першої дози — від сьогодні.
"""

from datetime import datetime, timedelta

from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from app.models import PlanTemplate, PlanTemplateItem, RecordTemplate, RecordType, Service, User, UserRole
from app.schemas.template import PlanTemplateCreate, PlanTemplateUpdate, RecordTemplateCreate, TemplateUpdate
from app.services import drugs, pets, scheduling, treatment_schedule
from app.services.common import apply_changes
from app.services.errors import ForbiddenError, InvalidDataError, NotFoundError
from app.services.medical_records import FIELDS, LABELS

# текстові поля запису, які можна зберегти в шаблоні (без ваги, дат і «Подальших дій» — це окремі колонки)
TEXT_FIELDS = frozenset({"complaints", "examination", "diagnosis", "recommendations", "notes", "vaccine_name", "vaccine_batch"})
MAX_DAY_OFFSET = 30


def _service(db: Session, service_id: int | None) -> Service | None:
    if service_id is None:
        return None
    service = db.get(Service, service_id)
    if service is None:
        raise InvalidDataError("Послугу не знайдено")
    return service


def _ordered(statement, model, service_id: int | None, include_inactive: bool):
    """Активні шаблони; з service_id — цієї послуги й загальні, спершу для послуги."""
    if not include_inactive:
        statement = statement.where(model.is_active)
    if service_id is not None:
        statement = statement.where(or_(model.service_id == service_id, model.service_id.is_(None)))
        statement = statement.order_by(case((model.service_id == service_id, 0), else_=1))
    return statement.order_by(func.lower(model.name), model.id)


def _check_owner(actor: User, template) -> None:
    if actor.role != UserRole.ADMIN and template.created_by_id != actor.id:
        raise ForbiddenError("Змінити шаблон може лише його автор або адміністратор")


# --- шаблони висновку ---


def list_record_templates(db: Session, service_id: int | None, *, include_inactive: bool = False) -> list[RecordTemplate]:
    statement = _ordered(select(RecordTemplate), RecordTemplate, service_id, include_inactive)
    return list(db.scalars(statement).unique())


def create_record_template(db: Session, actor: User, data: RecordTemplateCreate) -> RecordTemplate:
    service = _service(db, data.service_id)
    kind = service.record_type if service else None
    values = {name: value for name, value in data.fields.model_dump(exclude_none=True).items() if value}
    allowed = TEXT_FIELDS & FIELDS[kind] if kind else TEXT_FIELDS
    if extra := sorted(set(values) - allowed, key=list(LABELS).index):
        raise InvalidDataError(
            f"Для послуги «{service.name}» у шаблоні не може бути полів: {', '.join(LABELS[name] for name in extra)}"
        )
    if data.needs_treatment_plan and kind == RecordType.VACCINATION:
        raise InvalidDataError("Після вакцинації план лікування не призначається")
    if data.plan_template_id is not None:
        if not data.needs_treatment_plan:
            raise InvalidDataError("Шаблон плану вказується лише разом із «Потрібен план лікування»")
        plan = db.get(PlanTemplate, data.plan_template_id)
        if plan is None or not plan.is_active:
            raise InvalidDataError("Шаблон плану не знайдено")
    if not values and not data.needs_treatment_plan:
        raise InvalidDataError("Шаблон порожній: заповніть хоча б одне поле")
    template = RecordTemplate(
        name=data.name,
        service_id=data.service_id,
        fields=values,
        needs_treatment_plan=data.needs_treatment_plan,
        plan_template_id=data.plan_template_id,
        created_by_id=actor.id,
    )
    db.add(template)
    db.flush()
    db.refresh(template)
    return template


def update_record_template(db: Session, actor: User, template_id: int, data: TemplateUpdate) -> RecordTemplate:
    template = db.get(RecordTemplate, template_id)
    if template is None:
        raise NotFoundError("Шаблон не знайдено")
    _check_owner(actor, template)
    apply_changes(template, data)
    db.flush()
    return template


# --- шаблони плану ---


def list_plan_templates(db: Session, service_id: int | None, *, include_inactive: bool = False) -> list[PlanTemplate]:
    statement = _ordered(select(PlanTemplate), PlanTemplate, service_id, include_inactive)
    return list(db.scalars(statement).unique())


def _item(prescription, position: int, today) -> PlanTemplateItem:
    """Призначення форми → призначення шаблону: дата першої дози стає годиною й зсувом від сьогодні."""
    local = prescription.first_dose_at.astimezone(scheduling.clinic_tz())
    offset = max(0, (local.date() - today).days)
    if offset > MAX_DAY_OFFSET:
        raise InvalidDataError(f"«{prescription.name}»: у шаблоні перша доза — не пізніше ніж через {MAX_DAY_OFFSET} днів")
    values = prescription.model_dump(exclude={"first_dose_at"})
    return PlanTemplateItem(
        **values,
        first_dose_time=local.time().replace(second=0, microsecond=0),
        first_dose_day_offset=offset,
        position=position,
    )


def create_plan_template(db: Session, actor: User, data: PlanTemplateCreate) -> PlanTemplate:
    _service(db, data.service_id)
    today = scheduling.local_day(scheduling.now())
    for prescription in data.prescriptions:
        treatment_schedule.check_prescription(prescription)
        drugs.linked_drug(db, prescription.kind, prescription.drug_id)
    template = PlanTemplate(
        name=data.name,
        title=data.title,
        service_id=data.service_id,
        created_by_id=actor.id,
        items=[_item(prescription, index, today) for index, prescription in enumerate(data.prescriptions)],
    )
    db.add(template)
    db.flush()
    db.refresh(template)
    return template


def update_plan_template(db: Session, actor: User, template_id: int, data: PlanTemplateUpdate) -> PlanTemplate:
    template = db.get(PlanTemplate, template_id)
    if template is None:
        raise NotFoundError("Шаблон не знайдено")
    _check_owner(actor, template)
    apply_changes(template, data)
    db.flush()
    return template


def first_dose_at(item: PlanTemplateItem, today) -> tuple[datetime, bool]:
    """Сьогодні + зсув о годині першої дози (час клініки). Якщо цей час уже минув — на наступний день."""
    tz = scheduling.clinic_tz()
    earliest = scheduling.now() + treatment_schedule.CLOCK_SLACK
    day = today + timedelta(days=item.first_dose_day_offset)
    moment = datetime.combine(day, item.first_dose_time, tzinfo=tz)
    shifted = False
    while moment < earliest:
        day += timedelta(days=1)
        moment = datetime.combine(day, item.first_dose_time, tzinfo=tz)
        shifted = True
    return moment, shifted


def apply_plan_template(db: Session, actor: User, template_id: int, pet_id: int) -> dict:
    """Шаблон → поля форми плану для тварини. Нічого не зберігає."""
    template = db.get(PlanTemplate, template_id)
    if template is None or not template.is_active:
        raise NotFoundError("Шаблон не знайдено")
    pet = pets.get_pet(db, actor, pet_id)  # чужий пацієнт: 404
    today = scheduling.local_day(scheduling.now())
    prescriptions = []
    for item in template.items:
        moment, shifted = first_dose_at(item, today)
        # деактивований згодом препарат лишається лише назвою
        drug = item.drug if item.drug and item.drug.is_active else None
        prescriptions.append(
            {
                "kind": item.kind,
                "name": item.name,
                "drug_id": drug.id if drug else None,
                "drug": drug,
                "dosage": item.dosage,
                "dose_mg_per_kg": item.dose_mg_per_kg,
                "place": item.place,
                "on_missed": item.on_missed,
                "interval_hours": item.interval_hours,
                "duration_days": item.duration_days,
                "first_dose_at": moment,
                "notes": item.notes,
                "unmarked_alert": item.unmarked_alert,
                "unmarked_threshold": item.unmarked_threshold,
                "dose_mg": treatment_schedule.dose_for(pet.weight_kg, item.dose_mg_per_kg),
                "shifted": shifted,
            }
        )
    return {"title": template.title, "prescriptions": prescriptions}
