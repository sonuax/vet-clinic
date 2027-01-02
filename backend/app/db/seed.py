"""Демо-дані: користувачі, послуги, тварини, довідник препаратів. Запуск: python -m app.db.seed (повторний запуск безпечний)."""

from datetime import date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.models import (
    AllergenGroup,
    Appointment,
    AppointmentStatus,
    Drug,
    MedicalRecord,
    MissedPolicy,
    Pet,
    PlanTemplate,
    PlanTemplateItem,
    Prescription,
    PrescriptionKind,
    RecordTemplate,
    RecordType,
    Service,
    Sex,
    TreatmentPlace,
    TreatmentPlan,
    UserRole,
)
from app.services import drugs, specialization, users

DEMO_USERS = [
    ("admin@example.com", "Admin123!", "Ірина Бондар", UserRole.ADMIN),
    ("vet@example.com", "Vet12345!", "Андрій Мельник", UserRole.VET),
    ("surgeon@example.com", "Vet12345!", "Олег Савчук", UserRole.VET),
    ("exotic@example.com", "Vet12345!", "Наталія Гончар", UserRole.VET),
    ("owner@example.com", "Owner123!", "Олена Коваль", UserRole.OWNER),
]


OLD_DEMO_NAMES = ["Адміністратор Демо", "Ветеринар Демо", "Власник Демо"]

# назва, ціна (грн), тривалість (хв), чи обов'язковий опис скарги, тип форми «Завершити прийом»
DEMO_SERVICES = [
    ("Профілактичний огляд", "450.00", 30, False, RecordType.EXAM),
    ("Прийом при захворюванні", "650.00", 40, True, RecordType.EXAM),
    ("Вакцинація", "600.00", 20, False, RecordType.VACCINATION),
    ("Аналізи", "350.00", 15, False, RecordType.PROCEDURE),
    ("УЗД", "900.00", 40, False, RecordType.PROCEDURE),
    ("Чистка зубів", "1800.00", 60, False, RecordType.PROCEDURE),
    ("Обробка від паразитів", "400.00", 20, False, RecordType.PROCEDURE),
    # ціна доби в стаціонарі; тривалість не використовується (як прийом не записується)
    ("Стаціонар (доба)", "450.00", 1440, False, RecordType.HOSPITAL),
]

# демо-послуги з попередніх версій: не видаляємо (на них є прийоми), а деактивуємо
RETIRED_SERVICES = ["Первинний огляд", "Повторний огляд", "Чищення зубів", "Термінова допомога"]

DEMO_OWNER_EMAIL = "owner@example.com"

# спеціалізація лікарів: (спеціалізація, послуги, види тварин)
DEMO_SPECIALIZATIONS = {
    "vet@example.com": (
        "Терапевт",
        ["Профілактичний огляд", "Прийом при захворюванні", "Вакцинація", "Аналізи", "Обробка від паразитів"],
        ["кіт", "собака"],
    ),
    "surgeon@example.com": ("Хірург-стоматолог", ["Чистка зубів", "УЗД"], ["кіт", "собака"]),
    "exotic@example.com": (
        "Екзотолог",
        ["Профілактичний огляд", "Прийом при захворюванні", "Вакцинація", "Аналізи"],
        ["птах", "гризун", "інше"],
    ),
}

DEMO_PETS = [
    {
        "name": "Барсик",
        "species_group": "кіт",
        "species": "Кіт",
        "breed": "Британська короткошерста",
        "sex": Sex.MALE,
        "microchip": "900000000000001",
        "birth_date": date(2021, 4, 12),
        "weight_kg": Decimal("5.40"),
    },
    {
        "name": "Луна",
        "species_group": "собака",
        "species": "Собака",
        "breed": "Лабрадор",
        "sex": Sex.FEMALE,
        "microchip": "900000000000002",
        "birth_date": date(2019, 9, 3),
        "weight_kg": Decimal("28.00"),
    },
    {
        "name": "Кеша",
        "species_group": "птах",
        "species": "Папуга",
        "breed": "Хвилястий",
        "sex": Sex.UNKNOWN,
        "birth_date": date(2024, 2, 20),
        "weight_kg": Decimal("0.04"),
    },
]


def seed_users(db: Session) -> int:
    created = 0
    for email, password, full_name, role in DEMO_USERS:
        user = users.get_by_email(db, email)
        # імена з попередніх версій seed; змінені вручну не чіпаємо
        if user and user.full_name in OLD_DEMO_NAMES:
            user.full_name = full_name
        if user is None:
            users.create_user(db, email=email, password=password, full_name=full_name, role=role)
            created += 1
    return created


