from enum import StrEnum


class UserRole(StrEnum):
    ADMIN = "ADMIN"
    VET = "VET"
    OWNER = "OWNER"


class Sex(StrEnum):
    MALE = "MALE"
    FEMALE = "FEMALE"
    UNKNOWN = "UNKNOWN"


class PrescriptionKind(StrEnum):
    MEDICATION = "MEDICATION"
    PROCEDURE = "PROCEDURE"
    VACCINATION = "VACCINATION"


class TreatmentPlace(StrEnum):
    """Де виконується призначення: вдома відмічає власник, у стаціонарі (CLINIC) — лише лікар.

    Призначення «у стаціонарі» в плані означає госпіталізацію (`hospital_stays`). Назву значення в БД не змінюємо.
    """

    HOME = "HOME"
    CLINIC = "CLINIC"


class RecordType(StrEnum):
    """Тип форми «Завершити прийом» — задається послугою."""

    EXAM = "EXAM"
    VACCINATION = "VACCINATION"
    PROCEDURE = "PROCEDURE"
    # «Стаціонар (доба)»: ціна за добу перебування, як прийом не записується
    HOSPITAL = "HOSPITAL"


class ReminderChannel(StrEnum):
    EMAIL = "EMAIL"
    TELEGRAM = "TELEGRAM"
    IN_APP = "IN_APP"


class AppointmentStatus(StrEnum):
    SCHEDULED = "SCHEDULED"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"
    NO_SHOW = "NO_SHOW"
    # скасувала клініка (адміністратор або лікар) з причиною; CANCELLED — власник
    CANCELLED_BY_CLINIC = "CANCELLED_BY_CLINIC"


# прийом не відбудеться: час вільний, тварина через нього не пацієнт
CANCELLED_STATUSES = (AppointmentStatus.CANCELLED, AppointmentStatus.CANCELLED_BY_CLINIC)


class TreatmentPlanStatus(StrEnum):
    ACTIVE = "ACTIVE"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class HospitalStayStatus(StrEnum):
    ACTIVE = "ACTIVE"
    DISCHARGED = "DISCHARGED"


class ProcedureStatus(StrEnum):
    PLANNED = "PLANNED"
    DONE = "DONE"
    SKIPPED = "SKIPPED"
    # план скасовано до того, як процедуру відмітили
    CANCELLED = "CANCELLED"


class MissedPolicy(StrEnum):
    """Що робити, якщо дозу пропущено: нічого або додати одну в кінець курсу."""

    NONE = "NONE"
    APPEND = "APPEND"


class ReminderStatus(StrEnum):
    PENDING = "PENDING"
    SENT = "SENT"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class ReminderKind(StrEnum):
    APPOINTMENT_24H = "APPOINTMENT_24H"
    APPOINTMENT_2H = "APPOINTMENT_2H"
    # за 30 хв до процедури
    PROCEDURE = "PROCEDURE"
    # у момент процедури «вдома»: з кнопками «Виконано» / «Пропущено»
    PROCEDURE_DUE = "PROCEDURE_DUE"
    VACCINATION = "VACCINATION"
    # дата наступного щеплення з медичного запису
    NEXT_VACCINATION = "NEXT_VACCINATION"
    # рекомендована дата повторного огляду з медичного запису
    FOLLOW_UP = "FOLLOW_UP"
    # повідомлення одразу: клініка скасувала прийом або передала іншому лікарю
    VISIT_CANCELLED = "VISIT_CANCELLED"
    VISIT_MOVED = "VISIT_MOVED"
    # одразу: курс лікування завершено (усі процедури відмічено або лікар завершив достроково)
    PLAN_COMPLETED = "PLAN_COMPLETED"
    # одразу: власник кілька доз поспіль не відмітив процедури «вдома» (правило в призначенні)
    UNMARKED_DOSES = "UNMARKED_DOSES"
    # одразу: тварину госпіталізовано / можна забрати зі стаціонару
    HOSPITAL_ADMITTED = "HOSPITAL_ADMITTED"
    HOSPITAL_DISCHARGED = "HOSPITAL_DISCHARGED"


class AllergenGroup(StrEnum):
    """Групи алергенів у складі препарату (довідник `drugs`): фіксований список, підписи — `ALLERGEN_LABELS`."""

    CEREALS = "CEREALS"
    CHICKEN = "CHICKEN"
    BEEF = "BEEF"
    FISH = "FISH"
    DAIRY = "DAIRY"
    EGGS = "EGGS"
    SOY = "SOY"
    PENICILLINS = "PENICILLINS"
    CEPHALOSPORINS = "CEPHALOSPORINS"
    SULFONAMIDES = "SULFONAMIDES"
    NSAIDS = "NSAIDS"
    GELATIN = "GELATIN"


ALLERGEN_LABELS: dict[AllergenGroup, str] = {
    AllergenGroup.CEREALS: "злаки",
    AllergenGroup.CHICKEN: "курка",
    AllergenGroup.BEEF: "яловичина",
    AllergenGroup.FISH: "риба",
    AllergenGroup.DAIRY: "молочні (лактоза)",
    AllergenGroup.EGGS: "яйця",
    AllergenGroup.SOY: "соя",
    AllergenGroup.PENICILLINS: "пеніциліни",
    AllergenGroup.CEPHALOSPORINS: "цефалоспорини",
    AllergenGroup.SULFONAMIDES: "сульфаніламіди",
    AllergenGroup.NSAIDS: "НПЗЗ",
    AllergenGroup.GELATIN: "желатин",
}
