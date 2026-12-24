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
    """Де виконується призначення: вдома відмічає власник або лікар, у клініці — лише лікар."""

    HOME = "HOME"
    CLINIC = "CLINIC"


class RecordType(StrEnum):
    """Тип форми «Завершити прийом» — задається послугою."""

    EXAM = "EXAM"
    VACCINATION = "VACCINATION"
    PROCEDURE = "PROCEDURE"


class ReminderChannel(StrEnum):
    EMAIL = "EMAIL"
    TELEGRAM = "TELEGRAM"
    IN_APP = "IN_APP"


class AppointmentStatus(StrEnum):
    SCHEDULED = "SCHEDULED"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"
    NO_SHOW = "NO_SHOW"


class TreatmentPlanStatus(StrEnum):
    ACTIVE = "ACTIVE"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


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
    PROCEDURE = "PROCEDURE"
    VACCINATION = "VACCINATION"
    # дата наступного щеплення з медичного запису
    NEXT_VACCINATION = "NEXT_VACCINATION"
    # рекомендована дата повторного огляду з медичного запису
    FOLLOW_UP = "FOLLOW_UP"