def seed_services(db: Session) -> int:
    existing = {service.name: service for service in db.scalars(select(Service))}
    for name in RETIRED_SERVICES:
        if name in existing:
            existing[name].is_active = False
    # УЗД мала інші демо-значення; змінені адміністратором не чіпаємо
    scan = existing.get("УЗД")
    if scan and (scan.price, scan.duration_minutes) == (Decimal("700.00"), 30):
        scan.price, scan.duration_minutes = Decimal("900.00"), 40
    new = [
        Service(
            name=name,
            price=Decimal(price),
            duration_minutes=minutes,
            requires_reason=required,
            record_type=record_type,
        )
        for name, price, minutes, required, record_type in DEMO_SERVICES
        if name not in existing
        # стаціонар у клініці один (міграція 0019 уже могла створити його з іншою назвою)
        and not (record_type == RecordType.HOSPITAL and any(s.record_type == RecordType.HOSPITAL for s in existing.values()))
    ]
    db.add_all(new)
    return len(new)


def seed_specializations(db: Session) -> int:
    """Спеціалізація демо-лікарів; уже налаштованих (адміністратором) не чіпаємо."""
    changed = 0
    for email, (title, service_names, species) in DEMO_SPECIALIZATIONS.items():
        vet = users.get_by_email(db, email)
        if vet is None or vet.specialization is not None:
            continue
        vet.specialization = title
        ids = list(db.scalars(select(Service.id).where(Service.name.in_(service_names))))
        specialization.assign(db, vet, service_ids=ids, species=species)
        changed += 1
    # прийоми Кеші (папуга) веде екзотолог
    exotic = users.get_by_email(db, "exotic@example.com")
    therapist = users.get_by_email(db, "vet@example.com")
    parrot = db.scalar(select(Pet).where(Pet.name == "Кеша"))
    if exotic and therapist and parrot and exotic.specialization == "Екзотолог":
        for model in (Appointment, MedicalRecord, TreatmentPlan):
            for row in db.scalars(select(model).where(model.pet_id == parrot.id, model.vet_id == therapist.id)):
                row.vet_id = exotic.id
                changed += 1
    return changed


def seed_pets(db: Session) -> int:
    owner = users.get_by_email(db, DEMO_OWNER_EMAIL)
    existing = set(db.scalars(select(Pet.name).where(Pet.owner_id == owner.id)))
    new = [Pet(owner_id=owner.id, **data) for data in DEMO_PETS if data["name"] not in existing]
    db.add_all(new)
    return len(new)


def _past_visit(db: Session, pet_id: int, vet_id: int, at: datetime) -> Appointment:
    """Завершений прийом у минулому, до якого прив'язується запис."""
    service = db.scalar(select(Service).where(Service.is_active, Service.record_type != RecordType.HOSPITAL).order_by(Service.id))
    visit = Appointment(
        pet_id=pet_id,
        vet_id=vet_id,
        service_id=service.id if service else None,
        starts_at=at,
        ends_at=at + timedelta(minutes=30),
        status=AppointmentStatus.COMPLETED,
    )
    db.add(visit)
    db.flush()
    return visit


def link_clinical_data(db: Session) -> int:
    """Кожен медичний запис прив'язано до прийому, а кожен план лікування — до запису.

    Для старих демо-даних, створених до цього правила: бракуючі прийоми й записи додаються
    заднім числом. Порожня база нічого не змінює.
    """
    changed = 0
    for record in db.scalars(select(MedicalRecord).where(MedicalRecord.appointment_id.is_(None))):
        record.appointment_id = _past_visit(
            db, record.pet_id, record.vet_id, record.created_at - timedelta(hours=1)
        ).id
        changed += 1
    db.flush()
    # запис, за яким уже є план, має позначку «потрібен план лікування»
    planned = select(TreatmentPlan.medical_record_id).where(TreatmentPlan.medical_record_id.is_not(None))
    for record in db.scalars(select(MedicalRecord).where(MedicalRecord.id.in_(planned))):
        if not record.needs_treatment_plan:
            record.needs_treatment_plan = True
            changed += 1
    db.flush()
    for plan in db.scalars(select(TreatmentPlan).where(TreatmentPlan.medical_record_id.is_(None))):
        records = list(
            db.scalars(
                select(MedicalRecord)
                .where(MedicalRecord.pet_id == plan.pet_id)
                .order_by(MedicalRecord.vet_id != plan.vet_id, MedicalRecord.created_at.desc())
            )
        )
        record = records[0] if records else None
        if record is None:
            at = plan.created_at - timedelta(hours=1)
            visit = _past_visit(db, plan.pet_id, plan.vet_id, at)
            record = MedicalRecord(
                pet_id=plan.pet_id, vet_id=plan.vet_id, appointment_id=visit.id, diagnosis=plan.title
            )
            db.add(record)
            db.flush()
        plan.medical_record_id = record.id
        # лікування призначено за цим записом
        record.needs_treatment_plan = True
        changed += 1
    return changed


# Склад демонстраційний: спрощений, не для клінічних рішень. Назви — як у демо-планах лікування.
# назва, діюча речовина, допоміжні речовини, групи алергенів
G = AllergenGroup
DEMO_DRUGS = [
    ("Мароцитант (Серенія)", "мароцитант", "сульфобутилбетадекс натрію, метакрезол, вода для ін'єкцій", []),
    ("Омепразол", "омепразол", "лактози моногідрат, желатин (капсула), натрію лаурилсульфат", [G.DAIRY, G.GELATIN]),
    ("Мелоксикам (Метакам для котів)", "мелоксикам", "натрію бензоат, гліцерин, ксантанова камедь, ароматизатор «мед»", [G.NSAIDS]),
    ("Амоксицилін/клавуланат (Синулокс)", "амоксицилін, клавуланова кислота", "магнію стеарат, натрію крохмальгліколят, сухі дріжджі", [G.PENICILLINS]),
    ("Преднізолон", "преднізолон", "лактози моногідрат, крохмаль кукурудзяний, магнію стеарат", [G.DAIRY]),
    ("Празиквантел + пірантел", "празиквантел, пірантелу ембонат", "ароматизатор (яловичина), крохмаль кукурудзяний, повідон", [G.BEEF]),
    ("Селамектин (Стронгхолд)", "селамектин", "ізопропіловий спирт, дипропіленгліколю метиловий ефір, бутилгідрокситолуол", []),
    ("Афоксоланер + мільбеміцин (NexGard Spectra)", "афоксоланер, мільбеміцину оксим", "соєвий білок, крохмаль кукурудзяний, ароматизатор (свинина)", [G.SOY]),
    # пшеничний крохмаль: на демо-тварині з алергією на злаки видно підсвітку
    ("Пробіотик (Пробіо-Вет)", "Enterococcus faecium", "крохмаль (пшениця), молочна сироватка, декстроза", [G.CEREALS, G.DAIRY]),
    ("Омега-3 для котів (олія)", "риб'ячий жир (EPA, DHA)", "токоферол (вітамін E)", [G.FISH]),
    ("Гель для ясен «Стоматодин»", "хлоргексидин, метронідазол", "гідроксиетилцелюлоза, гліцерин, ароматизатор «м'ята»", []),
    ("Стоп-Цистит для собак", "екстракти рослин (мучниця, хвощ, звіробій)", "цукровий сироп, натрію бензоат", []),
]
# інші назви тих самих препаратів у демо-призначеннях
DRUG_ALIASES = {
    "мелоксикам": "Мелоксикам (Метакам для котів)",
    "мароцитант (ін'єкція)": "Мароцитант (Серенія)",
}


def _key(name: str) -> str:
    return " ".join(name.casefold().split())


def seed_drugs(db: Session) -> int:
    admin = users.get_by_email(db, DEMO_USERS[0][0])
    if admin is None:
        return 0
    existing = {_key(name) for name in db.scalars(select(Drug.name))}
    new = [
        Drug(name=name, active_substance=substance, excipients=excipients,
             allergen_groups=list(groups), created_by_id=admin.id, verified=True)
        for name, substance, excipients, groups in DEMO_DRUGS
        if _key(name) not in existing
    ]
    db.add_all(new)
    db.flush()
    return len(new)


def link_drugs(db: Session) -> int:
    """Демо-призначення без препарату з довідника отримують його за назвою; вибрані вручну не чіпаємо."""
    catalog = {_key(drug.name): drug for drug in db.scalars(select(Drug).where(Drug.is_active))}
    for alias, name in DRUG_ALIASES.items():
        if _key(name) in catalog:
            catalog.setdefault(alias, catalog[_key(name)])
    linked = 0
    rows = db.scalars(
        select(Prescription).where(Prescription.drug_id.is_(None), Prescription.kind.in_(drugs.LINKABLE))
    )
    for prescription in rows:
        drug = catalog.get(_key(prescription.name))
        if drug is not None:
            prescription.drug_id = drug.id
            linked += 1
    return linked


# Шаблони плану: назва, назва плану, послуга (якої немає в базі — шаблон для всіх послуг), призначення:
# (препарат з довідника, норма мг/кг, фіксована доза, інтервал год, днів, година, зсув днів, якщо пропущено, нагадати після N)
DEMO_PLAN_TEMPLATES = [
    ("Догляд після чистки зубів", "Догляд після чистки зубів", "Чистка зубів", [
        ("Мелоксикам (Метакам для котів)", "0.05", None, 24, 3, time(9, 0), 1, MissedPolicy.NONE, 1),
        ("Гель для ясен «Стоматодин»", None, "0,5 см пасти", 12, 5, time(9, 30), 1, MissedPolicy.NONE, 2),
    ]),
    ("Лікування циститу", "Лікування циститу", "Прийом при захворюванні", [
        ("Амоксицилін/клавуланат (Синулокс)", "12.5", None, 12, 7, time(9, 0), 1, MissedPolicy.APPEND, 1),
    ]),
]
# Шаблони висновку: назва, послуга, поля запису, потрібен план, шаблон плану
DEMO_RECORD_TEMPLATES = [
    ("Клінічно здорова", "Профілактичний огляд", {
        "complaints": "Скарг немає, плановий огляд.",
        "examination": "Загальний стан задовільний. Слизові рожеві, вологі. Лімфовузли не збільшені. "
                       "Серце й легені без відхилень. Живіт м'який, безболісний.",
        "diagnosis": "Клінічно здорова",
        "recommendations": "Збалансоване харчування, вакцинація й обробка від паразитів за графіком. "
                           "Наступний профілактичний огляд — через рік.",
    }, False, None),
    ("Чистка без ускладнень", "Чистка зубів", {
        "diagnosis": "Ультразвукова чистка зубів і полірування проведені без ускладнень.",
        "recommendations": "Сьогодні м'який корм. Знеболення й гель для ясен — за планом лікування. "
                           "Далі чистити зуби 2–3 рази на тиждень.",
    }, True, "Догляд після чистки зубів"),
    ("Обробка від паразитів", "Обробка від паразитів", {
        "diagnosis": "Проведено обробку від зовнішніх і внутрішніх паразитів, реакцій немає.",
        "recommendations": "Не купати 48 годин. Повторна обробка — через 3 місяці.",
    }, False, None),
]


def seed_templates(db: Session) -> tuple[int, int]:
    author = users.get_by_email(db, DEMO_USERS[1][0])
    if author is None:
        return 0, 0
    services = {service.name: service.id for service in db.scalars(select(Service))}
    catalog = {drug.name: drug for drug in db.scalars(select(Drug))}
    plans = {template.name: template for template in db.scalars(select(PlanTemplate))}
    new_plans = 0
    for name, title, service, items in DEMO_PLAN_TEMPLATES:
        if name in plans or any(drug not in catalog for drug, *_ in items):
            continue
        plans[name] = PlanTemplate(
            name=name, title=title, service_id=services.get(service), created_by_id=author.id,
            items=[
                PlanTemplateItem(
                    kind=PrescriptionKind.MEDICATION, name=drug, drug_id=catalog[drug].id, place=TreatmentPlace.HOME,
                    dose_mg_per_kg=Decimal(rate) if rate else None, dosage=dosage, interval_hours=interval,
                    duration_days=days, first_dose_time=at, first_dose_day_offset=offset, on_missed=missed,
                    unmarked_alert=True, unmarked_threshold=threshold, position=position,
                )
                for position, (drug, rate, dosage, interval, days, at, offset, missed, threshold) in enumerate(items)
            ],
        )
        db.add(plans[name])
        new_plans += 1
    db.flush()
    existing = set(db.scalars(select(RecordTemplate.name)))
    new_records = [
        RecordTemplate(
            name=name, service_id=services.get(service), fields=fields, needs_treatment_plan=needs_plan,
            plan_template_id=plans[plan].id if plan in plans else None, created_by_id=author.id,
        )
        for name, service, fields, needs_plan, plan in DEMO_RECORD_TEMPLATES
        if name not in existing
    ]
    db.add_all(new_records)
    db.flush()
    return len(new_records), new_plans


def seed(db: Session) -> dict[str, int]:
    """Додає лише відсутні записи."""
    created = {"users": seed_users(db), "services": seed_services(db), "pets": seed_pets(db)}
    created["linked"] = link_clinical_data(db)
    created["specializations"] = seed_specializations(db)
    created["drugs"] = seed_drugs(db)
    created["drugs_linked"] = link_drugs(db)
    created["record_templates"], created["plan_templates"] = seed_templates(db)
    db.commit()
    return created


if __name__ == "__main__":
    with SessionLocal() as session:
        print(f"Створено: {seed(session)}")
